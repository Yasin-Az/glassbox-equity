"""FRED macroeconomic data client (JSON API primary, public CSV fallback)."""

from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

FRED_API_URL = "https://api.stlouisfed.org/fred/series/observations"
FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
DEFAULT_SERIES = ("DGS10", "FEDFUNDS", "CPIAUCSL")
CPI_YOY_SERIES_ID = "CPI_YOY"


class FREDClientError(RuntimeError):
    """Raised when both FRED API and CSV fallback fail."""


def compute_cpi_yoy_series(
    cpi_observations: list[dict[str, Any]], fetched_at: str
) -> list[dict[str, Any]]:
    """Compute YoY CPI inflation (%) from monthly CPIAUCSL observations."""
    by_month: dict[str, tuple[str, float]] = {}
    for obs in cpi_observations:
        val = obs.get("value")
        date_str = str(obs.get("observation_date", ""))
        if val is None or len(date_str) < 7:
            continue
        by_month[date_str[:7]] = (date_str, float(val))

    results: list[dict[str, Any]] = []
    for ym in sorted(by_month.keys()):
        year_str, month_str = ym.split("-", 1)
        prev_ym = f"{int(year_str) - 1}-{month_str}"
        if prev_ym not in by_month:
            continue
        curr_date, curr_val = by_month[ym]
        _, prev_val = by_month[prev_ym]
        if prev_val == 0:
            continue
        yoy_pct = round(((curr_val / prev_val) - 1.0) * 100.0, 4)
        results.append(
            {
                "series_id": CPI_YOY_SERIES_ID,
                "observation_date": curr_date,
                "value": yoy_pct,
                "fetched_at": fetched_at,
            }
        )
    return results


class FREDClient:
    """Fetches DGS10, FEDFUNDS, and CPIAUCSL with automatic CSV fallback."""

    def __init__(
        self,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.fred_api_key).strip()
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.http_timeout_seconds
        self._client = httpx.Client(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": "GlassBoxEquity/1.0"},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "FREDClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _fetch_via_api(self, series_id: str, fetched_at: str) -> list[dict[str, Any]]:
        params = {
            "series_id": series_id,
            "api_key": self.api_key,
            "file_type": "json",
            "sort_order": "asc",
        }
        resp = self._client.get(FRED_API_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()
        raw_obs = payload.get("observations", [])
        observations: list[dict[str, Any]] = []
        for item in raw_obs:
            raw_val = str(item.get("value", "")).strip()
            if not raw_val or raw_val == ".":
                continue
            try:
                val = float(raw_val)
            except ValueError:
                continue
            observations.append(
                {
                    "series_id": series_id,
                    "observation_date": str(item["date"]),
                    "value": val,
                    "fetched_at": fetched_at,
                }
            )
        return observations

    def _fetch_via_csv(self, series_id: str, fetched_at: str) -> list[dict[str, Any]]:
        resp = self._client.get(FRED_CSV_URL, params={"id": series_id})
        resp.raise_for_status()
        reader = csv.reader(io.StringIO(resp.text))
        header = next(reader, None)
        if not header or len(header) < 2:
            raise FREDClientError(f"Unexpected CSV format from FRED for {series_id}")

        observations: list[dict[str, Any]] = []
        for row in reader:
            if len(row) < 2:
                continue
            obs_date = row[0].strip()
            raw_val = row[1].strip()
            if not obs_date or not raw_val or raw_val == ".":
                continue
            try:
                val = float(raw_val)
            except ValueError:
                continue
            observations.append(
                {
                    "series_id": series_id,
                    "observation_date": obs_date,
                    "value": val,
                    "fetched_at": fetched_at,
                }
            )
        return observations

    def fetch_series(self, series_id: str) -> tuple[list[dict[str, Any]], str]:
        """Return (observations, source) where source is 'fred_api' or 'fred_csv_fallback'."""
        fetched_at = datetime.now(timezone.utc).isoformat()
        if self.api_key:
            try:
                obs = self._fetch_via_api(series_id, fetched_at)
                if obs:
                    return obs, "fred_api"
            except Exception as exc:
                logger.warning(
                    "FRED JSON API failed for %s (%s); falling back to public CSV endpoint.",
                    series_id,
                    exc,
                )
        try:
            obs = self._fetch_via_csv(series_id, fetched_at)
            return obs, "fred_csv_fallback"
        except Exception as exc:
            raise FREDClientError(
                f"Failed to fetch FRED series {series_id} via both API and CSV fallback: {exc}"
            ) from exc

    def fetch_macro_bundle(
        self, series_ids: tuple[str, ...] = DEFAULT_SERIES
    ) -> dict[str, Any]:
        """Fetch all required macro series and derive YoY CPI inflation."""
        fetched_at = datetime.now(timezone.utc).isoformat()
        all_observations: list[dict[str, Any]] = []
        sources: dict[str, str] = {}
        series_map: dict[str, list[dict[str, Any]]] = {}

        for sid in series_ids:
            obs, source = self.fetch_series(sid)
            series_map[sid] = obs
            sources[sid] = source
            all_observations.extend(obs)

        if "CPIAUCSL" in series_map:
            cpi_yoy = compute_cpi_yoy_series(series_map["CPIAUCSL"], fetched_at=fetched_at)
            series_map[CPI_YOY_SERIES_ID] = cpi_yoy
            sources[CPI_YOY_SERIES_ID] = f"derived_from_{sources['CPIAUCSL']}"
            all_observations.extend(cpi_yoy)

        return {
            "observations": all_observations,
            "series": series_map,
            "sources": sources,
            "fetched_at": fetched_at,
        }
