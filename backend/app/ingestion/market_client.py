"""Minimal market snapshot wrapper (Price, 5Y Monthly Beta, Market Cap ONLY).

STRICT RULE (PROJECT_SPEC.md Section 2): Never pull historical financial statements
from yfinance/Yahoo. All historical financials come exclusively from SEC EDGAR.

Implementation note:
- Uses Yahoo's lightweight price chart endpoint (`v8/finance/chart`) via httpx with a
  strict 6s timeout for live share price and 5Y monthly adjusted closes, computing
  textbook 5Y monthly OLS Beta against `^GSPC` (Cov(r_i, r_m) / Var(r_m)).
- Computes Market Cap from `live_price * latest SEC EDGAR diluted_shares` (cached in
  SQLite `financial_facts`), avoiding slow/flaky cookie-crumb `Ticker.info` calls that
  can hang on `curl_cffi`. Falls back to `yfinance.Ticker.info` only if needed.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import numpy as np
import yfinance as yf

from app.db.repository import FinancialRepository

logger = logging.getLogger(__name__)

DEFAULT_CACHE_TTL_MINUTES = 15
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GlassBoxEquity/1.0)"}

# Tiny in-memory cache for ^GSPC 5Y monthly closes so batch runs hit it once
_GSPC_CACHE: tuple[float, dict[str, float]] | None = None
_GSPC_TTL_SECONDS = 900.0

# Per-ticker locks prevent concurrent page-load requests from firing duplicate Yahoo fetches
_LOCKS_GUARD = threading.Lock()
_TICKER_LOCKS: dict[str, threading.Lock] = {}


def _get_ticker_lock(ticker: str) -> threading.Lock:
    with _LOCKS_GUARD:
        lock = _TICKER_LOCKS.get(ticker)
        if lock is None:
            lock = threading.Lock()
            _TICKER_LOCKS[ticker] = lock
        return lock


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if f != f:  # NaN check
        return None
    return f


def _is_fresh(fetched_at_iso: str | None, ttl_minutes: int) -> bool:
    if not fetched_at_iso:
        return False
    try:
        ts = datetime.fromisoformat(fetched_at_iso.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - ts) < timedelta(minutes=ttl_minutes)
    except ValueError:
        return False


def _fetch_chart_5y(symbol: str, timeout: float = 6.0) -> tuple[float | None, dict[str, float]]:
    """Return (latest_price, {YYYY-MM: adj_close}) from Yahoo v8/finance/chart."""
    resp = httpx.get(
        YAHOO_CHART_URL.format(symbol=symbol),
        params={"range": "5y", "interval": "1mo"},
        headers=HEADERS,
        timeout=timeout,
        follow_redirects=True,
    )
    resp.raise_for_status()
    payload = resp.json()
    results = payload.get("chart", {}).get("result") or []
    if not results:
        return None, {}
    res = results[0]
    meta = res.get("meta") or {}
    price = _safe_float(meta.get("regularMarketPrice") or meta.get("previousClose"))

    timestamps = res.get("timestamp") or []
    indicators = res.get("indicators") or {}
    adj_list = (indicators.get("adjclose") or [{}])[0].get("adjclose") or []
    close_list = (indicators.get("quote") or [{}])[0].get("close") or []
    series_vals = adj_list if len(adj_list) == len(timestamps) else close_list

    monthly: dict[str, float] = {}
    for ts, raw_c in zip(timestamps, series_vals):
        val = _safe_float(raw_c)
        if val is None or val <= 0:
            continue
        dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
        monthly[dt.strftime("%Y-%m")] = val

    if price is None and monthly:
        price = monthly[max(monthly.keys())]
    return price, monthly


def _get_gspc_monthly() -> dict[str, float]:
    global _GSPC_CACHE
    now = time.monotonic()
    if _GSPC_CACHE is not None and (now - _GSPC_CACHE[0]) < _GSPC_TTL_SECONDS:
        return _GSPC_CACHE[1]
    _, monthly = _fetch_chart_5y("^GSPC")
    if monthly:
        _GSPC_CACHE = (now, monthly)
    return monthly


def _compute_5y_monthly_beta(
    stock_monthly: dict[str, float],
    mkt_monthly: dict[str, float],
) -> float | None:
    """Compute textbook 5Y monthly OLS Beta = Cov(r_stock, r_mkt) / Var(r_mkt)."""
    common_months = sorted(set(stock_monthly.keys()) & set(mkt_monthly.keys()))
    if len(common_months) < 13:
        return None
    stock_rets: list[float] = []
    mkt_rets: list[float] = []
    for i in range(1, len(common_months)):
        m_prev, m_curr = common_months[i - 1], common_months[i]
        sp, sc = stock_monthly[m_prev], stock_monthly[m_curr]
        mp, mc = mkt_monthly[m_prev], mkt_monthly[m_curr]
        if sp > 0 and mp > 0:
            stock_rets.append((sc / sp) - 1.0)
            mkt_rets.append((mc / mp) - 1.0)
    if len(stock_rets) < 12:
        return None
    r_s = np.array(stock_rets, dtype=float)
    r_m = np.array(mkt_rets, dtype=float)
    var_m = float(np.var(r_m, ddof=1))
    if var_m <= 0:
        return None
    cov_sm = float(np.cov(r_s, r_m, ddof=1)[0, 1])
    return round(cov_sm / var_m, 4)


def _latest_sec_share_info(ticker: str, repo: FinancialRepository) -> tuple[float | None, float]:
    """Return (latest_diluted_shares, adr_ratio) from SQLite.

    For cross-border ADRs (e.g., TSM/UMC with adr_ratio=5.0), 20-F diluted_shares are
    ordinary shares while NYSE price is per ADR, so effective ADR count = shares / adr_ratio.
    """
    company = repo.get_company_by_ticker(ticker)
    if not company:
        return None, 1.0
    adr_ratio = float(company.get("adr_ratio") or 1.0)
    if adr_ratio <= 0:
        adr_ratio = 1.0
    rows = repo.get_financial_facts(
        str(company["cik"]),
        fiscal_periods=["TTM", "FY"],
        canonical_metrics=["diluted_shares"],
    )
    if not rows:
        return None, adr_ratio
    ttm_rows = [r for r in rows if r.get("fiscal_period") == "TTM" and r.get("value")]
    if ttm_rows:
        return _safe_float(ttm_rows[0]["value"]), adr_ratio
    fy_rows = [r for r in rows if r.get("fiscal_period") == "FY" and r.get("value")]
    if fy_rows:
        fy_rows.sort(key=lambda r: int(r["fiscal_year"]), reverse=True)
        return _safe_float(fy_rows[0]["value"]), adr_ratio
    return None, adr_ratio


def _fetch_via_yfinance_fallback(norm_ticker: str) -> tuple[float | None, float | None, float | None]:
    yf_ticker = yf.Ticker(norm_ticker)
    info = yf_ticker.info or {}
    price = _safe_float(info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose"))
    market_cap = _safe_float(info.get("marketCap"))
    beta = _safe_float(info.get("beta"))
    return price, beta, market_cap


def get_market_snapshot(
    ticker: str,
    repo: FinancialRepository,
    ttl_minutes: int = DEFAULT_CACHE_TTL_MINUTES,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Return {ticker, price, beta, market_cap, fetched_at, source} with 15-min SQLite cache."""
    norm_ticker = ticker.upper().strip()
    cached = repo.get_market_snapshot(norm_ticker)
    if cached and not force_refresh and _is_fresh(cached.get("fetched_at"), ttl_minutes):
        return {**cached, "source": "sqlite_cache"}

    lock = _get_ticker_lock(norm_ticker)
    with lock:
        # Double-check SQLite cache after acquiring per-ticker lock
        cached = repo.get_market_snapshot(norm_ticker)
        if cached and not force_refresh and _is_fresh(cached.get("fetched_at"), ttl_minutes):
            return {**cached, "source": "sqlite_cache"}

        price: float | None = None
        beta: float | None = None
        market_cap: float | None = None
        source = "unavailable"

        # Primary fast path: Yahoo v8/finance/chart (price + 5Y monthly OLS beta) + SEC diluted shares
        try:
            price, stock_monthly = _fetch_chart_5y(norm_ticker)
            if stock_monthly:
                mkt_monthly = _get_gspc_monthly()
                beta = _compute_5y_monthly_beta(stock_monthly, mkt_monthly)
            if price is not None:
                shares, adr_ratio = _latest_sec_share_info(norm_ticker, repo)
                if shares is not None and shares > 0:
                    adr_count = shares / adr_ratio
                    market_cap = round(price * adr_count, 2)
                source = (
                    f"yahoo_chart_5y_plus_sec_adr_shares_{adr_ratio:g}to1"
                    if adr_ratio != 1.0
                    else "yahoo_chart_5y_plus_sec_shares"
                )
        except Exception as exc:
            logger.warning("Yahoo chart fetch failed for %s (%s); trying yfinance fallback.", norm_ticker, exc)

        # Fallback only if primary failed to retrieve price
        if price is None:
            try:
                yf_price, yf_beta, yf_mc = _fetch_via_yfinance_fallback(norm_ticker)
                price = yf_price if price is None else price
                beta = yf_beta if beta is None else beta
                market_cap = yf_mc if market_cap is None else market_cap
                if price is not None or market_cap is not None:
                    source = "yfinance_info_fallback"
            except Exception as exc:
                logger.warning("yfinance fallback failed for %s: %s", norm_ticker, exc)

        if price is None and market_cap is None and beta is None:
            if cached:
                return {**cached, "source": "sqlite_stale_cache"}
            return {
                "ticker": norm_ticker,
                "price": None,
                "beta": None,
                "market_cap": None,
                "fetched_at": None,
                "source": "unavailable",
            }

        now_iso = datetime.now(timezone.utc).isoformat()
        snapshot = {
            "ticker": norm_ticker,
            "price": price,
            "beta": beta,
            "market_cap": market_cap,
            "fetched_at": now_iso,
        }
        repo.upsert_market_snapshot(snapshot)
        return {**snapshot, "source": source}
