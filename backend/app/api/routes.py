"""Phase 1 FastAPI routes: sync, profile, financials, macro snapshot, and cached companies."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.analytics._helpers import load_facts_index
from app.analytics.capital_alloc import compute_capital_allocation
from app.analytics.forensics import compute_forensics
from app.analytics.macro_stress import compute_macro_stress
from app.analytics.peers import build_tearsheet, compare_peers
from app.analytics.reverse_dcf import compute_reverse_dcf
from app.config import settings
from app.db.repository import FinancialRepository
from app.ingestion.fred_client import CPI_YOY_SERIES_ID, FREDClient, FREDClientError
from app.ingestion.fx_client import load_fx_provider
from app.ingestion.market_client import get_market_snapshot
from app.ingestion.sec_client import SECClient, SECClientError, build_archive_url
from app.normalization.ifrs_parser import (
    CROSS_BORDER_ADR_CONFIG,
    IFRS_TAG_WATERFALLS,
    has_ifrs_annual_facts,
    parse_ifrs_company_facts,
)
from app.normalization.sector_guardrails import classify_sic, get_guardrail_summary
from app.normalization.taxonomy_map import METRIC_SPEC_MAP, STATEMENT_METRICS
from app.normalization.xbrl_parser import parse_company_facts
from app.schemas.analytics import (
    CapitalAllocationResponse,
    ForensicsResponse,
    MacroStressResponse,
    PeerCompareResponse,
    ReverseDCFRequest,
    ReverseDCFResponse,
    TearSheetResponse,
)
from app.schemas.financials import (
    AuditedValue,
    CachedCompanySummary,
    CompanyProfile,
    FinancialPeriodPayload,
    FinancialsResponse,
    MacroObservation,
    MacroSnapshotResponse,
    ModelEligibilitySchema,
    Provenance,
    SyncResponse,
)

router = APIRouter(prefix="/api/v1")


def get_repository() -> FinancialRepository:
    return FinancialRepository(settings.resolved_db_path)


def _missing_audited_value(
    metric: str,
    fiscal_year: int,
    fiscal_period: str,
    accounting_standard: str = "US-GAAP",
) -> AuditedValue:
    spec = METRIC_SPEC_MAP[metric]
    if accounting_standard == "IFRS":
        ifrs_tags = [f"ifrs-full:{t}" for t in IFRS_TAG_WATERFALLS.get(metric, ())[:3]]
        tag_desc = ", ".join(ifrs_tags) if ifrs_tags else f"ifrs-full:{metric}"
        missing_msg = (
            f"No matching IFRS 20-F XBRL tag ({tag_desc}) "
            "or derived accounting identity available for this period."
        )
    else:
        missing_msg = (
            f"No matching US-GAAP XBRL tag ({', '.join(spec.tags[:3])}) "
            "or derived accounting identity available for this period."
        )
    return AuditedValue(
        canonical_metric=metric,
        value=None,
        unit=spec.unit,
        provenance=Provenance(
            raw_xbrl_tag=None,
            accession_number=None,
            filing_date=None,
            form_type=None,
            period_start=None,
            period_end=None,
            fiscal_year=fiscal_year,
            fiscal_period=fiscal_period,  # type: ignore[arg-type]
            derivation_method="missing",
            formula_note=None,
            sec_archive_url=None,
            missing_reason=missing_msg,
        ),
    )


def _row_to_audited_value(row: dict[str, object], cik: str) -> AuditedValue:
    val = row.get("value")
    accn = row.get("accession_number")
    missing_reason = (
        str(row.get("formula_note") or "Value unavailable in SEC filing.")
        if val is None
        else None
    )
    return AuditedValue(
        canonical_metric=str(row["canonical_metric"]),
        value=float(val) if val is not None else None,
        unit=str(row["unit"]),  # type: ignore[arg-type]
        provenance=Provenance(
            raw_xbrl_tag=str(row["raw_xbrl_tag"]) if row.get("raw_xbrl_tag") else None,
            accession_number=str(accn) if accn else None,
            filing_date=str(row["filing_date"]) if row.get("filing_date") else None,
            form_type=str(row["form_type"]) if row.get("form_type") else None,
            period_start=str(row["period_start"]) if row.get("period_start") else None,
            period_end=str(row["period_end"]) if row.get("period_end") else None,
            fiscal_year=int(row["fiscal_year"]),  # type: ignore[arg-type]
            fiscal_period=str(row["fiscal_period"]),  # type: ignore[arg-type]
            derivation_method=str(row["derivation_method"]),
            formula_note=str(row["formula_note"]) if row.get("formula_note") else None,
            sec_archive_url=build_archive_url(cik, str(accn) if accn else None),
            missing_reason=missing_reason,
        ),
    )


def sync_company_ticker(ticker: str, repo: FinancialRepository | None = None) -> SyncResponse:
    """Reusable sync helper used by both POST /sync and verification scripts."""
    norm_ticker = ticker.upper().strip()
    if not norm_ticker:
        raise ValueError("Ticker cannot be empty")
    repository = repo or get_repository()

    with SECClient() as sec:
        cik = sec.get_cik_for_ticker(norm_ticker)
        submissions = sec.get_submissions(cik)
        company_facts = sec.get_company_facts(cik)

    name = str(submissions.get("name") or norm_ticker).strip()
    sic = str(submissions.get("sic")).strip() if submissions.get("sic") else None
    sic_desc = str(submissions.get("sicDescription")).strip() if submissions.get("sicDescription") else None
    raw_fye = str(submissions.get("fiscalYearEnd")).strip() if submissions.get("fiscalYearEnd") else None
    sector_category = classify_sic(sic)

    adr_cfg = CROSS_BORDER_ADR_CONFIG.get(norm_ticker)
    use_ifrs = adr_cfg is not None or has_ifrs_annual_facts(company_facts)

    if use_ifrs:
        country = str(adr_cfg["country"]) if adr_cfg else "INTL"
        accounting_standard = str(adr_cfg["accounting_standard"]) if adr_cfg else "IFRS"
        reporting_currency = str(adr_cfg["reporting_currency"]) if adr_cfg else "USD"
        adr_ratio = float(adr_cfg["adr_ratio"]) if adr_cfg else 1.0
        fx_provider = load_fx_provider(reporting_currency, repository)
        normalized_facts, resolved_fye = parse_ifrs_company_facts(
            company_facts_json=company_facts,
            cik=cik,
            fx_provider=fx_provider,
            reporting_currency=reporting_currency,
            fiscal_year_end_mmdd=raw_fye or "1231",
        )
        if adr_cfg is None and len(normalized_facts) == 0:
            raise ValueError(
                "Unsupported non-USD IFRS 20-F filer; currently curated for US-GAAP 10-K/10-Q "
                "and Taiwan semiconductor ADRs (TSM, UMC, ASX)."
            )
    else:
        country = "US"
        accounting_standard = "US-GAAP"
        reporting_currency = "USD"
        adr_ratio = 1.0
        normalized_facts, resolved_fye = parse_company_facts(
            company_facts_json=company_facts,
            cik=cik,
            fiscal_year_end_mmdd=raw_fye,
        )
    now_iso = datetime.now(timezone.utc).isoformat()

    repository.upsert_company(
        {
            "cik": cik,
            "ticker": norm_ticker,
            "name": name,
            "sic": sic,
            "sic_description": sic_desc,
            "sector_category": sector_category,
            "fiscal_year_end_mmdd": resolved_fye,
            "last_synced_at": now_iso,
            "country": country,
            "accounting_standard": accounting_standard,
            "reporting_currency": reporting_currency,
            "adr_ratio": adr_ratio,
        }
    )
    facts_stored = repository.replace_financial_facts_for_company(
        cik=cik,
        facts=(f.to_db_dict() for f in normalized_facts),
    )
    fy_years = repository.get_available_fiscal_years(cik, fiscal_period="FY")

    return SyncResponse(
        ticker=norm_ticker,
        cik=cik,
        name=name,
        sector_category=sector_category,
        facts_stored=facts_stored,
        fy_years=fy_years,
        last_synced_at=now_iso,
    )


@router.post("/companies/{ticker}/sync", response_model=SyncResponse, tags=["companies"])
def sync_company(ticker: str) -> SyncResponse:
    """Ingest and normalize SEC EDGAR submissions + XBRL companyfacts into SQLite."""
    try:
        return sync_company_ticker(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SECClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/companies/cached", response_model=list[CachedCompanySummary], tags=["companies"])
def list_cached_companies() -> list[CachedCompanySummary]:
    """List locally cached companies available for instant lookup."""
    repo = get_repository()
    companies = repo.list_companies()
    summaries: list[CachedCompanySummary] = []
    for c in companies:
        fy_years = repo.get_available_fiscal_years(c["cik"], fiscal_period="FY")
        summaries.append(
            CachedCompanySummary(
                cik=c["cik"],
                ticker=c["ticker"],
                name=c["name"],
                sic=c.get("sic"),
                sector_category=c["sector_category"],
                country=str(c.get("country") or "US"),
                accounting_standard=str(c.get("accounting_standard") or "US-GAAP"),
                reporting_currency=str(c.get("reporting_currency") or "USD"),
                adr_ratio=float(c.get("adr_ratio") or 1.0),
                last_synced_at=c.get("last_synced_at"),
                fy_count=len(fy_years),
                latest_fy=fy_years[0] if fy_years else None,
            )
        )
    return summaries


@router.get("/companies/{ticker}/profile", response_model=CompanyProfile, tags=["companies"])
def get_company_profile(ticker: str) -> CompanyProfile:
    """Return company metadata, SIC classification, and model eligibility guardrails."""
    repo = get_repository()
    company = repo.get_company_by_ticker(ticker)
    if not company:
        raise HTTPException(
            status_code=404,
            detail=f"Company {ticker.upper()!r} is not cached yet. Call POST /api/v1/companies/{ticker.upper()}/sync first.",
        )
    guardrails = get_guardrail_summary(company.get("sic"))
    eligibility = {
        k: ModelEligibilitySchema(**v)
        for k, v in guardrails["model_eligibility"].items()  # type: ignore[union-attr]
    }
    market = get_market_snapshot(str(company["ticker"]), repo)
    return CompanyProfile(
        cik=company["cik"],
        ticker=company["ticker"],
        name=company["name"],
        sic=company.get("sic"),
        sic_description=company.get("sic_description"),
        sector_category=guardrails["sector_category"],  # type: ignore[arg-type]
        country=str(company.get("country") or "US"),
        accounting_standard=str(company.get("accounting_standard") or "US-GAAP"),
        reporting_currency=str(company.get("reporting_currency") or "USD"),
        adr_ratio=float(company.get("adr_ratio") or 1.0),
        fiscal_year_end_mmdd=company.get("fiscal_year_end_mmdd"),
        last_synced_at=company.get("last_synced_at"),
        price=market.get("price"),
        market_cap=market.get("market_cap"),
        beta=market.get("beta"),
        model_eligibility=eligibility,
    )


@router.get("/companies/{ticker}/financials", response_model=FinancialsResponse, tags=["companies"])
def get_company_financials(
    ticker: str,
    period: Literal["annual", "quarterly", "ttm"] = Query(default="annual"),
    years: int = Query(default=5, ge=1, le=20),
) -> FinancialsResponse:
    """Return canonical financial statements with full XBRL provenance per line item."""
    repo = get_repository()
    company = repo.get_company_by_ticker(ticker)
    if not company:
        raise HTTPException(
            status_code=404,
            detail=f"Company {ticker.upper()!r} is not cached yet. Call POST /api/v1/companies/{ticker.upper()}/sync first.",
        )
    cik = company["cik"]

    if period == "annual":
        fy_years = repo.get_available_fiscal_years(cik, fiscal_period="FY", limit=years)
        target_slots = [(y, "FY") for y in fy_years]
        raw_rows = repo.get_financial_facts(cik, fiscal_periods=["FY"], fiscal_years=fy_years) if fy_years else []
    elif period == "quarterly":
        target_slots = repo.get_available_quarters(cik, limit_years=years)
        raw_rows = (
            repo.get_financial_facts(
                cik,
                fiscal_periods=["Q1", "Q2", "Q3", "Q4"],
                fiscal_years=sorted({y for y, _ in target_slots}, reverse=True),
            )
            if target_slots
            else []
        )
    else:  # ttm
        raw_rows = repo.get_financial_facts(cik, fiscal_periods=["TTM"])
        ttm_years = [int(r["fiscal_year"]) for r in raw_rows]
        target_slots = [(max(ttm_years), "TTM")] if ttm_years else []

    # Build lookup (fy, fp, metric) -> row (for TTM, allow instant/flow slots across recent FY/FY+1)
    by_slot: dict[tuple[int, str, str], dict[str, object]] = {}
    ttm_by_metric: dict[str, dict[str, object]] = {}
    for row in raw_rows:
        fy, fp, metric = int(row["fiscal_year"]), str(row["fiscal_period"]), str(row["canonical_metric"])
        by_slot[(fy, fp, metric)] = row
        if fp == "TTM":
            prev = ttm_by_metric.get(metric)
            if prev is None or (str(row.get("period_end") or ""), int(row["fiscal_year"])) > (
                str(prev.get("period_end") or ""),
                int(prev["fiscal_year"]),
            ):
                ttm_by_metric[metric] = row

    periods_payload: list[FinancialPeriodPayload] = []
    for fy, fp in target_slots:
        inc: dict[str, AuditedValue] = {}
        bs: dict[str, AuditedValue] = {}
        cf: dict[str, AuditedValue] = {}
        period_ends: list[str] = []

        for stmt_name, bucket_dict in (
            ("income_statement", inc),
            ("balance_sheet", bs),
            ("cash_flow", cf),
        ):
            for metric in STATEMENT_METRICS[stmt_name]:  # type: ignore[index]
                row = ttm_by_metric.get(metric) if fp == "TTM" else by_slot.get((fy, fp, metric))
                if row is not None:
                    audited = _row_to_audited_value(row, cik)
                    if audited.provenance.period_end:
                        period_ends.append(audited.provenance.period_end)
                else:
                    audited = _missing_audited_value(
                        metric,
                        fy,
                        fp,
                        accounting_standard=str(company.get("accounting_standard") or "US-GAAP"),
                    )
                bucket_dict[metric] = audited

        periods_payload.append(
            FinancialPeriodPayload(
                fiscal_year=fy,
                fiscal_period=fp,  # type: ignore[arg-type]
                period_end=max(period_ends) if period_ends else None,
                income_statement=inc,
                balance_sheet=bs,
                cash_flow=cf,
            )
        )

    return FinancialsResponse(
        ticker=company["ticker"],
        cik=cik,
        period_mode=period,
        periods=periods_payload,
    )


@router.get("/macro/snapshot", response_model=MacroSnapshotResponse, tags=["macro"])
def get_macro_snapshot(refresh: bool = Query(default=False)) -> MacroSnapshotResponse:
    """Return latest FRED macro snapshot (DGS10, FEDFUNDS, CPIAUCSL, derived CPI YoY)."""
    repo = get_repository()
    series_meta = {
        "DGS10": ("%", "10-Year US Treasury Constant Maturity Yield (Risk-Free Rate)"),
        "FEDFUNDS": ("%", "Federal Funds Effective Rate"),
        "CPIAUCSL": ("Index (1982-84=100)", "CPI for All Urban Consumers"),
        CPI_YOY_SERIES_ID: ("%", "Year-over-Year CPI Inflation Rate (computed from CPIAUCSL)"),
    }
    sources: dict[str, str] = {}

    need_fetch = refresh or any(repo.get_latest_macro_observation(sid) is None for sid in series_meta)
    if need_fetch:
        try:
            with FREDClient() as fred:
                bundle = fred.fetch_macro_bundle()
            repo.upsert_macro_series(bundle["observations"])
            sources = bundle["sources"]
        except FREDClientError as exc:
            # If we have no cached data at all, return 502
            if all(repo.get_latest_macro_observation(sid) is None for sid in series_meta):
                raise HTTPException(status_code=502, detail=str(exc)) from exc

    def _build_obs(sid: str) -> MacroObservation | None:
        row = repo.get_latest_macro_observation(sid)
        if not row:
            return None
        unit, desc = series_meta[sid]
        return MacroObservation(
            series_id=sid,
            observation_date=row["observation_date"],
            value=row["value"],
            unit=unit,
            description=desc,
            source=sources.get(sid, "sqlite_cache"),
            fetched_at=row["fetched_at"],
        )

    dgs10 = _build_obs("DGS10")
    fedfunds = _build_obs("FEDFUNDS")
    cpiaucsl = _build_obs("CPIAUCSL")
    cpi_yoy = _build_obs(CPI_YOY_SERIES_ID)
    fetched_at = next(
        (o.fetched_at for o in (dgs10, fedfunds, cpiaucsl, cpi_yoy) if o and o.fetched_at),
        None,
    )
    return MacroSnapshotResponse(
        dgs10=dgs10,
        fedfunds=fedfunds,
        cpiaucsl=cpiaucsl,
        cpi_yoy=cpi_yoy,
        fetched_at=fetched_at,
    )


# ======================================================================
# Phase 2 — Deterministic Analytics Endpoints
# ======================================================================
def _require_company(repo: FinancialRepository, ticker: str) -> dict[str, object]:
    company = repo.get_company_by_ticker(ticker)
    if not company:
        raise HTTPException(
            status_code=404,
            detail=f"Company {ticker.upper()!r} is not cached yet. Call POST /api/v1/companies/{ticker.upper()}/sync first.",
        )
    return company


def _ensure_macro_cached(repo: FinancialRepository) -> tuple[float | None, str | None]:
    dgs10 = repo.get_latest_macro_observation("DGS10")
    if dgs10 is None:
        try:
            with FREDClient() as fred:
                bundle = fred.fetch_macro_bundle()
            repo.upsert_macro_series(bundle["observations"])
            dgs10 = repo.get_latest_macro_observation("DGS10")
        except FREDClientError:
            return None, None
    if dgs10 is None:
        return None, None
    return (
        float(dgs10["value"]) if dgs10.get("value") is not None else None,
        str(dgs10["observation_date"]) if dgs10.get("observation_date") else None,
    )


@router.get("/companies/{ticker}/forensics", response_model=ForensicsResponse, tags=["analytics"])
def get_company_forensics(
    ticker: str,
    deduct_sbc: bool = Query(default=False),
) -> ForensicsResponse:
    """Pillar 1: Cash Conversion Bridge, Sloan, Beneish, Piotroski, Altman Z, 5-Step DuPont."""
    repo = get_repository()
    company = _require_company(repo, ticker)
    fy_index, _ttm_index, sorted_years = load_facts_index(repo, str(company["cik"]))
    market = get_market_snapshot(str(company["ticker"]), repo)
    return compute_forensics(
        company=company,
        fy_index=fy_index,
        sorted_years=sorted_years,
        market_cap=market.get("market_cap"),
        deduct_sbc=deduct_sbc,
    )


@router.get("/companies/{ticker}/capital-allocation", response_model=CapitalAllocationResponse, tags=["analytics"])
def get_company_capital_allocation(
    ticker: str,
    deduct_sbc: bool = Query(default=False),
) -> CapitalAllocationResponse:
    """Pillar 2: 5Y Capital Allocation Scorecard, ROIC vs. Damodaran WACC, EVA & CCC."""
    repo = get_repository()
    company = _require_company(repo, ticker)
    fy_index, ttm_index, sorted_years = load_facts_index(repo, str(company["cik"]))
    dgs10_pct, dgs10_date = _ensure_macro_cached(repo)
    market = get_market_snapshot(str(company["ticker"]), repo)
    return compute_capital_allocation(
        company=company,
        fy_index=fy_index,
        ttm_index=ttm_index,
        sorted_years=sorted_years,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        market_cap=market.get("market_cap"),
        raw_beta=market.get("beta"),
        deduct_sbc=deduct_sbc,
    )


@router.post("/companies/{ticker}/reverse-dcf", response_model=ReverseDCFResponse, tags=["analytics"])
def post_company_reverse_dcf(
    ticker: str,
    payload: ReverseDCFRequest = ReverseDCFRequest(),
) -> ReverseDCFResponse:
    """Pillar 3: Steady-State vs. PVGO, Implied 5Y Revenue CAGR Solver & 5x5 Sensitivity Heatmap."""
    repo = get_repository()
    company = _require_company(repo, ticker)
    fy_index, ttm_index, sorted_years = load_facts_index(repo, str(company["cik"]))
    dgs10_pct, dgs10_date = _ensure_macro_cached(repo)
    market = get_market_snapshot(str(company["ticker"]), repo)
    return compute_reverse_dcf(
        company=company,
        fy_index=fy_index,
        ttm_index=ttm_index,
        sorted_years=sorted_years,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        market_cap=market.get("market_cap"),
        raw_beta=market.get("beta"),
        request=payload,
    )


@router.get("/companies/{ticker}/macro-stress", response_model=MacroStressResponse, tags=["analytics"])
def get_company_macro_stress(ticker: str) -> MacroStressResponse:
    """Macro Stress Overlay: 5Y Operating Margin & Interest Coverage vs. FRED FEDFUNDS & CPI YoY."""
    repo = get_repository()
    company = _require_company(repo, ticker)
    fy_index, _ttm_index, sorted_years = load_facts_index(repo, str(company["cik"]))
    _ensure_macro_cached(repo)
    return compute_macro_stress(
        company=company,
        fy_index=fy_index,
        sorted_years=sorted_years,
        repo=repo,
    )


# ======================================================================
# Phase 4 — Peer Benchmarking & Printable Executive Tear Sheet
# ======================================================================
@router.get("/peers/compare", response_model=PeerCompareResponse, tags=["peers"])
def get_peers_compare(
    tickers: str = Query(default="AAPL,MSFT,GOOGL,META", description="Comma-separated ticker symbols"),
    deduct_sbc: bool = Query(default=False),
) -> PeerCompareResponse:
    """Compare multiple cached companies side by side with sector guardrails honored."""
    repo = get_repository()
    dgs10_pct, dgs10_date = _ensure_macro_cached(repo)
    ticker_list = [t.strip().upper() for t in tickers.split(",") if t.strip()]
    if not ticker_list:
        raise HTTPException(status_code=400, detail="Provide at least one ticker in 'tickers' query param.")
    return compare_peers(
        tickers=ticker_list,
        repo=repo,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        deduct_sbc=deduct_sbc,
    )


@router.get("/companies/{ticker}/tearsheet", response_model=TearSheetResponse, tags=["analytics"])
def get_company_tearsheet(
    ticker: str,
    deduct_sbc: bool = Query(default=False),
) -> TearSheetResponse:
    """Consolidated 1-page printable Executive Tear Sheet payload."""
    repo = get_repository()
    company = _require_company(repo, ticker)
    _ensure_macro_cached(repo)
    return build_tearsheet(company=company, repo=repo, deduct_sbc=deduct_sbc)
