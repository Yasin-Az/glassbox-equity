"""Rate-limited, SEC-compliant EDGAR REST API client."""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def build_archive_url(cik: str | int | None, accession_number: str | None) -> str | None:
    """Build clickable official SEC filing archive URL."""
    if not cik or not accession_number:
        return None
    cik_digits = "".join(ch for ch in str(cik) if ch.isdigit())
    if not cik_digits:
        return None
    accession_nodashes = accession_number.replace("-", "").strip()
    if not accession_nodashes:
        return None
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik_digits)}/{accession_nodashes}/"


class _RateLimiter:
    """Thread-safe minimum-interval rate limiter."""

    def __init__(self, max_requests_per_sec: float = 8.0) -> None:
        if max_requests_per_sec <= 0:
            raise ValueError("max_requests_per_sec must be positive")
        self._min_interval = 1.0 / max_requests_per_sec
        self._lock = threading.Lock()
        self._last_request_ts = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_request_ts
            remaining = self._min_interval - elapsed
            if remaining > 0:
                time.sleep(remaining)
            self._last_request_ts = time.monotonic()


class SECClientError(RuntimeError):
    """Raised when SEC EDGAR requests fail after retries or return unexpected payloads."""


class SECClient:
    """HTTP client for SEC EDGAR endpoints with User-Agent enforcement, rate limit, and caching."""

    def __init__(
        self,
        user_agent: str | None = None,
        cache_dir: Path | str | None = None,
        max_requests_per_sec: float | None = None,
        ticker_cache_ttl_hours: int | None = None,
        timeout_seconds: float | None = None,
        max_retries: int = 4,
    ) -> None:
        if user_agent is None:
            self.user_agent = settings.validate_sec_user_agent()
        else:
            ua = user_agent.strip()
            if not ua or "@" not in ua or " " not in ua or "example.com" in ua.lower():
                raise ValueError(
                    "Invalid SEC_USER_AGENT. Expected format: 'GlassBoxEquity email@domain.com'."
                )
            self.user_agent = ua

        self.cache_dir = Path(cache_dir) if cache_dir else settings.resolved_sec_cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ticker_cache_path = self.cache_dir / "company_tickers.json"
        self.ticker_cache_ttl_seconds = (
            (ticker_cache_ttl_hours if ticker_cache_ttl_hours is not None else settings.sec_ticker_cache_ttl_hours)
            * 3600
        )
        rps = max_requests_per_sec if max_requests_per_sec is not None else settings.sec_max_requests_per_sec
        self._limiter = _RateLimiter(max_requests_per_sec=min(rps, 8.0))
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.http_timeout_seconds
        self._client = httpx.Client(
            headers={
                "User-Agent": self.user_agent,
                "Accept-Encoding": "gzip, deflate",
                "Accept": "application/json",
            },
            timeout=self.timeout_seconds,
            follow_redirects=True,
        )
        self._ticker_map_cache: dict[str, dict[str, str]] | None = None

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "SECClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _get_json(self, url: str) -> dict[str, Any]:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._limiter.wait()
            try:
                response = self._client.get(url)
                if response.status_code == 200:
                    return response.json()
                if response.status_code in RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    retry_after = response.headers.get("Retry-After")
                    delay = (
                        float(retry_after)
                        if retry_after and retry_after.replace(".", "", 1).isdigit()
                        else (1.0 * (2**attempt))
                    )
                    logger.warning(
                        "SEC HTTP %s for %s; retrying in %.2fs (attempt %d/%d)",
                        response.status_code,
                        url,
                        delay,
                        attempt + 1,
                        self.max_retries,
                    )
                    time.sleep(min(delay, 30.0))
                    continue
                raise SECClientError(
                    f"SEC request failed with HTTP {response.status_code} for {url}: "
                    f"{response.text[:300]}"
                )
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    delay = 1.0 * (2**attempt)
                    logger.warning(
                        "SEC network error for %s (%s); retrying in %.2fs (attempt %d/%d)",
                        url,
                        exc,
                        delay,
                        attempt + 1,
                        self.max_retries,
                    )
                    time.sleep(min(delay, 30.0))
                    continue
                raise SECClientError(f"SEC request failed after retries for {url}: {exc}") from exc
        raise SECClientError(f"SEC request exhausted retries for {url}: {last_exc}")

    def load_ticker_map(self, force_refresh: bool = False) -> dict[str, dict[str, str]]:
        """Load ticker -> {cik, title, ticker} map from local cache or SEC."""
        if self._ticker_map_cache is not None and not force_refresh:
            return self._ticker_map_cache

        use_disk = False
        if not force_refresh and self.ticker_cache_path.exists():
            age = time.time() - self.ticker_cache_path.stat().st_mtime
            if age < self.ticker_cache_ttl_seconds:
                use_disk = True

        if use_disk:
            raw = json.loads(self.ticker_cache_path.read_text(encoding="utf-8"))
        else:
            raw = self._get_json(SEC_TICKERS_URL)
            self.ticker_cache_path.write_text(json.dumps(raw), encoding="utf-8")

        mapping: dict[str, dict[str, str]] = {}
        for entry in raw.values():
            ticker = str(entry.get("ticker", "")).upper().strip()
            if not ticker:
                continue
            cik = str(entry["cik_str"]).zfill(10)
            mapping[ticker] = {
                "cik": cik,
                "ticker": ticker,
                "title": str(entry.get("title", "")).strip(),
            }
            # Also allow dash/dot normalization (e.g. BRK.B -> BRK-B)
            if "-" in ticker:
                mapping.setdefault(ticker.replace("-", "."), mapping[ticker])

        self._ticker_map_cache = mapping
        return mapping

    def get_cik_for_ticker(self, ticker: str) -> str:
        """Resolve a US stock ticker to its 10-digit zero-padded SEC CIK."""
        norm = ticker.upper().strip()
        ticker_map = self.load_ticker_map()
        entry = ticker_map.get(norm)
        if not entry and "." in norm:
            entry = ticker_map.get(norm.replace(".", "-"))
        if not entry:
            # Refresh once in case of recent IPO / ticker change
            ticker_map = self.load_ticker_map(force_refresh=True)
            entry = ticker_map.get(norm) or ticker_map.get(norm.replace(".", "-"))
        if not entry:
            raise KeyError(f"Ticker {norm!r} not found in SEC company_tickers.json")
        return entry["cik"]

    def get_submissions(self, cik: str | int) -> dict[str, Any]:
        """Fetch SEC submissions metadata (company name, SIC, fiscalYearEnd, filings)."""
        cik_padded = str(cik).zfill(10)
        return self._get_json(SEC_SUBMISSIONS_URL.format(cik=cik_padded))

    def get_company_facts(self, cik: str | int) -> dict[str, Any]:
        """Fetch full SEC XBRL companyfacts JSON payload."""
        cik_padded = str(cik).zfill(10)
        return self._get_json(SEC_COMPANYFACTS_URL.format(cik=cik_padded))
