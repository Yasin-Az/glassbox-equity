"""Pydantic v2 schemas for Phase 2 deterministic analytics engines."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.normalization.sector_guardrails import SectorCategory

MetricStatus = Literal[
    "OK",
    "SAFE",
    "GREY",
    "DISTRESSED",
    "CAUTION",
    "ELEVATED_RISK",
    "STRONG",
    "MODERATE",
    "WEAK",
    "INCOMPLETE",
    "NOT_MEANINGFUL",
    "DISABLED_BY_GUARDRAIL",
    "UNAVAILABLE",
]


class InputProvenance(BaseModel):
    """Linked Phase 1 XBRL, FRED, or market-snapshot provenance for an analytics input."""

    label: str
    value: float | None = None
    unit: str | None = None
    source: Literal["SEC_EDGAR", "FRED", "MARKET_SNAPSHOT", "ASSUMPTION", "DERIVED"] = "SEC_EDGAR"
    raw_xbrl_tag: str | None = None
    accession_number: str | None = None
    filing_date: str | None = None
    form_type: str | None = None
    fiscal_year: int | None = None
    fiscal_period: str | None = None
    derivation_method: str | None = None
    formula_note: str | None = None
    sec_archive_url: str | None = None
    missing_reason: str | None = None


class AuditedMetric(BaseModel):
    """Standard Glass-Box output container for every calculated Phase 2 metric."""

    name: str
    label: str
    value: float | None = None
    unit: str  # "USD", "ratio", "pct", "score", "days", "multiple"
    format_hint: str = "number"  # "currency_billions", "percent", "decimal_2", "integer", "days"
    formula: str
    inputs: list[InputProvenance] = Field(default_factory=list)
    status: MetricStatus = "OK"
    interpretation: str | None = None
    rationale: str | None = None
    not_meaningful_reason: str | None = None


class ModelGuardrailStatus(BaseModel):
    model_name: str
    enabled: bool
    status: Literal["ENABLED", "ENABLED_WITH_NOTE", "DISABLED_BY_GUARDRAIL"]
    reason: str | None = None


# ======================================================================
# Pillar 1 — Earnings Quality & Forensics
# ======================================================================
class WaterfallStep(BaseModel):
    key: str
    label: str
    value: float | None = None
    step_type: Literal["base", "add", "subtract", "subtotal", "total"]
    formula: str
    inputs: list[InputProvenance] = Field(default_factory=list)


class CashConversionBridgeResult(BaseModel):
    status: MetricStatus = "OK"
    guardrail_note: str | None = None
    fiscal_year: int | None = None
    fiscal_period: str | None = None
    deduct_sbc: bool
    steps: list[WaterfallStep] = Field(default_factory=list)
    standard_fcf: AuditedMetric
    fcf_ex_sbc: AuditedMetric
    fcf_margin: AuditedMetric
    fcf_margin_ex_sbc: AuditedMetric
    fcf_conversion_pct: AuditedMetric
    fcf_conversion_ex_sbc_pct: AuditedMetric | None = None
    sbc_pct_of_ocf: AuditedMetric


class BeneishComponent(BaseModel):
    key: str
    label: str
    value: float | None = None
    formula: str
    inputs: list[InputProvenance] = Field(default_factory=list)
    note: str | None = None


class BeneishYearResult(BaseModel):
    fiscal_year: int
    status: MetricStatus
    m_score: AuditedMetric
    components: list[BeneishComponent] = Field(default_factory=list)
    missing_components: list[str] = Field(default_factory=list)


class PiotroskiSignal(BaseModel):
    key: str
    category: Literal["PROFITABILITY", "LEVERAGE_LIQUIDITY", "EFFICIENCY"]
    label: str
    passed: bool | None = None
    status: Literal["PASS", "FAIL", "WARNING_SPLIT_UNADJUSTED", "MISSING_DATA"]
    current_value: float | None = None
    prior_value: float | None = None
    formula: str
    note: str | None = None
    inputs: list[InputProvenance] = Field(default_factory=list)


class PiotroskiResult(BaseModel):
    fiscal_year: int | None = None
    status: MetricStatus
    score: AuditedMetric
    max_possible_score: int = 9
    evaluated_signals: int = 0
    signals: list[PiotroskiSignal] = Field(default_factory=list)


class AltmanZResult(BaseModel):
    fiscal_year: int | None = None
    status: MetricStatus
    z_score: AuditedMetric
    components: list[AuditedMetric] = Field(default_factory=list)


class DuPontYearResult(BaseModel):
    fiscal_year: int
    status: MetricStatus
    roe: AuditedMetric
    tax_burden: AuditedMetric
    interest_burden: AuditedMetric
    operating_margin: AuditedMetric
    asset_turnover: AuditedMetric
    financial_leverage: AuditedMetric
    not_meaningful_reason: str | None = None


class ForensicsResponse(BaseModel):
    ticker: str
    cik: str
    sector_category: SectorCategory
    sic: str | None = None
    deduct_sbc: bool
    guardrails: dict[str, ModelGuardrailStatus]
    cash_conversion_bridge: CashConversionBridgeResult | None = None
    sloan_accruals: AuditedMetric
    beneish: BeneishYearResult | None = None
    beneish_history: list[BeneishYearResult] = Field(default_factory=list)
    piotroski: PiotroskiResult
    altman_z: AltmanZResult
    dupont_5y: list[DuPontYearResult] = Field(default_factory=list)


# ======================================================================
# Pillar 2 — Capital Allocation & Value Creation
# ======================================================================
class CapitalAllocationYear(BaseModel):
    fiscal_year: int
    ocf: float | None = None
    capex: float | None = None
    rd_expense: float | None = None
    acquisitions: float | None = None
    share_repurchases: float | None = None
    dividends_paid: float | None = None
    total_deployed: float | None = None
    total_pool_pre_rd: float | None = None
    missing_items: list[str] = Field(default_factory=list)


class CapitalAllocationScorecard(BaseModel):
    years: list[CapitalAllocationYear] = Field(default_factory=list)
    cumulative_ocf: AuditedMetric
    cumulative_pool_pre_rd: AuditedMetric
    cumulative_capex: AuditedMetric
    cumulative_rd: AuditedMetric
    cumulative_acquisitions: AuditedMetric
    cumulative_buybacks: AuditedMetric
    cumulative_dividends: AuditedMetric
    pct_shares_of_pool: dict[str, float | None] = Field(default_factory=dict)


class WACCBuildUp(BaseModel):
    status: MetricStatus
    risk_free_rate: AuditedMetric
    erp: AuditedMetric
    raw_beta: float | None = None
    beta_used: AuditedMetric
    cost_of_equity: AuditedMetric
    interest_coverage: AuditedMetric
    synthetic_credit_rating: str | None = None
    default_spread: float | None = None
    cost_of_debt_pretax: AuditedMetric
    country_default_spread: float = 0.0
    country_risk_premium: AuditedMetric | None = None
    statutory_tax_rate: AuditedMetric
    cost_of_debt_aftertax: AuditedMetric
    equity_weight: AuditedMetric
    debt_weight: AuditedMetric
    wacc: AuditedMetric
    rating_basis_note: str | None = None


class ROICYearResult(BaseModel):
    fiscal_year: int
    status: MetricStatus
    nopat: AuditedMetric
    effective_tax_rate: AuditedMetric
    total_debt: AuditedMetric
    excess_cash: AuditedMetric
    invested_capital: AuditedMetric
    avg_invested_capital: AuditedMetric
    roic: AuditedMetric
    wacc: AuditedMetric
    roic_wacc_spread: AuditedMetric
    economic_profit: AuditedMetric
    not_meaningful_reason: str | None = None


class CCCYearResult(BaseModel):
    fiscal_year: int
    status: MetricStatus
    dso: AuditedMetric
    dio: AuditedMetric
    dpo: AuditedMetric
    ccc: AuditedMetric


class CapitalAllocationResponse(BaseModel):
    ticker: str
    cik: str
    sector_category: SectorCategory
    sic: str | None = None
    deduct_sbc: bool
    sbc_accounting_note: str
    guardrails: dict[str, ModelGuardrailStatus]
    scorecard: CapitalAllocationScorecard
    wacc_buildup: WACCBuildUp | None = None
    roic_history: list[ROICYearResult] = Field(default_factory=list)
    ccc_history: list[CCCYearResult] = Field(default_factory=list)


# ======================================================================
# Pillar 3 — Reverse DCF & Market Expectations
# ======================================================================
class ReverseDCFRequest(BaseModel):
    target_margin: float | None = Field(default=None, ge=-0.5, le=0.9)
    sales_to_capital: float | None = Field(default=None, gt=0.05, le=50.0)
    erp: float = Field(default=0.046, gt=0.01, le=0.12)
    terminal_growth: float | None = Field(default=None, ge=0.0, le=0.05)
    forecast_years: Literal[5, 10] = Field(default=5)
    deduct_sbc: bool = Field(default=True)


class ValueDecomposition(BaseModel):
    status: MetricStatus
    enterprise_value: AuditedMetric
    steady_state_ev: AuditedMetric
    pvgo: AuditedMetric
    pvgo_pct_of_ev: AuditedMetric
    nopat_ttm: AuditedMetric


class SensitivityCell(BaseModel):
    margin: float
    wacc: float
    implied_ev: float | None = None
    implied_equity_value: float | None = None
    vs_market_cap_pct: float | None = None
    implied_cagr: float | None = None


class SensitivityHeatmap(BaseModel):
    margin_axis: list[float] = Field(default_factory=list)
    wacc_axis: list[float] = Field(default_factory=list)
    cells: list[SensitivityCell] = Field(default_factory=list)


class ReverseDCFResponse(BaseModel):
    ticker: str
    cik: str
    sector_category: SectorCategory
    sic: str | None = None
    status: MetricStatus
    guardrails: dict[str, ModelGuardrailStatus]
    deduct_sbc: bool
    forecast_years: Literal[5, 10] = 5
    sbc_note: str
    assumptions: dict[str, AuditedMetric] = Field(default_factory=dict)
    wacc_buildup: WACCBuildUp | None = None
    value_decomposition: ValueDecomposition | None = None
    terminal_reinvestment_rate: float | None = None
    implied_5y_revenue_cagr: AuditedMetric
    historical_5y_revenue_cagr: AuditedMetric
    implied_vs_historical_spread: AuditedMetric
    sensitivity_heatmap: SensitivityHeatmap | None = None
    diagnostic_note: str | None = None


# ======================================================================
# Macro Stress Overlay
# ======================================================================
class MacroStressPoint(BaseModel):
    fiscal_year: int
    period_end: str | None = None
    operating_margin: AuditedMetric
    interest_coverage: AuditedMetric
    fedfunds_avg_pct: float | None = None
    cpi_yoy_avg_pct: float | None = None
    dgs10_avg_pct: float | None = None


class MacroStressResponse(BaseModel):
    ticker: str
    cik: str
    sector_category: SectorCategory
    sic: str | None = None
    points: list[MacroStressPoint] = Field(default_factory=list)
    resilience_summary: str


# ======================================================================
# Phase 4 — Peer Benchmarking & Printable Executive Tear Sheet
# ======================================================================
class PeerComparisonRow(BaseModel):
    ticker: str
    name: str | None = None
    sector_category: SectorCategory | None = None
    sic: str | None = None
    country: str = "US"
    accounting_standard: str = "US-GAAP"
    reporting_currency: str = "USD"
    adr_ratio: float = 1.0
    status: Literal["OK", "GUARDRAIL_PARTIAL", "NOT_CACHED"] = "OK"
    price: float | None = None
    market_cap: float | None = None
    enterprise_value: float | None = None
    roic: float | None = None
    wacc: float | None = None
    roic_wacc_spread: float | None = None
    fcf_margin: float | None = None
    fcf_conversion_pct: float | None = None
    ccc_days: float | None = None
    beneish_m_score: float | None = None
    beneish_status: MetricStatus | None = None
    piotroski_score: int | None = None
    piotroski_max: int | None = None
    altman_z_score: float | None = None
    altman_status: MetricStatus | None = None
    pvgo_pct: float | None = None
    implied_10y_cagr: float | None = None
    historical_5y_cagr: float | None = None
    synthetic_rating: str | None = None
    guardrail_locked_models: list[str] = Field(default_factory=list)
    note: str | None = None


class PeerCompareResponse(BaseModel):
    tickers: list[str]
    deduct_sbc: bool
    dgs10_pct: float | None = None
    dgs10_date: str | None = None
    rows: list[PeerComparisonRow] = Field(default_factory=list)


class TearSheetFilingLineage(BaseModel):
    label: str
    form_type: str | None = None
    filing_date: str | None = None
    period_end: str | None = None
    accession_number: str | None = None
    sec_archive_url: str | None = None


class TearSheetResponse(BaseModel):
    ticker: str
    name: str
    cik: str
    sic: str | None = None
    sic_description: str | None = None
    sector_category: SectorCategory
    fiscal_year_end_mmdd: str | None = None
    last_synced_at: str | None = None
    country: str = "US"
    accounting_standard: str = "US-GAAP"
    reporting_currency: str = "USD"
    adr_ratio: float = 1.0
    deduct_sbc: bool
    price: float | None = None
    market_cap: float | None = None
    beta: float | None = None
    dgs10_pct: float | None = None
    dgs10_date: str | None = None
    fedfunds_pct: float | None = None
    cpi_yoy_pct: float | None = None
    generated_at: str
    forensics: ForensicsResponse
    capital_allocation: CapitalAllocationResponse
    reverse_dcf_5y: ReverseDCFResponse
    reverse_dcf_10y: ReverseDCFResponse
    filing_lineage: list[TearSheetFilingLineage] = Field(default_factory=list)
