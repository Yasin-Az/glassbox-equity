export type SectorCategory =
  | "BANK_FINANCIAL"
  | "INSURANCE"
  | "REIT"
  | "UTILITY"
  | "GENERAL_CORPORATE";

export type MetricStatus =
  | "OK"
  | "SAFE"
  | "GREY"
  | "DISTRESSED"
  | "CAUTION"
  | "ELEVATED_RISK"
  | "STRONG"
  | "MODERATE"
  | "WEAK"
  | "INCOMPLETE"
  | "NOT_MEANINGFUL"
  | "DISABLED_BY_GUARDRAIL"
  | "UNAVAILABLE";

export type FiscalPeriod = "FY" | "Q1" | "Q2" | "Q3" | "Q4" | "TTM";

// ======================================================================
// Phase 1 Schemas (mirrors backend/app/schemas/financials.py)
// ======================================================================
export interface Provenance {
  raw_xbrl_tag: string | null;
  accession_number: string | null;
  filing_date: string | null;
  form_type: string | null;
  period_start: string | null;
  period_end: string | null;
  fiscal_year: number;
  fiscal_period: FiscalPeriod;
  derivation_method: string;
  formula_note: string | null;
  sec_archive_url: string | null;
  missing_reason: string | null;
}

export interface AuditedValue {
  canonical_metric: string;
  value: number | null;
  unit: "USD" | "shares";
  provenance: Provenance;
}

export interface ModelEligibility {
  enabled: boolean;
  reason: string | null;
}

export interface CompanyProfile {
  cik: string;
  ticker: string;
  name: string;
  sic: string | null;
  sic_description: string | null;
  sector_category: SectorCategory;
  country: string;
  accounting_standard: string;
  reporting_currency: string;
  adr_ratio: number;
  fiscal_year_end_mmdd: string | null;
  last_synced_at: string | null;
  price: number | null;
  market_cap: number | null;
  beta: number | null;
  model_eligibility: Record<string, ModelEligibility>;
}

export interface CachedCompanySummary {
  cik: string;
  ticker: string;
  name: string;
  sic: string | null;
  sector_category: SectorCategory;
  country: string;
  accounting_standard: string;
  reporting_currency: string;
  adr_ratio: number;
  last_synced_at: string | null;
  fy_count: number;
  latest_fy: number | null;
}

export interface FinancialPeriodPayload {
  fiscal_year: number;
  fiscal_period: FiscalPeriod;
  period_end: string | null;
  income_statement: Record<string, AuditedValue>;
  balance_sheet: Record<string, AuditedValue>;
  cash_flow: Record<string, AuditedValue>;
}

export interface FinancialsResponse {
  ticker: string;
  cik: string;
  period_mode: "annual" | "quarterly" | "ttm";
  periods: FinancialPeriodPayload[];
}

export interface SyncResponse {
  ticker: string;
  cik: string;
  name: string;
  sector_category: SectorCategory;
  facts_stored: number;
  fy_years: number[];
  last_synced_at: string;
}

export interface MacroObservation {
  series_id: string;
  observation_date: string;
  value: number | null;
  unit: string;
  description: string;
  source: string | null;
  fetched_at: string | null;
}

export interface MacroSnapshotResponse {
  dgs10: MacroObservation | null;
  fedfunds: MacroObservation | null;
  cpiaucsl: MacroObservation | null;
  cpi_yoy: MacroObservation | null;
  fetched_at: string | null;
}

// ======================================================================
// Phase 2 Schemas (mirrors backend/app/schemas/analytics.py)
// ======================================================================
export interface InputProvenance {
  label: string;
  value: number | null;
  unit: string | null;
  source: "SEC_EDGAR" | "FRED" | "MARKET_SNAPSHOT" | "ASSUMPTION" | "DERIVED";
  raw_xbrl_tag: string | null;
  accession_number: string | null;
  filing_date: string | null;
  form_type: string | null;
  fiscal_year: number | null;
  fiscal_period: string | null;
  derivation_method: string | null;
  formula_note: string | null;
  sec_archive_url: string | null;
  missing_reason: string | null;
}

export interface AuditedMetric {
  name: string;
  label: string;
  value: number | null;
  unit: string;
  format_hint: string;
  formula: string;
  inputs: InputProvenance[];
  status: MetricStatus;
  interpretation: string | null;
  rationale: string | null;
  not_meaningful_reason: string | null;
}

export interface ModelGuardrailStatus {
  model_name: string;
  enabled: boolean;
  status: "ENABLED" | "ENABLED_WITH_NOTE" | "DISABLED_BY_GUARDRAIL";
  reason: string | null;
}

export interface WaterfallStep {
  key: string;
  label: string;
  value: number | null;
  step_type: "base" | "add" | "subtract" | "subtotal" | "total";
  formula: string;
  inputs: InputProvenance[];
}

export interface CashConversionBridgeResult {
  status: MetricStatus;
  guardrail_note: string | null;
  fiscal_year: number | null;
  fiscal_period: string | null;
  deduct_sbc: boolean;
  steps: WaterfallStep[];
  standard_fcf: AuditedMetric;
  fcf_ex_sbc: AuditedMetric;
  fcf_margin: AuditedMetric;
  fcf_margin_ex_sbc: AuditedMetric;
  fcf_conversion_pct: AuditedMetric;
  fcf_conversion_ex_sbc_pct?: AuditedMetric | null;
  sbc_pct_of_ocf: AuditedMetric;
}

export interface BeneishComponent {
  key: string;
  label: string;
  value: number | null;
  formula: string;
  inputs: InputProvenance[];
  note: string | null;
}

export interface BeneishYearResult {
  fiscal_year: number;
  status: MetricStatus;
  m_score: AuditedMetric;
  components: BeneishComponent[];
  missing_components: string[];
}

export interface PiotroskiSignal {
  key: string;
  category: "PROFITABILITY" | "LEVERAGE_LIQUIDITY" | "EFFICIENCY";
  label: string;
  passed: boolean | null;
  status: "PASS" | "FAIL" | "WARNING_SPLIT_UNADJUSTED" | "MISSING_DATA";
  current_value: number | null;
  prior_value: number | null;
  formula: string;
  note: string | null;
  inputs: InputProvenance[];
}

export interface PiotroskiResult {
  fiscal_year: number | null;
  status: MetricStatus;
  score: AuditedMetric;
  max_possible_score: number;
  evaluated_signals: number;
  signals: PiotroskiSignal[];
}

export interface AltmanZResult {
  fiscal_year: number | null;
  status: MetricStatus;
  z_score: AuditedMetric;
  components: AuditedMetric[];
}

export interface DuPontYearResult {
  fiscal_year: number;
  status: MetricStatus;
  roe: AuditedMetric;
  tax_burden: AuditedMetric;
  interest_burden: AuditedMetric;
  operating_margin: AuditedMetric;
  asset_turnover: AuditedMetric;
  financial_leverage: AuditedMetric;
  not_meaningful_reason: string | null;
}

export interface ForensicsResponse {
  ticker: string;
  cik: string;
  sector_category: SectorCategory;
  sic: string | null;
  deduct_sbc: boolean;
  guardrails: Record<string, ModelGuardrailStatus>;
  cash_conversion_bridge: CashConversionBridgeResult | null;
  sloan_accruals: AuditedMetric;
  beneish: BeneishYearResult | null;
  beneish_history: BeneishYearResult[];
  piotroski: PiotroskiResult;
  altman_z: AltmanZResult;
  dupont_5y: DuPontYearResult[];
}

export interface CapitalAllocationYear {
  fiscal_year: number;
  ocf: number | null;
  capex: number | null;
  rd_expense: number | null;
  acquisitions: number | null;
  share_repurchases: number | null;
  dividends_paid: number | null;
  total_deployed: number | null;
  total_pool_pre_rd: number | null;
  missing_items: string[];
}

export interface CapitalAllocationScorecard {
  years: CapitalAllocationYear[];
  cumulative_ocf: AuditedMetric;
  cumulative_pool_pre_rd: AuditedMetric;
  cumulative_capex: AuditedMetric;
  cumulative_rd: AuditedMetric;
  cumulative_acquisitions: AuditedMetric;
  cumulative_buybacks: AuditedMetric;
  cumulative_dividends: AuditedMetric;
  pct_shares_of_pool: Record<string, number | null>;
}

export interface WACCBuildUp {
  status: MetricStatus;
  risk_free_rate: AuditedMetric;
  erp: AuditedMetric;
  country_default_spread?: number | null;
  country_risk_premium?: AuditedMetric | null;
  raw_beta: number | null;
  beta_used: AuditedMetric;
  cost_of_equity: AuditedMetric;
  interest_coverage: AuditedMetric;
  synthetic_credit_rating: string | null;
  default_spread: number | null;
  cost_of_debt_pretax: AuditedMetric;
  statutory_tax_rate: AuditedMetric;
  cost_of_debt_aftertax: AuditedMetric;
  equity_weight: AuditedMetric;
  debt_weight: AuditedMetric;
  wacc: AuditedMetric;
  rating_basis_note: string | null;
}

export interface ROICYearResult {
  fiscal_year: number;
  status: MetricStatus;
  nopat: AuditedMetric;
  effective_tax_rate: AuditedMetric;
  total_debt: AuditedMetric;
  excess_cash: AuditedMetric;
  invested_capital: AuditedMetric;
  avg_invested_capital: AuditedMetric;
  roic: AuditedMetric;
  wacc: AuditedMetric;
  roic_wacc_spread: AuditedMetric;
  economic_profit: AuditedMetric;
  not_meaningful_reason: string | null;
}

export interface CCCYearResult {
  fiscal_year: number;
  status: MetricStatus;
  dso: AuditedMetric;
  dio: AuditedMetric;
  dpo: AuditedMetric;
  ccc: AuditedMetric;
}

export interface CapitalAllocationResponse {
  ticker: string;
  cik: string;
  sector_category: SectorCategory;
  sic: string | null;
  deduct_sbc: boolean;
  sbc_accounting_note: string;
  guardrails: Record<string, ModelGuardrailStatus>;
  scorecard: CapitalAllocationScorecard;
  wacc_buildup: WACCBuildUp | null;
  roic_history: ROICYearResult[];
  ccc_history: CCCYearResult[];
}

export interface ReverseDCFRequest {
  target_margin?: number | null;
  sales_to_capital?: number | null;
  erp?: number;
  terminal_growth?: number | null;
  forecast_years?: 5 | 10;
  deduct_sbc?: boolean;
}

export interface ValueDecomposition {
  status: MetricStatus;
  enterprise_value: AuditedMetric;
  steady_state_ev: AuditedMetric;
  pvgo: AuditedMetric;
  pvgo_pct_of_ev: AuditedMetric;
  nopat_ttm: AuditedMetric;
}

export interface SensitivityCell {
  margin: number;
  wacc: number;
  implied_ev: number | null;
  implied_equity_value: number | null;
  vs_market_cap_pct: number | null;
  implied_cagr: number | null;
}

export interface SensitivityHeatmap {
  margin_axis: number[];
  wacc_axis: number[];
  cells: SensitivityCell[];
}

export interface ReverseDCFResponse {
  ticker: string;
  cik: string;
  sector_category: SectorCategory;
  sic: string | null;
  status: MetricStatus;
  guardrails: Record<string, ModelGuardrailStatus>;
  deduct_sbc: boolean;
  forecast_years: 5 | 10;
  sbc_note: string;
  assumptions: Record<string, AuditedMetric>;
  wacc_buildup: WACCBuildUp | null;
  value_decomposition: ValueDecomposition | null;
  terminal_reinvestment_rate: number | null;
  implied_5y_revenue_cagr: AuditedMetric;
  historical_5y_revenue_cagr: AuditedMetric;
  implied_vs_historical_spread: AuditedMetric;
  sensitivity_heatmap: SensitivityHeatmap | null;
  diagnostic_note: string | null;
}

export interface MacroStressPoint {
  fiscal_year: number;
  period_end: string | null;
  operating_margin: AuditedMetric;
  interest_coverage: AuditedMetric;
  fedfunds_avg_pct: number | null;
  cpi_yoy_avg_pct: number | null;
  dgs10_avg_pct: number | null;
}

export interface MacroStressResponse {
  ticker: string;
  cik: string;
  sector_category: SectorCategory;
  sic: string | null;
  points: MacroStressPoint[];
  resilience_summary: string;
}

// Unified payload accepted by AuditDrawer
export interface AuditPayload {
  title: string;
  formattedValue: string;
  status?: MetricStatus;
  formula: string;
  interpretation?: string | null;
  rationale?: string | null;
  notMeaningfulReason?: string | null;
  inputs: InputProvenance[];
}

// ======================================================================
// Phase 4 Schemas — Peer Benchmarking & Printable Tear Sheet
// ======================================================================
export interface PeerComparisonRow {
  ticker: string;
  name: string | null;
  sector_category: SectorCategory | null;
  sic: string | null;
  country: string;
  accounting_standard: string;
  reporting_currency: string;
  adr_ratio: number;
  status: "OK" | "GUARDRAIL_PARTIAL" | "NOT_CACHED";
  price: number | null;
  market_cap: number | null;
  enterprise_value: number | null;
  roic: number | null;
  wacc: number | null;
  roic_wacc_spread: number | null;
  fcf_margin: number | null;
  fcf_conversion_pct: number | null;
  ccc_days: number | null;
  beneish_m_score: number | null;
  beneish_status: MetricStatus | null;
  piotroski_score: number | null;
  piotroski_max: number | null;
  altman_z_score: number | null;
  altman_status: MetricStatus | null;
  pvgo_pct: number | null;
  implied_10y_cagr: number | null;
  historical_5y_cagr: number | null;
  synthetic_rating: string | null;
  guardrail_locked_models: string[];
  note: string | null;
}

export interface PeerCompareResponse {
  tickers: string[];
  deduct_sbc: boolean;
  dgs10_pct: number | null;
  dgs10_date: string | null;
  rows: PeerComparisonRow[];
}

export interface TearSheetFilingLineage {
  label: string;
  form_type: string | null;
  filing_date: string | null;
  period_end: string | null;
  accession_number: string | null;
  sec_archive_url: string | null;
}

export interface TearSheetResponse {
  ticker: string;
  name: string;
  cik: string;
  sic: string | null;
  sic_description: string | null;
  sector_category: SectorCategory;
  country: string;
  accounting_standard: string;
  reporting_currency: string;
  adr_ratio: number;
  fiscal_year_end_mmdd: string | null;
  last_synced_at: string | null;
  deduct_sbc: boolean;
  price: number | null;
  market_cap: number | null;
  beta: number | null;
  dgs10_pct: number | null;
  dgs10_date: string | null;
  fedfunds_pct: number | null;
  cpi_yoy_pct: number | null;
  generated_at: string;
  forensics: ForensicsResponse;
  capital_allocation: CapitalAllocationResponse;
  reverse_dcf_5y: ReverseDCFResponse;
  reverse_dcf_10y: ReverseDCFResponse;
  filing_lineage: TearSheetFilingLineage[];
}
