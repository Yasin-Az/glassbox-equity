# PROJECT_SPEC.md — GlassBox Equity
**Auditable SEC Fundamental Analysis, Earnings Quality & Reverse DCF Workbench**

---

## 1. PROJECT VISION & CORE PHILOSOPHY (NON-NEGOTIABLE)

GlassBox Equity is a full-stack fundamental analysis, forensic accounting, and reverse valuation workbench built for **US Public Equities** (SEC EDGAR + FRED macro data). It is designed to mirror the workflow of a CFA charterholder, Equity Research Analyst, or Corporate Business Analyst.

### Strict Architectural Principles
1. **NO Machine Learning Price Prediction:** Never build stock price predictors, LSTMs, technical-indicator "Buy/Sell" signals, or black-box ML scores. Every output must be grounded in deterministic corporate finance, accounting, and valuation theory.
2. **Glass-Box Audit Trail (Primary Differentiator):** Every normalized accounting figure and every calculated metric must preserve full data lineage: exact raw SEC US-GAAP XBRL tag, SEC accession number, filing date, form type (`10-K` / `10-Q`), fiscal period, derivation method, and exact formula breakdown. Users can click ANY number in the UI to inspect its origin and open the official SEC archive.
3. **Sector-Aware Guardrails:** Companies are automatically classified via SEC SIC codes. Financial institutions (Banks, Insurance) and REITs have structurally different balance sheets; the engine MUST automatically lock/disable non-applicable industrial metrics (Altman Z-Score, standard EV/EBITDA, standard ROIC/FCFF) and display a concise accounting explanation instead of outputting misleading numbers.
4. **60-Second Portfolio Demoability:** All SEC filings and FRED macro series are cached locally in SQLite. The repo ships with a pre-seeded database of 15 diverse flagship companies so any reviewer can explore the live deployed app in under 1 second without API latency or rate-limit errors, while still allowing on-demand live sync for any US ticker.
5. **No Fake/Mock Fallbacks:** Never silently substitute hardcoded numbers or mock data when an XBRL tag is missing. Explicitly return `null` with a clear `missing_reason` in provenance so audit integrity is never compromised.

---

## 2. SYSTEM ARCHITECTURE & TECH STACK

### High-Level Architecture
`SEC EDGAR REST API` + `FRED API/CSV` + `yfinance (Price/Beta only)`
        │
        ▼
`Python Ingestion & XBRL Normalization Engine` (Strict rate limit + Restatement resolution)
        │
        ▼
`SQLite Local Store` (Normalized Canonical Facts + Full XBRL Provenance + Macro Cache)
        │
        ▼
`Deterministic Analytics Layer` (Forensics | Capital Allocation | Reverse DCF | Guardrails)
        │
        ▼
`FastAPI REST Layer` ──► `Next.js + Tailwind + Apache ECharts Terminal UI` + `Printable Tear Sheet`

### Tech Stack
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, Pandas, NumPy, SciPy (root-finding for Reverse DCF), `httpx`, `sqlite3` (clean repository pattern, no heavy ORM), `pytest`.
- **Frontend:** Next.js (App Router, TypeScript), Tailwind CSS, Apache ECharts (`echarts`), Lucide Icons.
- **External Data Sources:**
  - **SEC EDGAR (ALL historical financials):**
    - Ticker-to-CIK: `https://www.sec.gov/files/company_tickers.json`
    - Submissions/SIC: `https://data.sec.gov/submissions/CIK{cik:010d}.json`
    - XBRL Facts: `https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json`
    - Clickable Filing Archive URL: `https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession_no_nodashes}/`
  - **FRED (Macroeconomic series):**
    - `DGS10` (10-Year Treasury Yield — Risk-Free Rate)
    - `FEDFUNDS` (Federal Funds Effective Rate)
    - `CPIAUCSL` (CPI All Urban Consumers — used to compute YoY Inflation)
    - Primary: FRED JSON API via `FRED_API_KEY` in `.env`. Fallback: public CSV `https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}`.
  - **`yfinance` (STRICTLY RESTRICTED):** Current share price, 5Y monthly Beta, and basic market snapshot ONLY. Never pull historical financial statements from `yfinance`.

### Monorepo Directory Layout
```text
glassbox-equity/
├── PROJECT_SPEC.md
├── PROGRESS.md                     # Updated after each completed phase
├── README.md                       # Architecture, live demo, screenshots
├── METHODOLOGY.md                  # Accounting & valuation design decisions
├── case_studies/                   # 2 written forensic comparisons using this tool
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db/
│   │   │   ├── database.py         # SQLite schema & connection manager
│   │   │   └── repository.py       # Queries & upserts
│   │   ├── ingestion/
│   │   │   ├── sec_client.py       # Rate-limited (<=8 req/s) SEC client + User-Agent
│   │   │   ├── fred_client.py      # FRED JSON + CSV fallback
│   │   │   └── market_client.py    # Minimal yfinance wrapper (Price + Beta + 15m cache)
│   │   ├── normalization/
│   │   │   ├── taxonomy_map.py     # Prioritized US-GAAP XBRL tag waterfall
│   │   │   ├── xbrl_parser.py      # Period/YTD/Q4/TTM & restatement resolver
│   │   │   └── sector_guardrails.py# SIC classifier & model eligibility rules
│   │   ├── analytics/              # PHASE 2
│   │   │   ├── forensics.py        # Cash Bridge, SBC toggle, Sloan, Beneish, Piotroski, Altman, 5-Step DuPont
│   │   │   ├── capital_alloc.py    # 5Y Capital Allocation, ROIC, WACC (Damodaran), Economic Profit, CCC
│   │   │   ├── reverse_dcf.py      # PVGO split, Implied Growth solver, 2D Sensitivity Heatmap
│   │   │   ├── macro_stress.py     # Company resilience vs. FRED rates & inflation
│   │   │   └── peers.py            # Multi-company benchmarking aggregator
│   │   ├── schemas/
│   │   │   ├── financials.py       # AuditedValue, Provenance, Statements
│   │   │   └── analytics.py        # AuditedMetric, Pillar payloads, TearSheet schema
│   │   └── api/
│   │       └── routes.py
│   ├── scripts/
│   │   ├── verify_pipeline.py      # Phase 1 audit verifier (AAPL, MSFT, WMT, TSLA, JPM)
│   │   └── seed_flagship_db.py     # Phase 4 pre-cache generator (15 tickers)
│   ├── tests/
│   │   ├── test_xbrl_parser.py
│   │   ├── test_sector_guardrails.py
│   │   ├── test_forensics.py
│   │   ├── test_capital_alloc.py
│   │   └── test_reverse_dcf.py
│   ├── requirements.txt
│   └── .env.example
└── frontend/                       # PHASE 3 & 4 (Next.js App Router + Tailwind + ECharts)
    ├── src/
    │   ├── app/
    │   ├── components/
    │   │   ├── layout/             # Top ticker bar, SBC toggle, theme switch
    │   │   ├── audit/              # Clickable AuditedNumber & Slide-over Audit Drawer
    │   │   ├── charts/             # Apache ECharts components (Waterfall, Heatmap, etc.)
    │   │   ├── pillars/            # Forensics, Capital Allocation, Reverse DCF, Peers
    │   │   └── tearsheet/          # Printable 1-page Executive Tear Sheet
    │   └── lib/                    # Typed API client & formatters
    └── package.json
```

---

## 3. PHASE 1 — DATA ENGINE, XBRL NORMALIZATION & PROVENANCE STORE

**Goal:** Build a rock-solid SEC EDGAR + FRED ingestion and normalization backend where every normalized figure matches official 10-K/10-Q filings and carries full XBRL audit provenance.

### 3.1 SQLite Schema (`database.py`)
1. `companies`: `cik (PK)`, `ticker (UNIQUE)`, `name`, `sic`, `sic_description`, `sector_category`, `fiscal_year_end_mmdd`, `last_synced_at`.
2. `financial_facts`: `id (PK)`, `cik`, `canonical_metric`, `fiscal_year`, `fiscal_period` (`FY`, `Q1`, `Q2`, `Q3`, `Q4`, `TTM`), `period_start`, `period_end`, `value (REAL)`, `unit` (`USD`, `shares`), `raw_xbrl_tag`, `accession_number`, `filing_date`, `form_type`, `derivation_method`, `formula_note`. Unique index on `(cik, canonical_metric, fiscal_year, fiscal_period)`.
3. `macro_series`: `series_id`, `observation_date`, `value`, `fetched_at`. Primary key `(series_id, observation_date)`.
4. `market_snapshots`: `ticker (PK)`, `price`, `beta`, `market_cap`, `fetched_at`.

### 3.2 Mandatory XBRL Engineering Rules
1. **SEC Compliance:** Require `SEC_USER_AGENT` in `.env` (format: `GlassBoxEquity email@domain.com`). Fail loudly if missing. Enforce strict rate limiting (max 8 req/sec) with exponential backoff on HTTP 429/5xx.
2. **Restatement Resolution:** When the same fiscal period appears across multiple filings, group by exact `(period_end, duration_bucket)` and ALWAYS keep the fact with the latest `filed` date (tie-break by highest `accession_number`).
3. **Duration & 52/53-Week Calendar Handling:**
   - Instantaneous (Balance Sheet): `end` only.
   - Flow (Income Statement & Cash Flow):
     - Annual (`FY`): duration 340–385 days (from `10-K` / `10-K/A`).
     - Standalone Quarter: duration 70–110 days.
     - 6M YTD: duration 160–205 days.
     - 9M YTD: duration 250–295 days.
4. **Deriving Standalone Quarters & Q4:**
   - If standalone Q2 missing: `Q2 = 6M_YTD - Q1` (`derivation_method = "derived_q_from_ytd"`).
   - If standalone Q3 missing: `Q3 = 9M_YTD - 6M_YTD` (`derivation_method = "derived_q_from_ytd"`).
   - Q4 derivation: `Q4 = FY - 9M_YTD` (`derivation_method = "derived_q4_fy_minus_9m"`).
5. **TTM Computation:**
   - Flow items: If latest filing is `10-K`, `TTM = Latest_FY`. If latest filing is `10-Q` (Q1/Q2/Q3), `TTM = Latest_FY + Latest_YTD - Prior_Year_Same_YTD` (`derivation_method = "derived_ttm_fy_plus_ytd_diff"`).
   - Balance Sheet items: Use latest available period snapshot.
6. **Sign Convention:** Store cash outflows (`capex`, `acquisitions`, `share_repurchases`, `dividends_paid`) and expenses (`cost_of_revenue`, `rd_expense`, `sga_expense`, `interest_expense`) as positive magnitudes consistently, explicitly handling sign flips in SEC tags.
7. **Stock Split Anomaly Flag (`diluted_shares`):** Because a 10-K typically restates only the most recent 3 fiscal years for stock splits, years 4–5 may reflect unadjusted pre-split share counts. Detect abrupt YoY jumps (`> 1.9x` or `< 0.55x`) in `diluted_shares` and annotate `formula_note` with a `split_adjustment_warning` so downstream dilution checks (Piotroski F-Score) do not trigger false negatives.

### 3.3 Canonical Financial Line Items (33 Required Items)
Build prioritized fallback tag waterfalls in `taxonomy_map.py` (with computed fallbacks documented in `derivation_method`) for:
- **Income Statement (11):** `revenue`, `cost_of_revenue`, `gross_profit`, `rd_expense`, `sga_expense`, `operating_income`, `interest_expense`, `pretax_income`, `income_tax_expense`, `net_income`, `diluted_shares`.
- **Balance Sheet (15):** `cash_and_equivalents`, `short_term_investments`, `accounts_receivable`, `inventory`, `current_assets`, `ppe_net`, `total_assets`, `accounts_payable`, `short_term_debt`, `current_liabilities`, `long_term_debt`, `operating_lease_liability`, `total_liabilities`, `retained_earnings`, `stockholders_equity`.
- **Cash Flow Statement (7):** `operating_cash_flow`, `depreciation_and_amortization`, `stock_based_compensation`, `capex`, `acquisitions`, `share_repurchases`, `dividends_paid`.

### 3.4 SIC Sector Guardrails (`sector_guardrails.py`)
Classify `sic` code into:
- `BANK_FINANCIAL`: 6000–6299, 6700–6797
- `INSURANCE`: 6300–6499
- `REIT`: 6798, 6500–6553
- `UTILITY`: 4900–4999
- `GENERAL_CORPORATE`: All others

Return `model_eligibility` flags (`enabled: bool`, `reason: str | None`) for:
- `altman_z_score`: Disabled for `BANK_FINANCIAL`, `INSURANCE`, `REIT`, `UTILITY`.
- `beneish_m_score`: Disabled for `BANK_FINANCIAL`, `INSURANCE`.
- `standard_roic_wacc`: Disabled for `BANK_FINANCIAL`, `INSURANCE` (debt is raw material, not just financing).
- `reverse_dcf_fcff`: Disabled for `BANK_FINANCIAL`, `INSURANCE` (FCFF/Working Capital undefined; requires DDM/Residual Income).
- `cash_conversion_bridge`: Enabled with contextual note for financials.

### 3.5 Phase 1 Definition of Done
Run `backend/scripts/verify_pipeline.py` against `AAPL`, `MSFT`, `WMT`, `TSLA`, and `JPM`. Print 5-year FY + TTM verification tables + exact XBRL tags resolved + guardrail classification for `JPM`. All `pytest` tests pass.

---

## 4. PHASE 2 — DETERMINISTIC ANALYTICAL ENGINES (THE CFA/MBA BRAIN)

**Goal:** Build pure, unit-tested Python modules consuming Phase 1 normalized facts and returning `AuditedMetric` objects (value, formula string, linked input provenances, interpretation flag, and accounting rationale).

### Critical Accounting Guardrails Across All Pillar Calculations
- **Zero Double-Counting of SBC:** Under US-GAAP, `Operating Income` (EBIT) and `NOPAT` **already deduct** Stock-Based Compensation (SBC), whereas `Operating Cash Flow` (OCF) adds SBC back as a non-cash item.
  - Therefore, in **Pillar 1 (Cash Flow)**, enabling `deduct_sbc=true` adjusts `FCF` (`FCF_ex_SBC = FCF - SBC`).
  - In **Pillar 2 (ROIC)** and **Pillar 3 (Reverse DCF)**, GAAP `NOPAT` is already the true economic (SBC-deducted) baseline. Never subtract SBC a second time from `NOPAT` or `NOPAT`-based `FCFF`. Instead, when comparing views in Reverse DCF, `deduct_sbc=true` (default economic view) uses GAAP `NOPAT`, while `deduct_sbc=false` (Non-GAAP optimistic view) adds SBC back to FCFF to illustrate how ignoring dilution lowers the implied growth hurdle.
- **Negative Equity / Invested Capital Handling (e.g., `BA`, `SBUX`):**
  - If `Average Stockholders' Equity <= 0`, set DuPont `ROE` and `Financial Leverage` to `null` with `not_meaningful_reason = "Negative or zero average stockholders' equity; ROE and leverage multiplier are not economically meaningful."`
  - If `Average Invested Capital <= 0`, set `ROIC` to `null` with `not_meaningful_reason = "Negative or zero invested capital (e.g., extreme negative working capital or accumulated deficit); standard ROIC is undefined."`

### 4.1 Pillar 1: Earnings Quality & Forensic Accounting (`forensics.py`)
1. **Cash Conversion Bridge (Waterfall Data):**
   - `Net Income` -> `+ D&A` -> `+ Stock-Based Compensation` -> `+/- Other Non-Cash & Working Capital Delta` -> `= Operating Cash Flow` -> `- CapEx` -> `= Standard Free Cash Flow (FCF)`.
   - **Interactive SBC Toggle (`deduct_sbc: bool`):** When enabled, append `- Stock-Based Compensation` -> `= FCF ex-SBC` and compute `FCF_Margin_ex_SBC = FCF_ex_SBC / Revenue`, exposing true economic cash generation after shareholder dilution.
2. **Sloan Accruals Ratio:**
   - `Accruals Ratio = (Net Income - Operating Cash Flow) / Average Total Assets`.
   - Flag caution if greater than `0.10` (earnings heavily driven by non-cash accruals).
3. **Beneish M-Score (8-Variable Earnings Manipulation Model):**
   - Computed for every year with `t` and `t-1` data:
     - `DSRI` (Days Sales in Receivables Index) = `(AR_t / Rev_t) / (AR_{t-1} / Rev_{t-1})`
     - `GMI` (Gross Margin Index) = `(GP_{t-1} / Rev_{t-1}) / (GP_t / Rev_t)`
     - `AQI` (Asset Quality Index) = `[1 - (CA_t + PPE_t) / TA_t] / [1 - (CA_{t-1} + PPE_{t-1}) / TA_{t-1}]`
     - `SGI` (Sales Growth Index) = `Rev_t / Rev_{t-1}`
     - `DEPI` (Depreciation Index) = `[Dep_{t-1} / (Dep_{t-1} + PPE_{t-1})] / [Dep_t / (Dep_t + PPE_t)]`
     - `SGAI` (SG&A Index) = `(SGA_t / Rev_t) / (SGA_{t-1} / Rev_{t-1})`
     - `LVGI` (Leverage Index) = `[(LTD_t + CL_t) / TA_t] / [(LTD_{t-1} + CL_{t-1}) / TA_{t-1}]`
     - `TATA` (Total Accruals to Total Assets) = `(Operating_Income_t - OCF_t) / TA_t`
   - Formula: `M = -4.84 + 0.92*DSRI + 0.528*GMI + 0.404*AQI + 0.892*SGI + 0.115*DEPI - 0.172*SGAI + 4.679*TATA - 0.327*LVGI`.
   - Threshold: Greater than `-1.78` = Elevated manipulation risk flag. Gracefully handle missing optional components (like `SGA`) by documenting fallback or returning incomplete status—never silently default to 0 without flagging.
4. **Piotroski F-Score (0 to 9 Fundamental Strength):**
   - Profitability (4): `NI > 0`, `OCF > 0`, `Delta ROA > 0`, `OCF > NI`.
   - Leverage/Liquidity (3): `Delta (LTD/TA) < 0`, `Delta Current Ratio > 0`, `Diluted Shares_t <= Diluted Shares_{t-1}` (attach warning if `split_adjustment_warning` is present).
   - Efficiency (2): `Delta Gross Margin > 0`, `Delta Asset Turnover > 0`.
   - Return individual pass/fail breakdown for all 9 signals.
5. **Altman Z-Score (Bankruptcy Distress — Guardrail Protected):**
   - `Z = 1.2*(WC/TA) + 1.4*(RE/TA) + 3.3*(EBIT/TA) + 0.6*(MarketCap/TotalLiab) + 1.0*(Rev/TA)` where `WC = Current Assets - Current Liabilities`.
   - Zones: `> 2.99` Safe, `1.81–2.99` Grey, `< 1.81` Distress.
6. **5-Step DuPont ROE Decomposition (5-Year Trend):**
   - `ROE = Tax Burden (NI/EBT) * Interest Burden (EBT/EBIT) * Operating Margin (EBIT/Rev) * Asset Turnover (Rev/Avg Assets) * Financial Leverage (Avg Assets/Avg Equity)` (guarded against negative equity).

### 4.2 Pillar 2: Capital Allocation & Value Creation (`capital_alloc.py`)
1. **5-Year Capital Allocation Scorecard:**
   - Track annual and cumulative 5-year dollars and percentage shares deployed across: `CapEx`, `R&D`, `Acquisitions`, `Share Repurchases`, `Dividends Paid`, compared against cumulative `Operating Cash Flow` (+ `R&D` for total pre-R&D capital pool).
2. **ROIC vs. WACC & Economic Profit:**
   - `Effective Tax Rate` = `clamp(Income Tax / Pretax Income, 0.0, 0.35)` (fallback to 21% US statutory rate if Pretax Income <= 0).
   - `NOPAT = Operating Income * (1 - Effective Tax Rate)` (already reflects GAAP SBC expense—do not double-deduct).
   - `Total Debt = Short-Term Debt + Long-Term Debt + Operating Lease Liability`.
   - `Excess Cash = max(0, Cash + Short-Term Investments - 0.02 * Revenue)` (2% operating cash buffer).
   - `Invested Capital = Total Debt + Stockholders' Equity - Excess Cash`.
   - `ROIC = NOPAT / Average Invested Capital` (guarded against `<= 0` denominator).
   - **Damodaran-Style WACC:**
     - `Risk-Free Rate (Rf)`: Live FRED `DGS10`.
     - `Equity Risk Premium (ERP)`: Default `4.6%` (user-configurable slider).
     - `Cost of Equity (Ke) = Rf + Beta * ERP` (Beta from `yfinance`, clamped sensibly with raw value shown).
     - `Cost of Debt (Kd)`: Computed via **Damodaran Synthetic Credit Rating Table** mapped from `Interest Coverage Ratio = EBIT / Interest Expense` (separate lookup brackets for Large Cap > $5B vs. Small Cap <= $5B), yielding `Kd_pretax = Rf + Default_Spread`. Net-cash / zero-interest companies map to AAA spread.
     - `WACC = (E / (E + D)) * Ke + (D / (E + D)) * Kd_pretax * (1 - Statutory_Tax_Rate)`.
   - `ROIC-WACC Spread = ROIC - WACC` and `Economic Profit (EVA) = Spread * Average Invested Capital`.
3. **Working Capital Efficiency (Cash Conversion Cycle):**
   - `DSO = (Avg AR / Rev) * 365`, `DIO = (Avg Inv / COGS) * 365`, `DPO = (Avg AP / COGS) * 365`, `CCC = DIO + DSO - DPO`.

### 4.3 Pillar 3: Reverse DCF & Market Expectations (`reverse_dcf.py`)
1. **Value Decomposition (Steady-State vs. PVGO):**
   - `Enterprise Value (EV) = Market Cap + Total Debt - (Cash + Short-Term Investments)`.
   - `Steady-State Enterprise Value (Zero-Growth) = NOPAT_TTM / WACC`.
   - `PVGO (Implied Value of Future Growth) = EV - Steady-State EV`, expressed as `% of Enterprise Value`.
2. **Implied 5-Year Revenue CAGR Solver:**
   - Explicit 5-year FCFF model driven by 4 clean economic levers:
     1. `Revenue CAGR (g)` — **SOLVED FOR** via `scipy.optimize.brentq` so `PV(5Y FCFF) + PV(Terminal Value) == Current EV`.
     2. `Target Operating Margin` (default: 3-year average or TTM GAAP operating margin; adjustable).
     3. `Sales-to-Capital Ratio` (reinvestment efficiency: `Reinvestment = Delta Revenue / Sales_to_Capital`; default derived from historical `Revenue / Invested Capital` or sector median).
     4. `WACC` & `Terminal Growth Rate` (capped at `min(DGS10, 3.5%)`).
   - **SBC View Toggle:** Default (`deduct_sbc=true`) uses GAAP Operating Margin (SBC already deducted as a real expense). Setting `deduct_sbc=false` adds SBC % of revenue back to Operating Margin/FCFF to demonstrate how treating SBC as "free" artificially lowers the implied growth hurdle.
   - Output compares **Market-Implied 5Y Revenue CAGR** directly against **Actual Historical 5Y Revenue CAGR**.
3. **2D Sensitivity Heatmap:**
   - Generate a 5x5 matrix showing Implied Equity Value vs. Current Market Cap (or Implied Growth vs. Margin) across varying `Target Operating Margin` (+/- 400 bps) and `WACC` (+/- 150 bps).

### 4.4 Macro Stress Overlay (`macro_stress.py`)
- Align company's 5-year historical `Operating Margin` and `Interest Coverage Ratio` with FRED quarterly/annual `FEDFUNDS` and YoY `CPI` inflation series to visualize rate and inflation resilience.

---

## 5. PHASE 3 — INSTITUTIONAL TERMINAL UI & VISUALIZATION (NEXT.JS + ECHARTS)

**Goal:** Build a crisp, ultra-clean financial research interface (inspired by modern institutional tools like Koyfin, Linear, and Stripe—NOT cluttered retail stock apps).

### 5.1 Visual Design Language
- **Theme:** Dark mode default (deep slate/charcoal `#0B0F17`, subtle borders `#1E293B`, muted emerald/amber/crimson semantic indicators), with full Light Mode toggle (also used for PDF printing).
- **Typography:** Crisp sans-serif for labels + strict `font-variant-numeric: tabular-nums` monospace/numeric styling for all financial figures so columns align cleanly.
- **No Unnecessary Flash:** Zero blinking tickers, zero fake "Buy/Sell" gauges, zero cartoon illustrations.

### 5.2 Core Layout & Interactive Flows
1. **Top Command Bar:**
   - Fast ticker search input + one-click pill switcher for pre-cached flagship companies (`AAPL`, `MSFT`, `NVDA`, `WMT`, `TSLA`, `JPM`, `INTC`, `BA`, etc.).
   - **Global Controls:** `Period: FY / TTM` switch, **`Deduct SBC` toggle** (visually highlights affected numbers when toggled), `Export Tear Sheet` button, Theme toggle.
2. **Company Header & Sector Guardrail Banner:**
   - Displays Company Name, Ticker, CIK, SIC Code & Sector Badge, Live Price/Market Cap/EV, and Last SEC Sync Date.
   - If `BANK_FINANCIAL` / `INSURANCE` / `REIT`, displays an authoritative amber informational banner explaining which industrial models are locked and why.
3. **Four Primary Workspace Tabs:**
   - **Tab 1 — Earnings Quality & Forensics:**
     - KPI Ribbon (Beneish M-Score, Piotroski F-Score, Altman Z-Score, Sloan Accruals, FCF Conversion %).
     - **Apache ECharts Waterfall Chart:** Cash Conversion Bridge (`Net Income` -> `OCF` -> `FCF` -> `FCF ex-SBC`).
     - **Apache ECharts Multi-Line / Stacked Trend:** 5-Step DuPont ROE driver breakdown across 5 years.
     - Interactive expandable scorecards for Beneish (all 8 indices) and Piotroski (all 9 pass/fail checks).
   - **Tab 2 — Capital Allocation & Value Creation:**
     - **Apache ECharts Stacked Bar Chart:** 5-Year Capital Allocation (`CapEx`, `R&D`, `Acquisitions`, `Buybacks`, `Dividends`).
     - **Apache ECharts Spread Chart:** `ROIC` vs. `WACC` over 5 years with shaded Economic Profit spread + WACC build-up breakdown table (showing live FRED `DGS10` & Synthetic Credit Rating).
     - Cash Conversion Cycle (`DIO`, `DSO`, `DPO`) trend + **Macro Stress Dual-Axis Chart** (Interest Coverage & Margin vs. FRED `FEDFUNDS` & `CPI`).
   - **Tab 3 — Reverse DCF Expectations Lab:**
     - **Value Split Visual Bar:** Steady-State Value vs. PVGO (% of EV).
     - **Implied vs. Historical Growth Callout:** Side-by-side comparison of Market-Implied 5Y CAGR vs. Actual Historical 5Y CAGR.
     - **Live Interactive Controls:** Sliders for Target Operating Margin, Sales-to-Capital Ratio, ERP, and Terminal Growth (debounced API calls or synced recalculation).
     - **Apache ECharts 2D Sensitivity Heatmap:** Implied Valuation / Growth matrix across Margin vs. WACC.
   - **Tab 4 — Peer Benchmarking (Phase 4):**
     - Compare selected company against 3–4 peers across `ROIC-WACC Spread`, `FCF Margin (SBC-adjusted)`, `CCC`, `Beneish M-Score`, `Piotroski F-Score`, and `Implied Growth`.
     - **Apache ECharts Scatter / Quadrant Chart:** `ROIC - WACC Spread` (Y-axis) vs. `Implied Growth / PVGO %` (X-axis) showing who creates real value vs. who is priced for perfection.
4. **Click-to-Audit Slide-Over Drawer (Signature Feature):**
   - Every `<AuditedNumber>` component has a subtle dotted underline on hover.
   - Clicking opens a sleek right-hand slide-over drawer displaying:
     - Metric name, final value, and exact mathematical formula.
     - Breakdown of every input variable with its exact raw US-GAAP XBRL tag (e.g., `us-gaap:NetCashProvidedByUsedInOperatingActivities`), filing form (`10-K`), filing date, accession number, derivation method, and a clickable link to `https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession_no_nodashes}/`.

---

## 6. PHASE 4 — PEER BENCHMARKING, TEAR SHEET, DEPLOYMENT & PORTFOLIO PACKAGING

**Goal:** Turn the working engineering project into an unmistakable, 60-second-reviewable portfolio centerpiece.

### 6.1 Peer Benchmarking (`peers.py` + Tab 4)
- Curated default peer groups (e.g., Big Tech: `AAPL, MSFT, GOOGL, META`; Retail: `WMT, COST, TGT, AMZN`; Semis: `NVDA, AMD, INTC, AVGO`; Auto/Mobility: `TSLA, F, GM`; Banks: `JPM, BAC, WFC`) plus custom ticker comparison input.

### 6.2 Printable 1-Page Executive Tear Sheet
- Dedicated `/company/[ticker]/tearsheet` route styled with crisp `@media print` CSS (A4/Letter single-page institutional layout) so `window.print()` / Save as PDF produces an Equity Research-grade 1-page summary covering: Company Snapshot, Guardrails, Earnings Quality Scores, SBC-Adjusted Cash Conversion, ROIC vs. WACC, 5Y Capital Allocation, and Reverse DCF Implied Growth.

### 6.3 Pre-Seeded Flagship Demo Database (`seed_flagship_db.py`)
- Pre-sync and commit a clean SQLite database (~5–15 MB) containing 15 diverse companies across sectors:
  `AAPL`, `MSFT`, `NVDA`, `GOOGL`, `META`, `AMZN`, `WMT`, `COST`, `TSLA`, `INTC`, `JPM`, `BAC`, `XOM`, `UNH`, `BA` (Boeing — distressed/negative equity edge case test).
- Deployment targets: Frontend on Vercel (free tier), Backend + pre-seeded SQLite on Render / Fly.io / Railway (free/hobby tier).

### 6.4 Portfolio Documentation Deliverables
1. **`README.md`:** Executive pitch, architecture diagram, live demo link, screenshots/GIF of Click-to-Audit drawer and Reverse DCF lab, and local quickstart.
2. **`METHODOLOGY.md`:** Rigorous accounting & corporate finance documentation explaining:
   - Why XBRL normalization is hard (52/53-week calendars, YTD cash flow disambiguation, restatements, stock-split edge cases).
   - Why SBC is treated as a real economic expense without double-counting against GAAP EBIT.
   - How Invested Capital handles excess cash (2% rule), operating leases (ASC 842), and negative equity guardrails.
   - Why Damodaran Synthetic Credit Ratings beat raw `Interest / Debt` ratios.
   - Why Reverse DCF is superior to ML stock price forecasting.
3. **`case_studies/` (2 Short Forensic Reports):**
   - Case Study 1: *Quality of Earnings & SBC Illusion* (e.g., comparing two tech companies' GAAP FCF vs. SBC-adjusted FCF).
   - Case Study 2: *Capital Allocation & Expectations Reality Check* (e.g., `WMT` vs. `COST` or `MSFT` vs. `INTC` using ROIC-WACC spread and Reverse DCF).

---

## 7. COMPLETE REST API CONTRACT (ALL PHASES)

- **Phase 1 (Data & Ingestion):**
  - `POST /api/v1/companies/{ticker}/sync`
  - `GET /api/v1/companies/{ticker}/profile`
  - `GET /api/v1/companies/{ticker}/financials?period=annual|quarterly|ttm&years=5`
  - `GET /api/v1/macro/snapshot`
  - `GET /api/v1/companies/cached` (list pre-cached tickers for instant UI switcher)
- **Phase 2 (Analytics Engines):**
  - `GET /api/v1/companies/{ticker}/forensics?deduct_sbc=false`
  - `GET /api/v1/companies/{ticker}/capital-allocation?deduct_sbc=true`
  - `POST /api/v1/companies/{ticker}/reverse-dcf` (accepts optional overrides: `target_margin`, `sales_to_capital`, `erp`, `terminal_growth`, `deduct_sbc`)
  - `GET /api/v1/companies/{ticker}/macro-stress`
- **Phase 4 (Peers & Tear Sheet):**
  - `GET /api/v1/peers/compare?tickers=AAPL,MSFT,GOOGL,META&deduct_sbc=true`
  - `GET /api/v1/companies/{ticker}/tearsheet?deduct_sbc=true`

---

## 8. OPERATING RULES FOR AI CODING AGENTS (ANTIGRAVITY)

1. **Strict Phase Isolation:** Never jump ahead to later phases unless explicitly instructed by the user. Execute one phase at a time, verify thoroughly, and update `PROGRESS.md`.
2. **Audit Integrity First:** Every financial calculation must be unit-tested (`pytest`) against manually verified fixtures. Never silence exceptions by returning `0` for missing financial data.
3. **No Bloat:** Keep dependencies minimal, code modular, and Pydantic schemas strictly typed so frontend TypeScript interfaces stay cleanly aligned with backend responses.
4. **Verification Before Sign-off:** A phase is NOT done until automated tests pass and real SEC EDGAR data verification confirms numerical accuracy against official filings.