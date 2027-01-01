"""Historical FX translation client for cross-border IFRS ADRs (IAS 21 / ASC 830).

Official FRED daily series for Taiwan New Dollars per 1 USD is `DEXTAUS`
(note: `DEXTWUS` returns HTTP 404 on FRED). Observations are cached in SQLite
`macro_series` under `series_id='DEXTAUS'`, with Yahoo `TWD=X` monthly closes as fallback.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from app.db.repository import FinancialRepository
from app.ingestion.fred_client import FREDClient

logger = logging.getLogger(__name__)

# Currency -> (FRED daily series ID, Yahoo fallback symbol)
CURRENCY_FX_SERIES: dict[str, tuple[str, str]] = {
    "TWD": ("DEXTAUS", "TWD=X"),
}


class FXRateProvider:
    """Provides deterministic fiscal-year-average and period-end spot FX rates (foreign per 1 USD)."""

    def __init__(
        self,
        currency: str,
        observations: list[dict[str, Any]],
        source_label: str,
    ) -> None:
        self.currency = currency.upper().strip()
        self.source_label = source_label
        # Sort ascending by observation_date: [(YYYY-MM-DD, rate), ...]
        self.points: list[tuple[str, float]] = sorted(
            (
                (str(o["observation_date"]), float(o["value"]))
                for o in observations
                if o.get("value") is not None and float(o["value"]) > 0
            ),
            key=lambda x: x[0],
        )

    def get_fy_avg_fx(self, fiscal_year: int) -> tuple[float, str]:
        """Return average foreign-currency-per-USD rate across the calendar fiscal year."""
        if self.currency == "USD":
            return 1.0, "USD reporting currency (no FX translation)"
        prefix = f"{fiscal_year}-"
        vals = [val for dt, val in self.points if dt.startswith(prefix)]
        if vals:
            avg = sum(vals) / len(vals)
            return avg, f"FY{fiscal_year} avg {avg:.2f} {self.currency}/USD ({self.source_label})"
        # Fallback: nearest available year if current year observations aren't populated yet
        if self.points:
            nearest_dt, nearest_val = min(
                self.points,
                key=lambda p: abs(int(p[0][:4]) - fiscal_year),
            )
            return (
                nearest_val,
                f"nearest fallback {nearest_val:.2f} {self.currency}/USD on {nearest_dt} ({self.source_label})",
            )
        raise ValueError(f"No FX observations available for {self.currency}/USD FY{fiscal_year}")

    def get_period_end_fx(self, period_end: str) -> tuple[float, str]:
        """Return spot foreign-currency-per-USD rate on or immediately preceding period_end."""
        if self.currency == "USD":
            return 1.0, "USD reporting currency (no FX translation)"
        if not self.points:
            raise ValueError(f"No FX observations available for {self.currency}/USD on {period_end}")
        target = period_end[:10]
        candidate: tuple[str, float] | None = None
        for dt, val in self.points:
            if dt <= target:
                candidate = (dt, val)
            else:
                break
        if candidate is not None:
            dt, val = candidate
            return val, f"spot {val:.2f} {self.currency}/USD on {dt} ({self.source_label})"
        dt, val = self.points[0]
        return val, f"earliest fallback {val:.2f} {self.currency}/USD on {dt} ({self.source_label})"


def _fetch_yahoo_fx_monthly(symbol: str, series_id: str) -> list[dict[str, Any]]:
    resp = httpx.get(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
        params={"range": "10y", "interval": "1mo"},
        headers={"User-Agent": "Mozilla/5.0 (compatible; GlassBoxEquity/1.0)"},
        timeout=8.0,
        follow_redirects=True,
    )
    resp.raise_for_status()
    results = resp.json().get("chart", {}).get("result") or []
    if not results:
        return []
    res = results[0]
    timestamps = res.get("timestamp") or []
    closes = ((res.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    fetched_at = datetime.now(timezone.utc).isoformat()
    obs: list[dict[str, Any]] = []
    for ts, c in zip(timestamps, closes):
        if c is None:
            continue
        try:
            val = float(c)
        except (TypeError, ValueError):
            continue
        if val <= 0:
            continue
        dt_str = datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")
        obs.append(
            {
                "series_id": series_id,
                "observation_date": dt_str,
                "value": val,
                "fetched_at": fetched_at,
            }
        )
    return obs


def load_fx_provider(
    currency: str,
    repo: FinancialRepository,
    force_refresh: bool = False,
) -> FXRateProvider:
    """Load cached FX series from SQLite macro_series, fetching FRED DEXTAUS (or Yahoo TWD=X) if needed."""
    curr = currency.upper().strip()
    if curr == "USD":
        return FXRateProvider("USD", [], "USD")
    if curr not in CURRENCY_FX_SERIES:
        raise ValueError(f"Unsupported cross-border reporting currency: {curr!r}")

    series_id, yahoo_sym = CURRENCY_FX_SERIES[curr]
    cached = repo.get_macro_series(series_id)
    if cached and not force_refresh:
        return FXRateProvider(curr, cached, f"FRED {series_id}")

    try:
        with FREDClient() as fred:
            obs, _src = fred.fetch_series(series_id)
        if obs:
            repo.upsert_macro_series(obs)
            return FXRateProvider(curr, obs, f"FRED {series_id}")
    except Exception as exc:
        logger.warning("FRED %s fetch failed (%s); falling back to Yahoo %s.", series_id, exc, yahoo_sym)

    # Fallback to Yahoo Finance monthly FX chart
    try:
        yahoo_obs = _fetch_yahoo_fx_monthly(yahoo_sym, series_id)
        if yahoo_obs:
            repo.upsert_macro_series(yahoo_obs)
            return FXRateProvider(curr, yahoo_obs, f"Yahoo {yahoo_sym} fallback")
    except Exception as exc:
        logger.warning("Yahoo FX fallback %s failed: %s", yahoo_sym, exc)

    if cached:
        return FXRateProvider(curr, cached, f"FRED {series_id} (stale cache)")
    raise RuntimeError(f"Failed to fetch FX series {series_id} / {yahoo_sym} for {curr}/USD")
