"""Phase 4 — Multi-company peer benchmarking aggregator & 1-page tear sheet builder."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.analytics._helpers import load_facts_index
from app.analytics.capital_alloc import compute_capital_allocation
from app.analytics.forensics import compute_forensics
from app.analytics.reverse_dcf import compute_reverse_dcf
from app.db.repository import FinancialRepository
from app.ingestion.market_client import get_market_snapshot
from app.ingestion.sec_client import build_archive_url
from app.schemas.analytics import (
    PeerCompareResponse,
    PeerComparisonRow,
    ReverseDCFRequest,
    TearSheetFilingLineage,
    TearSheetResponse,
)


def compare_peers(
    tickers: list[str],
    repo: FinancialRepository,
    dgs10_pct: float | None,
    dgs10_date: str | None,
    deduct_sbc: bool = False,
) -> PeerCompareResponse:
    """Aggregate comparable institutional metrics across tickers without crashing on banks or negative equity."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in tickers:
        t = raw.strip().upper()
        if t and t not in seen:
            seen.add(t)
            cleaned.append(t)

    rows: list[PeerComparisonRow] = []
    for ticker in cleaned:
        company = repo.get_company_by_ticker(ticker)
        if not company:
            rows.append(
                PeerComparisonRow(
                    ticker=ticker,
                    status="NOT_CACHED",
                    note=f"Ticker {ticker} is not cached in SQLite yet. Sync it first via POST /api/v1/companies/{ticker}/sync.",
                )
            )
            continue

        cik = str(company["cik"])
        fy_index, ttm_index, sorted_years = load_facts_index(repo, cik)
        market = get_market_snapshot(ticker, repo)
        market_cap = market.get("market_cap")
        raw_beta = market.get("beta")

        forensics = compute_forensics(
            company=company,
            fy_index=fy_index,
            sorted_years=sorted_years,
            market_cap=market_cap,
            deduct_sbc=deduct_sbc,
        )
        cap_alloc = compute_capital_allocation(
            company=company,
            fy_index=fy_index,
            ttm_index=ttm_index,
            sorted_years=sorted_years,
            dgs10_pct=dgs10_pct,
            dgs10_date=dgs10_date,
            market_cap=market_cap,
            raw_beta=raw_beta,
            deduct_sbc=deduct_sbc,
        )
        dcf10 = compute_reverse_dcf(
            company=company,
            fy_index=fy_index,
            ttm_index=ttm_index,
            sorted_years=sorted_years,
            dgs10_pct=dgs10_pct,
            dgs10_date=dgs10_date,
            market_cap=market_cap,
            raw_beta=raw_beta,
            request=ReverseDCFRequest(forecast_years=10, deduct_sbc=deduct_sbc),
        )

        locked = [k for k, g in forensics.guardrails.items() if not g.enabled]
        latest_roic = cap_alloc.roic_history[-1] if cap_alloc.roic_history else None
        latest_ccc = cap_alloc.ccc_history[-1] if cap_alloc.ccc_history else None
        bridge = forensics.cash_conversion_bridge

        fcf_margin = (
            (bridge.fcf_margin_ex_sbc.value if deduct_sbc else bridge.fcf_margin.value)
            if bridge
            else None
        )
        fcf_conv = (
            (
                (bridge.fcf_conversion_ex_sbc_pct.value if (deduct_sbc and bridge.fcf_conversion_ex_sbc_pct) else bridge.fcf_conversion_pct.value)
            )
            if bridge
            else None
        )

        note_parts: list[str] = []
        if locked:
            note_parts.append(f"Guardrail locked: {', '.join(locked)}")
        if latest_roic and latest_roic.status == "NOT_MEANINGFUL":
            note_parts.append("Negative/zero Invested Capital")
        if dcf10.status == "NOT_MEANINGFUL":
            note_parts.append("Reverse DCF non-convergent")

        rows.append(
            PeerComparisonRow(
                ticker=ticker,
                name=company.get("name"),
                sector_category=company.get("sector_category"),
                sic=company.get("sic"),
                country=str(company.get("country") or "US"),
                accounting_standard=str(company.get("accounting_standard") or "US-GAAP"),
                reporting_currency=str(company.get("reporting_currency") or "USD"),
                adr_ratio=float(company.get("adr_ratio") or 1.0),
                status="GUARDRAIL_PARTIAL" if locked else "OK",
                price=market.get("price"),
                market_cap=market_cap,
                enterprise_value=(
                    dcf10.value_decomposition.enterprise_value.value
                    if dcf10.value_decomposition
                    else None
                ),
                roic=latest_roic.roic.value if latest_roic else None,
                wacc=cap_alloc.wacc_buildup.wacc.value if cap_alloc.wacc_buildup else None,
                roic_wacc_spread=latest_roic.roic_wacc_spread.value if latest_roic else None,
                fcf_margin=fcf_margin,
                fcf_conversion_pct=fcf_conv,
                ccc_days=latest_ccc.ccc.value if latest_ccc else None,
                beneish_m_score=forensics.beneish.m_score.value if forensics.beneish else None,
                beneish_status=forensics.beneish.status if forensics.beneish else None,
                piotroski_score=(
                    int(round(forensics.piotroski.score.value))
                    if forensics.piotroski.score.value is not None
                    else None
                ),
                piotroski_max=forensics.piotroski.max_possible_score,
                altman_z_score=forensics.altman_z.z_score.value,
                altman_status=forensics.altman_z.status,
                pvgo_pct=(
                    dcf10.value_decomposition.pvgo_pct_of_ev.value
                    if dcf10.value_decomposition
                    else None
                ),
                implied_10y_cagr=dcf10.implied_5y_revenue_cagr.value,
                historical_5y_cagr=dcf10.historical_5y_revenue_cagr.value,
                synthetic_rating=(
                    cap_alloc.wacc_buildup.synthetic_credit_rating
                    if cap_alloc.wacc_buildup
                    else None
                ),
                guardrail_locked_models=locked,
                note="; ".join(note_parts) if note_parts else None,
            )
        )

    return PeerCompareResponse(
        tickers=cleaned,
        deduct_sbc=deduct_sbc,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        rows=rows,
    )


def _extract_filing_lineage(
    cik: str,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    ttm_index: dict[str, dict[str, Any]],
    sorted_years: list[int],
) -> list[TearSheetFilingLineage]:
    lineage: list[TearSheetFilingLineage] = []
    seen_filings: set[tuple[str | None, str | None]] = set()
    if sorted_years:
        latest_fy = sorted_years[-1]
        rev_fy = fy_index[latest_fy].get("revenue") or fy_index[latest_fy].get("total_assets")
        if rev_fy:
            accn = rev_fy.get("accession_number")
            form_t = rev_fy.get("form_type")
            seen_filings.add((form_t, accn))
            lineage.append(
                TearSheetFilingLineage(
                    label=f"Latest Annual (FY{latest_fy})",
                    form_type=form_t,
                    filing_date=rev_fy.get("filing_date"),
                    period_end=rev_fy.get("period_end"),
                    accession_number=accn,
                    sec_archive_url=build_archive_url(cik, accn),
                )
            )
    rev_ttm = ttm_index.get("revenue") or ttm_index.get("total_assets")
    if rev_ttm:
        accn = rev_ttm.get("accession_number")
        form_t = rev_ttm.get("form_type")
        if (form_t, accn) not in seen_filings:
            lineage.append(
                TearSheetFilingLineage(
                    label="Latest Period / TTM Anchor",
                    form_type=form_t,
                    filing_date=rev_ttm.get("filing_date"),
                    period_end=rev_ttm.get("period_end"),
                    accession_number=accn,
                    sec_archive_url=build_archive_url(cik, accn),
                )
            )
    return lineage


def build_tearsheet(
    company: dict[str, Any],
    repo: FinancialRepository,
    deduct_sbc: bool = False,
) -> TearSheetResponse:
    """Build consolidated 1-page printable Executive Tear Sheet payload."""
    cik = str(company["cik"])
    ticker = str(company["ticker"])
    fy_index, ttm_index, sorted_years = load_facts_index(repo, cik)
    market = get_market_snapshot(ticker, repo)
    market_cap = market.get("market_cap")
    raw_beta = market.get("beta")

    dgs10 = repo.get_latest_macro_observation("DGS10")
    fedfunds = repo.get_latest_macro_observation("FEDFUNDS")
    cpi_yoy = repo.get_latest_macro_observation("CPI_YOY")

    dgs10_pct = float(dgs10["value"]) if (dgs10 and dgs10.get("value") is not None) else None
    dgs10_date = str(dgs10["observation_date"]) if dgs10 else None
    fedfunds_pct = float(fedfunds["value"]) if (fedfunds and fedfunds.get("value") is not None) else None
    cpi_yoy_pct = float(cpi_yoy["value"]) if (cpi_yoy and cpi_yoy.get("value") is not None) else None

    forensics = compute_forensics(
        company=company,
        fy_index=fy_index,
        sorted_years=sorted_years,
        market_cap=market_cap,
        deduct_sbc=deduct_sbc,
    )
    cap_alloc = compute_capital_allocation(
        company=company,
        fy_index=fy_index,
        ttm_index=ttm_index,
        sorted_years=sorted_years,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        market_cap=market_cap,
        raw_beta=raw_beta,
        deduct_sbc=deduct_sbc,
    )
    dcf5 = compute_reverse_dcf(
        company=company,
        fy_index=fy_index,
        ttm_index=ttm_index,
        sorted_years=sorted_years,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        market_cap=market_cap,
        raw_beta=raw_beta,
        request=ReverseDCFRequest(forecast_years=5, deduct_sbc=deduct_sbc),
    )
    dcf10 = compute_reverse_dcf(
        company=company,
        fy_index=fy_index,
        ttm_index=ttm_index,
        sorted_years=sorted_years,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        market_cap=market_cap,
        raw_beta=raw_beta,
        request=ReverseDCFRequest(forecast_years=10, deduct_sbc=deduct_sbc),
    )

    return TearSheetResponse(
        ticker=ticker,
        name=str(company["name"]),
        cik=cik,
        sic=company.get("sic"),
        sic_description=company.get("sic_description"),
        sector_category=company["sector_category"],
        country=str(company.get("country") or "US"),
        accounting_standard=str(company.get("accounting_standard") or "US-GAAP"),
        reporting_currency=str(company.get("reporting_currency") or "USD"),
        adr_ratio=float(company.get("adr_ratio") or 1.0),
        fiscal_year_end_mmdd=company.get("fiscal_year_end_mmdd"),
        last_synced_at=company.get("last_synced_at"),
        deduct_sbc=deduct_sbc,
        price=market.get("price"),
        market_cap=market_cap,
        beta=raw_beta,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        fedfunds_pct=fedfunds_pct,
        cpi_yoy_pct=cpi_yoy_pct,
        generated_at=datetime.now(timezone.utc).isoformat(),
        forensics=forensics,
        capital_allocation=cap_alloc,
        reverse_dcf_5y=dcf5,
        reverse_dcf_10y=dcf10,
        filing_lineage=_extract_filing_lineage(cik, fy_index, ttm_index, sorted_years),
    )
