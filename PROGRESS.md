# PROGRESS.md — GlassBox Equity

## Phase 1 — Data Engine, XBRL Normalization & Provenance Store

**Status:** COMPLETE & VERIFIED  
**Date:** 2027-01-01  
**Scope Boundary:** Phase 1 only (`backend/app/db/`, `backend/app/ingestion/`, `backend/app/normalization/`, `backend/app/schemas/financials.py`, `backend/app/api/routes.py`, `backend/app/main.py`, `backend/tests/`, `backend/scripts/verify_pipeline.py`). No Phase 2 analytics engines, Phase 3 Next.js frontend, or Phase 4 peer benchmarking code was created.

---

## Completed Deliverables

1. **Scaffold & Environment**
   - Exact `backend/` layout matching `PROJECT_SPEC.md`
   - `backend/requirements.txt`, `backend/.env.example`, `.gitignore`
   - Virtual environment `backend/.venv` (Python 3.14.7) with FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, `httpx`, `python-dotenv`, `pytest`
   - `backend/.env` configured with valid `SEC_USER_AGENT` (gitignored)

2. **Database Layer (`backend/app/db/`)**
   - `database.py`: SQLite WAL-mode schema with `companies`, `financial_facts` (unique index on `(cik, canonical_metric, fiscal_year, fiscal_period)`), `macro_series`, and `market_snapshots`
   - `repository.py`: Clean upsert/query methods with atomic per-company fact replacement on full resync

3. **Ingestion Clients (`backend/app/ingestion/`)**
   - `sec_client.py`: Mandatory `SEC_USER_AGENT` validation, thread-safe rate limiting (`<= 8 req/sec`), exponential backoff on HTTP 429/5xx, 24h local cache for `company_tickers.json`, and `build_archive_url()` helper
   - `fred_client.py`: Fetches `DGS10`, `FEDFUNDS`, and `CPIAUCSL` (JSON API when `FRED_API_KEY` is set, automatic fallback to public CSV `fredgraph.csv`), plus derived YoY CPI inflation (`CPI_YOY`)

4. **XBRL Normalization Engine (`backend/app/normalization/`)**
   - `taxonomy_map.py`: Prioritized US-GAAP tag waterfalls for all **33 canonical metrics** (11 Income Statement, 15 Balance Sheet, 7 Cash Flow) with explicit sign conventions
   - `xbrl_parser.py`: Restatement resolution (latest `filed` date, accession number tie-break), 52/53-week fiscal calendar duration bucketing and period-end alignment, Q2/Q3/Q4 YTD derivations, TTM computation (flow YTD diff, instant latest snapshot, non-summed weighted-average `diluted_shares`), composite GAAP fallbacks (`gross_profit`, `cost_of_revenue`, `sga_expense`, `operating_lease_liability`, `short_term_debt`, `total_liabilities`), and `split_adjustment_warning` annotations
   - `sector_guardrails.py`: SIC classification (`BANK_FINANCIAL`, `INSURANCE`, `REIT`, `UTILITY`, `GENERAL_CORPORATE`) and `model_eligibility` rules

5. **FastAPI REST API & Pydantic v2 Schemas (`backend/app/schemas/financials.py`, `backend/app/api/routes.py`, `backend/app/main.py`)**
   - `POST /api/v1/companies/{ticker}/sync`
   - `GET /api/v1/companies/{ticker}/profile`
   - `GET /api/v1/companies/{ticker}/financials?period=annual|quarterly|ttm&years=5`
   - `GET /api/v1/macro/snapshot`
   - `GET /api/v1/companies/cached`
   - `GET /health`
   - Every line item returned as `AuditedValue` with full `Provenance` (exact XBRL tag, accession number, filing date, form type, derivation method, formula note, clickable SEC archive URL, and explicit `missing_reason` — never `0` for unavailable data)

---

## Automated Test Results (`pytest`)

- Command: `backend\.venv\Scripts\python.exe -m pytest -v`
- Result: **38/38 passed** in `0.55s`
  - `tests/test_sector_guardrails.py`: 25 tests covering all SIC boundaries and model eligibility rules
  - `tests/test_xbrl_parser.py`: 13 tests covering restatement resolution, 52/53-week bucketing & Jan spillover, YTD Q2/Q3/Q4 derivations, TTM (flow/instant/shares), sign conventions (including preserved tax benefit & net loss), stock-split anomaly warnings, composite fallbacks (`gross_profit`, `sga_expense`, `operating_lease_liability`, `short_term_debt`, `total_liabilities`), lowercase `InterestExpenseNonoperating` alias, YTD-derived TTM `gross_profit`, SEC archive URL formatting, repository upsert integrity, and CPI YoY computation

---

## Live SEC EDGAR & FRED Verification (`backend/scripts/verify_pipeline.py`)

Verified live (zero mocks) against configured `SEC_USER_AGENT` (`backend/.env`, gitignored) and FRED public CSV fallback:

| Ticker | CIK | SIC / Sector | Latest FY | Facts Stored | Latest FY Coverage | Missing (Latest FY) |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `AAPL` | `0000320193` | `3571` / `GENERAL_CORPORATE` | FY2026 (FYE 0925) | 2,822 | 31 / 33 | `interest_expense`, `acquisitions` |
| `MSFT` | `0000789019` | `7372` / `GENERAL_CORPORATE` | FY2026 (FYE 0630) | 2,881 | 32 / 33 | `acquisitions` |
| `WMT` | `0000104169` | `5331` / `GENERAL_CORPORATE` | FY2026 (FYE 0131) | 2,728 | 31 / 33 | `rd_expense`, `short_term_investments` |
| `TSLA` | `0001318605` | `3711` / `GENERAL_CORPORATE` | FY2025 (FYE 1231) | 2,368 | 31 / 33 | `share_repurchases`, `dividends_paid` |
| `JPM` | `0000019617` | `6021` / `BANK_FINANCIAL` | FY2025 (FYE 1231) | 1,784 | 20 / 33 | Industrial-only items (expected for banks) |

### Key Bugs Caught & Fixed During Live Verification
1. **Case-sensitivity mismatch (`InterestExpenseNonoperating`):** SEC US-GAAP uses lowercase `o`, not `InterestExpenseNonOperating`. Fixing this restored `interest_expense` for both `MSFT` (FY2025–2026 + TTM) and `TSLA` (FY2024–2025 + TTM). Added `InterestExpenseOperating` for bank interest expense (`JPM`: `$97.90B` FY2025).
2. **`MSFT` `sga_expense` understatement:** Microsoft reports `GeneralAndAdministrativeExpense` (`$7.96B`) and `SellingAndMarketingExpense` (`$26.71B`) separately without combined `SellingGeneralAndAdministrativeExpense`. Added composite fallback sum (`derived_sum_components`), yielding `$34.67B` FY2026 (reconciles identically with `GP $225.47B - R&D $35.56B - EBIT $155.24B = $34.67B`).
3. **`WMT` TTM `gross_profit` lag:** Because `WMT` lacks a direct `GrossProfit` tag, its derived `gross_profit` initially lacked YTD helpers and fell back to stale Q1 TTM. Added YTD derivation for `gross_profit` and `cost_of_revenue`, restoring exact Q3 TTM (`$180.97B = $737.45B - $556.48B`).
4. **`JPM` `long_term_debt`:** Added `LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities` fallback, populating all 5 FYs (`$435.21B` FY2025) + TTM (`$460.16B`).
5. **Exact tag equality check:** Tightened fallback overwrite check from `.endswith("GeneralAndAdministrativeExpense")` to exact tag equality so `SellingGeneralAndAdministrativeExpense` is never overwritten.

### `JPM` Sector Guardrail Output (`SIC 6021`, `BANK_FINANCIAL`)
- `altman_z_score`: **DISABLED**
- `beneish_m_score`: **DISABLED**
- `standard_roic_wacc`: **DISABLED**
- `reverse_dcf_fcff`: **DISABLED**
- `cash_conversion_bridge`: **ENABLED** (with contextual note for banks/financials)

### Live FRED Macro Snapshot (`fred_csv_fallback`)
- `DGS10`: `5.0600%` (as of `2026-12-30`)
- `FEDFUNDS`: `3.8800%` (as of `2026-11-01`)
- `CPIAUCSL`: `337.1960` (as of `2026-11-01`)
- `CPI_YOY`: `3.7325%` (as of `2026-11-01`, computed from `CPIAUCSL`)

### FastAPI Endpoint Smoke Check
Verified HTTP `200` and Pydantic v2 validation via `TestClient` for `/health`, `/api/v1/companies/cached`, `/api/v1/companies/AAPL/profile`, `/api/v1/companies/JPM/profile`, `/api/v1/companies/AAPL/financials?period=annual&years=5`, `/api/v1/companies/WMT/financials?period=ttm`, `/api/v1/companies/MSFT/financials?period=quarterly&years=1`, and `/api/v1/macro/snapshot`.

---

## Remaining XBRL Edge Cases (Documented, Not Fabricated)

1. **`AAPL` `interest_expense` (FY2024–FY2026) & `acquisitions` (FY2023–FY2026):** Apple ceased tagging standalone `InterestExpense` in FY2024 10-K (folded into Other income/(expense), net) and did not report a separate `PaymentsToAcquireBusinessesNetOfCashAcquired` line in FY2023–FY2026. Returned honestly as `null` with `missing_reason`. Phase 2's Damodaran synthetic credit rating logic should treat missing `interest_expense` on net-cash / AAA-like issuers gracefully.
2. **`MSFT` `acquisitions`:** Microsoft tags recent acquisitions under a company-specific `msft:` XBRL extension rather than `us-gaap:PaymentsToAcquireBusinessesNetOfCashAcquired`, which SEC's `companyfacts` API omits under `us-gaap`. Returned honestly as `null` with `missing_reason`. (Extracting custom extensions requires parsing raw inline XBRL/filing XML; out of scope for Phase 1.)
3. **`WMT` stock-split flag:** Correctly flagged `FY2022` `diluted_shares` (`2.96x` jump vs FY2021 pre-split count) with `split_adjustment_warning` in `formula_note`. Phase 2 Piotroski F-Score dilution checks must honor this flag.
4. **Bank/financial balance sheets (`JPM`):** Industrial lines (`cost_of_revenue`, `gross_profit`, `operating_income`, `inventory`, `current_assets`, `current_liabilities`, `capex`, etc.) are legitimately `null` — never substituted with `0`.
5. **Pre-Phase 2 `market_snapshots`:** Table exists in SQLite (`database.py` + `repository.py`), ready for `market_client.py` (`yfinance` price/beta wrapper) in Phase 2.
6. **Non-`us-gaap` filers / 20-F:** Phase 1 targets US domestic `10-K`/`10-Q` `us-gaap` filers; IFRS `20-F` ADRs are out of scope.


---

## Phase 2 — Deterministic Analytical Engines & Market Snapshot Client

**Status:** COMPLETE & VERIFIED  
**Date:** 2027-01-01  
**Scope Boundary:** Phase 2 only (`backend/app/ingestion/market_client.py`, `backend/app/schemas/analytics.py`, `backend/app/analytics/`, Phase 2 routes in `backend/app/api/routes.py`, `backend/tests/test_forensics.py`, `test_capital_alloc.py`, `test_reverse_dcf.py`, `backend/scripts/verify_analytics.py`). No Phase 3 Next.js frontend or Phase 4 peer benchmarking / tear sheet code was created.

### Completed Deliverables

1. **Market Data Client (`backend/app/ingestion/market_client.py`)**
   - Strictly limited to `price`, 5Y monthly `beta`, and `market_cap` (15-min SQLite cache in `market_snapshots`). Never pulls historical financial statements.
   - **Environment resilience fix:** `yfinance`'s `curl_cffi` cookie/crumb call (`Ticker.info`) timed out in this network environment (`curl 28`/`56`), while Yahoo's direct `v8/finance/chart` endpoint responded in `<0.5s` (HTTP 200). Implemented `v8/finance/chart` as primary fast path, computing textbook **5Y monthly OLS Beta vs. `^GSPC`** ($\text{Cov}(r_i, r_m) / \text{Var}(r_m)$) and `market_cap = live_price * SEC EDGAR diluted_shares`, with `yfinance.Ticker.info` retained only as a fallback.

2. **Pydantic v2 Analytics Schemas (`backend/app/schemas/analytics.py`)**
   - Typed `AuditedMetric`, `InputProvenance` (linked Phase 1 XBRL tag, filing date, form type, accession number, SEC archive URL), `ModelGuardrailStatus`, `ForensicsResponse`, `CapitalAllocationResponse`, `ReverseDCFRequest`/`ReverseDCFResponse`, and `MacroStressResponse`.

3. **Deterministic Analytical Engines (`backend/app/analytics/`)**
   - `_helpers.py`: Shared provenance linker, safe math, Damodaran Large-Cap (`>$5B`) & Small/Mid-Cap (`<=$5B`) Synthetic Credit Rating tables, tax rate clamp (`[0%, 35%]`, 21% fallback), total debt (incl. operating leases), excess cash (2% operating buffer).
   - `forensics.py` (Pillar 1): Cash Conversion Bridge waterfall (`deduct_sbc` toggle), Sloan Accruals Ratio, Beneish 8-variable M-Score (explicit `INCOMPLETE` when any component missing), Piotroski 9-signal F-Score (honors `split_adjustment_warning` transparently), Altman Z-Score (guardrail protected), and 5-Step DuPont ROE decomposition (guarded against negative equity **and** flags thin-equity extreme leverage `>50x` as `CAUTION`).
   - `capital_alloc.py` (Pillar 2): 5-Year Capital Allocation Scorecard (`CapEx`, `R&D`, `Acquisitions`, `Buybacks`, `Dividends` vs. `OCF` & pre-R&D pool), ROIC vs. Damodaran-style WACC (live FRED `DGS10`, clamped Beta `[0.30, 2.50]`, missing `interest_expense` fallback chain handling net-cash and prior-FY coverage), EVA, negative/zero IC guardrail, and Cash Conversion Cycle (`DSO`, `DIO`, `DPO`, `CCC`). Zero SBC double-counting.
   - `reverse_dcf.py` (Pillar 3): EV decomposition (`Steady-State EV = NOPAT_TTM / WACC` vs. `PVGO`), grid-bracketed `scipy.optimize.brentq` 5Y Revenue CAGR solver vs. Historical CAGR, non-double-counted SBC view toggle (`deduct_sbc=true` GAAP vs. `deduct_sbc=false` Non-GAAP addback), non-convergent/negative-margin diagnostics, and 5×5 2D Sensitivity Heatmap (`Target Operating Margin ±400 bps` × `WACC ±150 bps`).
   - `macro_stress.py`: 5-year `Operating Margin` and `Interest Coverage` aligned with FRED `FEDFUNDS`, `CPI_YOY`, and `DGS10`.

4. **Phase 2 FastAPI Routes (`backend/app/api/routes.py`)**
   - `GET /api/v1/companies/{ticker}/forensics?deduct_sbc=false`
   - `GET /api/v1/companies/{ticker}/capital-allocation?deduct_sbc=false`
   - `POST /api/v1/companies/{ticker}/reverse-dcf`
   - `GET /api/v1/companies/{ticker}/macro-stress`
   - All 4 routes verified HTTP `200` via `TestClient` across `AAPL`, `TSLA`, `JPM`, and `BA`.

### Automated Test Results (`pytest`)

- Result: **54/54 passed** (`0.87s`, Phase 1 + Phase 2 combined)
  - `test_forensics.py`: 7 tests (waterfall + SBC toggle, Sloan, Beneish exact + missing SGA, Piotroski 9/9 + split warning guard, Altman Z exact, DuPont negative equity, bank guardrails)
  - `test_capital_alloc.py`: 5 tests (Damodaran tables, ROIC/WACC/EVA/CCC exact, negative IC guardrail, missing interest net-cash fallback, bank guardrails)
  - `test_reverse_dcf.py`: 4 tests (exact `brentq` roundtrip + 5×5 heatmap, SBC toggle lowering hurdle without double-counting, negative margin diagnostic, bank guardrail)

### Live 6-Ticker Verification (`backend/scripts/verify_analytics.py`)

| Ticker | Sector | M-Score | F-Score | Z-Score | FCF | FCF ex-SBC | ROIC | WACC | Rating | PVGO % | Implied g (GAAP / Non-GAAP) | Hist g |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `AAPL` | `GENERAL_CORPORATE` | `-2.22` | `9/9` | `12.72` | `$136.1B` | `$122.3B` | `88.5%` | `10.0%` | `AAA` | `73.7%` | `31.8%` / `29.1%` | `5.0%` |
| `MSFT` | `GENERAL_CORPORATE` | `-2.51` | `6/9` | `8.25` | `$67.0B` | `$54.6B` | `33.1%` | `9.9%` | `AAA` | `61.0%` | `25.9%` / `22.9%` | `13.7%` |
| `WMT` | `GENERAL_CORPORATE` | `-2.59` | `7/9` | `6.54` | `$14.9B` | `$11.3B` | `14.8%` | `7.2%` | `AAA` | `65.6%` | `31.4%` / `26.0%` | `5.6%` |
| `TSLA` | `GENERAL_CORPORATE` | `-2.87` | `5/9` | `16.59` | `$6.2B` | `$3.4B` | `6.0%` | `13.0%` | `AAA` | `98.5%` | `N/M` / `157.5%` | `15.2%` |
| `JPM` | `BANK_FINANCIAL` | `LOCKED` | `3/7` | `LOCKED` | `N/A` | `N/A` | `LOCKED` | `LOCKED` | `N/A` | `LOCKED` | `LOCKED` | `LOCKED` |
| `BA` | `GENERAL_CORPORATE` | `-2.91` | `6/9` | `1.37` | `-$1.9B` | `-$2.3B` | `11.9%` | `9.6%` | `A-` | `35.5%` | `N/M` (neg. margin) | `9.5%` |

*(Live market snapshots: `AAPL` `$337.33` / β `1.09`, `MSFT` `$457.31` / β `1.07`, `WMT` `$123.21` / β `0.51`, `TSLA` `$389.99` / β `1.75`, `JPM` `$305.29` / β `1.06`, `BA` `$158.98` / β `1.37`; live FRED `DGS10` = `5.06%`.)*

### Accounting Edge Cases Observed & Handled
1. **`AAPL` missing standalone `interest_expense` (FY2024–FY2026):** Cleanly fell back to FY2023 reported interest coverage (`$114.30B / $3.93B = 29.06x -> AAA`, `+0.59%`), documented in WACC provenance.
2. **`BA` negative & thin-equity turnaround:** FY2021–FY2024 DuPont properly return `NOT_MEANINGFUL` (`roe=null`, `financial_leverage=null`). In FY2025 Boeing crossed from negative to tiny positive average equity, producing `209.96x` leverage — flagged as `CAUTION` to prevent misleading ROE interpretation. `BA` Altman Z = `1.37` (`DISTRESSED`), and Reverse DCF returns `NOT_MEANINGFUL` due to `-4.10%` 3Y average operating margin.
3. **`TSLA` valuation-vs-margin gap:** At `7.0%` 3Y average GAAP margin and `13.02%` WACC, Steady-State EV is `$20.7B` (`PVGO = 98.5%`), so no growth rate in `[-45%, +175%]` reconciles to `$1.35T` EV without margin expansion (overriding `target_margin=0.20` converges cleanly at `85.7%` 5Y CAGR; Non-GAAP SBC addback converges at `157.5%`).
4. **`JPM` bank guardrails:** `beneish_m_score`, `altman_z_score`, `standard_roic_wacc`, and `reverse_dcf_fcff` all return `status: "DISABLED_BY_GUARDRAIL"` with accounting rationales.
5. **High `DGS10` (`5.06%`) environment:** Raises Ke/WACC (~`9.9%–10.0%` for mega-cap tech), mechanically increasing PVGO% and implied revenue CAGR hurdles across all equities — realistic sensitivity for Phase 3 interactive sliders.


### Phase 2 Financial Audit Addendum (Pre-Phase 3)

1. **Reverse DCF Terminal Value Reinvestment Audit (`reverse_dcf.py`):**
   - Confirmed the solver **already** uses Damodaran's Year `N+1` steady-state reinvestment formula (`Rev_{N+1} = Rev_N * (1 + g_term)`, `Terminal_Reinvestment = (Rev_{N+1} - Rev_N) / sales_to_capital`, `TV = FCFF_{N+1} / (WACC - g_term)` — NOT locking high-growth Year `N` reinvestment into perpetuity).
   - Verified terminal reinvestment rates are sane (`AAPL` `3.0%`, `MSFT` `9.1%`, `WMT` `17.6%`, `TSLA` `26.8%`). Added a `<= 90%` cap on positive `NOPAT_{N+1}` so extreme low `sales_to_capital` overrides can never yield a negative perpetuity TV, and exposed `terminal_reinvestment_rate` on `ReverseDCFResponse`.
   - High 5Y implied CAGRs for `AAPL` (`31.8%`) and `WMT` (`31.4%`) reflect real arithmetic: `~38–40x TTM NOPAT` EVs (`AAPL` `$5.00T` / `$131.2B` NOPAT; `WMT` `$1.04T` / `$25.7B` NOPAT) discounted at a `5.06%` `DGS10` risk-free rate.
   - Added `forecast_years: Literal[5, 10] = 5` to `ReverseDCFRequest`, `ReverseDCFResponse`, and the `brentq` solver. Live 5Y vs. 10Y comparison (`deduct_sbc=true`):
     - `AAPL`: `31.8%` (5Y) / `18.0%` (10Y) vs. `5.0%` historical (`TermReinv 3.0%`)
     - `MSFT`: `25.9%` (5Y) / `15.1%` (10Y) vs. `13.7%` historical (`TermReinv 9.1%`)
     - `WMT`: `31.4%` (5Y) / `17.2%` (10Y) vs. `5.6%` historical (`TermReinv 17.6%`)
     - `TSLA`: `N/M` (5Y) / `N/M` (10Y) vs. `15.2%` historical (`TermReinv 26.8%`, `PVGO 98.5%`)
     - `BA`: `N/M` (5Y) / `N/M` (10Y) vs. `9.5%` historical (`-4.10%` 3Y avg operating margin)
     - `JPM`: `LOCKED` (`DISABLED_BY_GUARDRAIL`)

2. **Boeing (`BA`) Sanity Audit — Confirmed Authentic SEC EDGAR Data (No Tag/Sign Errors):**
   - `FY2021–FY2024`: `operating_income` (`us-gaap:OperatingIncomeLoss`) = `-$2.87B`, `-$3.52B`, `-$0.77B`, `-$10.71B`; `ROIC` = `-9.0%`, `-9.8%`, `-2.5%`, `-34.1%`; `stockholders_equity` = `-$15.00B`, `-$15.88B`, `-$17.23B`, `-$3.91B` (DuPont properly `NOT_MEANINGFUL`).
   - `FY2025` (`10-K` filed `2026-01-30`): `operating_income` = `+$4.28B`, `interest_expense` (`us-gaap:InterestAndDebtExpense`) = `$2.77B`, `NOPAT` = `+$3.64B` (`ETR 15.1%`), `Total Debt` = `$56.37B`, `Excess Cash` = `$27.61B`, `stockholders_equity` = `+$5.45B`, `IC` = `$34.21B`, `Avg IC` = `$30.65B`, **`ROIC` = `11.86%`**.
   - `TTM` (ended `2026-09-30`, `10-Q` filed `2026-10-27`): `operating_income` = `+$9.73B`, `interest_expense` = `$2.45B` -> `EBIT/Interest` = **`3.98x`** -> Damodaran Large-Cap **`A-`** (`+1.21%` spread). Note: `TTM Net Income ($7.66B)` materially exceeds `TTM OCF ($4.01B)`, consistent with non-cash/divestiture gains during the FY2025–2026 turnaround; `Altman Z = 1.37` (`DISTRESSED`) appropriately continues flagging accumulated deficit & leverage, and `FY2025 DuPont` flags `CAUTION` (`210.0x` thin-equity leverage).

3. **Updated `pytest` Suite:** **55/55 passed** (`0.81s`), including new test `test_reverse_dcf_10y_horizon_and_terminal_reinvestment_cap`.


---

## Phase 3 — Institutional Terminal UI & Interactive Visualization (Next.js + ECharts)

**Status:** COMPLETE & VERIFIED  
**Date:** 2027-01-01  
**Scope Boundary:** Phase 3 only under `frontend/` (Next.js App Router, TypeScript, Tailwind CSS v4, Apache ECharts, Lucide Icons). No Phase 4 peer benchmarking engine (`peers.py`) or printable Tear Sheet route (`/tearsheet`) was built — nav bar displays clean disabled `(Ph.4)` pills for those. Minimal backend addition: optional `price`, `market_cap`, and `beta` fields added to `CompanyProfile` (`backend/app/schemas/financials.py` & `routes.py`) so `JPM`'s header displays live market data cleanly.

### Completed Deliverables

1. **Scaffold & Typed API Layer (`frontend/`)**
   - `package.json`, `next.config.ts`, `tsconfig.json`, `postcss.config.mjs`, `.env.local.example` (`NEXT_PUBLIC_API_URL=http://127.0.0.1:8000`)
   - `src/lib/types.ts`: Strict TypeScript mirror of `backend/app/schemas/financials.py` & `analytics.py`
   - `src/lib/api.ts`: Typed REST client connected directly to the live FastAPI backend (zero mock data)
   - `src/lib/formatters.ts`: Institutional formatters (`$136.1B`, `18.0%`, `3.98x`, `N/M`, `—`)

2. **Theme & ECharts Infrastructure**
   - `src/components/layout/ThemeProvider.tsx`: Dark Mode default (`#0B0F17` canvas, `#111827` surface, `#1E293B` borders) + Light Mode toggle persisted in `localStorage`, driving both CSS variables and ECharts palette
   - `src/components/charts/EChartBox.tsx`: Strict `'use client'` wrapper with `ResizeObserver`, reactive theme/data updates, and clean disposal

3. **Click-to-Audit System (`src/components/audit/`)**
   - `AuditedNumber.tsx`: Subtle dotted underline on hover, accepts either `AuditedMetric` or raw Phase 1 `AuditedValue`
   - `AuditDrawer.tsx`: Right-hand slide-over provenance panel showing formatted value, status badge, exact formula, rationale/warnings, full input lineage table (`raw_xbrl_tag`, form, period, filing date, accession number, derivation method), and clickable official SEC EDGAR archive URLs

4. **Command Bar & Company Header (`src/components/layout/`)**
   - `CommandBar.tsx`: Ticker search with live `POST /api/v1/companies/{ticker}/sync`, dynamic cached ticker pills from `/companies/cached`, global `Deduct SBC` toggle, Light/Dark theme switch, and Phase 4 disabled pills
   - `CompanyHeader.tsx`: Company identity, CIK, SIC badge, live Share Price / Market Cap / EV, SEC sync date, live FRED `DGS10` pill, and authoritative amber **Sector Guardrail Banner** for non-corporate sectors

5. **Workspace Tabs (`src/components/pillars/`)**
   - `ForensicsTab.tsx`: 5-card KPI ribbon, ECharts Cash Conversion Bridge Waterfall (`FCF ex-SBC` step when toggled), ECharts 5-Step DuPont trend + table (handling `NEG EQ` and `THIN EQ` cleanly), and expandable Beneish 8-variable & Piotroski 9-signal scorecards
   - `CapitalAllocationTab.tsx`: 5Y Capital Allocation stacked bar + OCF line + cumulative % summary, ROIC vs. WACC spread chart, Damodaran WACC build-up card (with synthetic credit rating), CCC trend chart, and FRED Macro Stress dual-axis chart
   - `ReverseDCFTab.tsx`: Steady-State vs. PVGO split bar, Implied vs. Historical CAGR cards, `5Y / 10Y` horizon toggle, 4 debounced interactive sliders (`Target Margin`, `Sales-to-Capital`, `ERP`, `Terminal Growth`) + Reset Defaults, 5×5 ECharts Sensitivity Heatmap (`Implied g` / `vs Mkt Cap` toggle), and actionable non-convergent diagnostic CTA
   - `StatementsTab.tsx`: 5Y FY + TTM canonical Income Statement (11), Balance Sheet (15), and Cash Flow (7) table with every cell clickable for XBRL provenance

### Build & Live End-to-End Verification

- **Backend `pytest`:** **55/55 passed** (`0.80s`) after adding optional `price`/`market_cap`/`beta` fields to `CompanyProfile`
- **Frontend TypeScript:** `npx tsc --noEmit` — **0 errors**
- **Frontend Production Build:** `npm run build` — **compiled cleanly** (First Load JS `461 kB`)
- **Live Browser QA (`http://127.0.0.1:3000`):**
  - Zero console errors, zero React hydration warnings; 49/50 captured network requests returned `200 OK` (one benign aborted in-flight fetch during rapid slider/button click on `TSLA`)
  - **`AAPL`:** Header (`$337.33`, `$4.97T` MC, `$5.00T` EV, `DGS10 5.06%`), Forensics KPI ribbon (`-2.22`, `9/9`, `12.72`, `-3.4%`, `$122.3B`), Audit Drawer provenance + SEC archive link, Capital Allocation/WACC (`10.0%` AAA)/CCC/Macro Stress charts, Reverse DCF `5Y` (`31.8%`) → `10Y` (`18.0%`) toggle, Statements tab click-to-audit, and Light/Dark theme switch all verified
  - **`JPM`:** Amber `SECTOR GUARDRAIL ACTIVE (BANK FINANCIAL, SIC 6021)` banner and locked Beneish/Altman Z/ROIC/Reverse DCF states verified
  - **`BA`:** DuPont `NEG EQ` (`FY2021–FY2024`) & `THIN EQ` (`FY2025`, `209.96x` leverage) badges and non-convergent Reverse DCF diagnostic verified
  - **`TSLA`:** Non-convergent GAAP Reverse DCF banner verified; clicking `Test higher margin (17%)` updated implied 5Y CAGR to `98.3%` and all 25 heatmap cells

### Local Run Instructions

```powershell
# Terminal 1 — FastAPI Backend
cd d:\glassbox-equity\glassbox-equity\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Next.js Frontend
cd d:\glassbox-equity\glassbox-equity\frontend
npm run dev -- --port 3000
```

Open `http://127.0.0.1:3000`.


---

## Phase 4 — Peer Benchmarking, Printable Tear Sheet, 15-Ticker DB & Portfolio Packaging

**Status:** COMPLETE & VERIFIED (ALL 4 PHASES DONE)  
**Date:** 2027-01-01

### Step 0 — Phase 3 Polish Applied
1. **FCF ex-SBC Conversion % (`forensics.py`, `analytics.py`, `ForensicsTab.tsx`):** Added `fcf_conversion_ex_sbc_pct = FCF_ex_SBC / Net Income` so `Deduct SBC = ON` displays true economic conversion (`AAPL` FY2026: **`92.5%`**, not `102.9%`).
2. **Always-Visible Audit Cue (`AuditedNumber.tsx`):** Added `border-b border-dotted border-slate-500/50 hover:border-blue-400` on all clickable audited metrics and statement cells.
3. **Copy & Label Cleanup:** Removed duplicated prefix in Tab 3's SBC note; formatted locked model names cleanly in Title Case (`Altman Z-Score`, `Beneish M-Score`, `Standard ROIC/WACC`, `Reverse DCF (FCFF)`); cleaned `{t-1}` / `_t` braces to Unicode subscripts (`ₜ₋₁`, `ₜ`) in Beneish/Piotroski scorecards.

### Phase 4 Deliverables Completed
1. **Backend Peers & Tear Sheet (`backend/app/analytics/peers.py`, `schemas/analytics.py`, `api/routes.py`):**
   - `GET /api/v1/peers/compare?tickers=...&deduct_sbc=false` (handles mixed corporate, bank, insurer, negative-equity, and uncached tickers cleanly)
   - `GET /api/v1/companies/{ticker}/tearsheet?deduct_sbc=false` (consolidated 1-page report payload including filing lineage archive URLs)
   - Unit tests added in `backend/tests/test_peers_and_tearsheet.py`
2. **Pre-Seeded 15-Company Flagship Database (`backend/scripts/seed_flagship_db.py`):**
   - Database: `backend/data/glassbox.db` (`10.25 MB`)
   - All 15 tickers synced & audited with **zero crashes**:
     `AAPL`, `MSFT`, `NVDA`, `GOOGL`, `META`, `AMZN`, `WMT`, `COST`, `TSLA`, `INTC`, `JPM`, `BAC`, `XOM`, `UNH`, `BA`
3. **Frontend — Peer Benchmarking (`frontend/src/components/pillars/PeersTab.tsx`):**
   - Unlocked `Peers` nav button + workspace tab
   - Curated presets (`Big Tech`, `Retail`, `Semis`, `Financials`, `Industrials & Energy`, `Healthcare + Mega`) + custom ticker selector
   - Institutional tabular comparison matrix + **Apache ECharts Quadrant Scatter Chart** (`ROIC − WACC Spread` vs. `PVGO %` or `Implied 10Y CAGR`)
4. **Frontend — Printable 1-Page Executive Tear Sheet (`frontend/src/app/company/[ticker]/tearsheet/page.tsx`):**
   - Unlocked `Tear Sheet` link preserving `deduct_sbc` state
   - Light-mode, Equity-Research-grade single-page `@media print` layout with `Print / Save as PDF` button, Sector Guardrail Notice, Earnings Quality, Cash Conversion & SBC Impact, 5Y Capital Allocation, ROIC vs. WACC, Reverse DCF (5Y + 10Y), 5Y historical drivers, and XBRL filing lineage footer
5. **Portfolio Documentation (Root Directory):**
   - `METHODOLOGY.md`
   - `case_studies/01_sbc_and_expectations_tech.md` (100% live DB figures: `AAPL`, `MSFT`, `NVDA`, `META`, `AMZN`, `WMT`, `COST`)
   - `case_studies/02_turnaround_forensics_boeing_and_guardrails.md` (100% live DB figures: `BA`, `JPM`, `BAC`, `UNH`)
   - `README.md` (architecture, quickstart, deployment guide)

### Final 15-Ticker Verification Summary (`seed_flagship_db.py`)

| Ticker | Sector | FY | M-Score | F-Score | Z-Score | FCF % | FCF ex-SBC % | Conv ex-SBC | ROIC | WACC | Rating | PVGO % | Impl 10Y | Hist g |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `AAPL` | `GENERAL_CORPORATE` | 2026 | `-2.22` | `9/9` | `12.59` | `28.4%` | `25.5%` | `92.5%` | `88.5%` | `9.9%` | `AAA` | `73.1%` | `17.6%` | `5.0%` |
| `MSFT` | `GENERAL_CORPORATE` | 2026 | `-2.51` | `6/9` | `8.25` | `20.2%` | `16.4%` | `40.8%` | `33.1%` | `9.9%` | `AAA` | `61.0%` | `15.1%` | `13.7%` |
| `NVDA` | `GENERAL_CORPORATE` | 2026 | `-0.92` | `4/9` | `44.19` | `44.8%` | `41.8%` | `75.2%` | `104.7%` | `15.8%` | `AAA` | `60.8%` | `18.2%` | `68.3%` |
| `GOOGL` | `GENERAL_CORPORATE` | 2025 | `-2.67` | `7/9` | `13.96` | `18.2%` | `12.0%` | `36.6%` | `34.3%` | `10.4%` | `AAA` | `63.1%` | `19.3%` | `11.8%` |
| `META` | `GENERAL_CORPORATE` | 2025 | `-2.74` | `5/9` | `9.28` | `22.9%` | `12.8%` | `42.5%` | `30.8%` | `10.4%` | `AAA` | `60.4%` | `11.7%` | `14.3%` |
| `AMZN` | `GENERAL_CORPORATE` | 2025 | `-2.60` | `6/9` | `5.99` | `1.1%` | `-1.6%` | `-15.2%` | `16.2%` | `11.2%` | `AAA` | `76.7%` | `N/M` | `11.1%` |
| `WMT` | `GENERAL_CORPORATE` | 2026 | `-2.59` | `7/9` | `6.54` | `2.1%` | `1.6%` | `51.7%` | `14.8%` | `7.2%` | `AAA` | `65.6%` | `17.2%` | `5.6%` |
| `COST` | `GENERAL_CORPORATE` | 2026 | `-2.53` | `7/9` | `9.59` | `3.1%` | `2.8%` | `91.7%` | `30.8%` | `8.6%` | `AAA` | `76.4%` | `20.6%` | `7.5%` |
| `TSLA` | `GENERAL_CORPORATE` | 2025 | `-2.87` | `5/9` | `16.59` | `6.6%` | `3.6%` | `89.5%` | `6.0%` | `13.0%` | `AAA` | `98.5%` | `N/M` | `15.2%` |
| `INTC` | `GENERAL_CORPORATE` | 2025 | `-2.63` | `6/9` | `2.80` | `-9.4%` | `-14.0%` | `N/M` | `-1.1%` | `15.3%` | `B-` | `96.9%` | `N/M` | `-9.6%` |
| `JPM` | `BANK_FINANCIAL` | 2025 | `LOCKED` | `3/7` | `LOCKED` | `N/M` | `N/M` | `N/M` | `LOCKED` | `LOCKED` | `—` | `LOCKED` | `LOCKED` | `LOCKED` |
| `BAC` | `BANK_FINANCIAL` | 2025 | `LOCKED` | `5/7` | `LOCKED` | `N/M` | `N/M` | `N/M` | `LOCKED` | `LOCKED` | `—` | `LOCKED` | `LOCKED` | `LOCKED` |
| `XOM` | `GENERAL_CORPORATE` | 2025 | `N/M` | `N/M` | `N/M` | `N/M` | `N/M` | `N/M` | `N/M` | `6.5%` | `A` | `N/M` | `N/M` | `N/M` |
| `UNH` | `INSURANCE` | 2025 | `LOCKED` | `7/9` | `LOCKED` | `3.6%` | `3.4%` | `125.3%` | `LOCKED` | `LOCKED` | `—` | `LOCKED` | `LOCKED` | `LOCKED` |
| `BA` | `GENERAL_CORPORATE` | 2025 | `-2.91` | `6/9` | `1.37` | `-2.1%` | `-2.6%` | `-103.0%` | `11.9%` | `9.6%` | `A-` | `35.5%` | `N/M` | `9.5%` |

- **Documented Real-World SEC Edge Case (`XOM`):** ExxonMobil reorganized under `ExxonMobil Holdings Corp` (`CIK 0002115436`) in 2026; only Q2–Q3 2026 `10-Q`s exist under the new CIK (historical `10-K`s remain under legacy `CIK 0000034088`). Returned honestly as `null`/`N/M` with zero spoofing or fabricated data.

### Final Automated Verification
- **`pytest`:** **58/58 passed** (`1.35s`)
- **`npx tsc --noEmit`:** **0 errors**
- **`npm run build`:** **Clean production build** (`/` static `467 kB`, `/company/[ticker]/tearsheet` dynamic `114 kB`)
- **FastAPI `TestClient` Smoke Check:** All 7 Phase 4 endpoints returned HTTP `200 OK`; `AAPL` conversion verified (`Standard = 102.9%`, `ex-SBC = 92.5%`).


---

## Final Pre-Release Audit Report (Ready for GitHub & Deployment)

**Audit Role:** Skeptical CFA Charterholder & Senior Staff Engineer  
**Date:** 2027-01-01  
**Verdict:** **PASS — Cleared for GitHub push & Vercel/Render/Fly.io deployment.**

### 1. Live 15-Ticker Adversarial Stress Audit
- Executed every backend endpoint (`/profile`, `/financials` annual & TTM, `/forensics` with `deduct_sbc=false` & `true`, `/capital-allocation` with `deduct_sbc=false` & `true`, `POST /reverse-dcf` for 5Y & 10Y + SBC toggle, `/macro-stress`, `/tearsheet`) across all **15 seeded tickers**, plus `/peers/compare` across all **6 curated preset groups**.
- **HTTP status / crashes:** **0 errors** (100% HTTP `200 OK`).
- **Strict RFC-8259 JSON (`allow_nan=False`):** **0 `NaN` / `Infinity` values** across all responses.
- **Provenance URL audit:** **7,641 `sec_archive_url` links checked — `0` malformed**.
- **SBC non-double-counting:** Verified identical `ROIC` across `deduct_sbc=false` and `deduct_sbc=true` for every ticker; verified `FCF_ex_SBC / NI < FCF / NI` whenever `SBC > 0`.
- **Sector guardrails:** Verified **0 bank/insurer metric leaks** across `JPM`, `BAC`, and `UNH` in individual pillars, `Peers` matrix/quadrant, and `Tear Sheet`.
- **Distress & split guardrails:** Verified **0 unflagged DuPont leverage spikes (`>50x`)** and **0 extreme absurd ROIC spikes (`>300%`)**.
- **Silent zero-fallback audit:** Confirmed every `or 0.0` in `backend/app/analytics/` guards an optional additive component only after verifying at least one primary component exists — zero missing statements silently defaulted to `0`.

### 2. Issues Uncovered & Fixed
| Severity | Issue | Fix Applied |
| :--- | :--- | :--- |
| **P1 — Privacy** | Personal email from `SEC_USER_AGENT` leaked in tracked `PROGRESS.md` (line 54). | Redacted cleanly; re-scanned all tracked files (**0 leaks**). |
| **P1 — Security / Deploy** | `backend/app/main.py` hardcoded `allow_origins=["*"]`. | Replaced with env-configured `CORS_ORIGINS` (default `http://localhost:3000,http://127.0.0.1:3000`) in `config.py`, `main.py`, `.env.example`, and `README.md`. |
| **P2 — Print Polish** | Missing explicit `@page` margin & `print-color-adjust: exact` in `globals.css`. | Added `@media print` rules for crisp Letter/PDF export preserving semantic badges in light mode. |
| **P2 — UI Consistency** | Tear Sheet guardrail banner printed raw snake_case model names instead of Title Case. | Mapped locked keys cleanly (`Altman Z-Score`, `Beneish M-Score`, `Standard ROIC/WACC`, `Reverse DCF (FCFF)`). |

### 3. Final Hygiene & Verification
- **Git hygiene:** `backend/.env` and `backend/data/sec_cache/` are **strictly ignored**; `backend/data/glassbox.db` (**10.25 MB**) is **trackable** for sub-second portfolio demos.
- **Frontend scan:** `0` leftover `(Ph.4)` placeholders, `0` `TODO`/`FIXME`, `0` hardcoded `localhost:8000` bypassing `NEXT_PUBLIC_API_URL`, `0` old branding strings.
- **Relative markdown links:** All verified (`METHODOLOGY.md`, `case_studies/01_sbc_and_expectations_tech.md`, `case_studies/02_turnaround_forensics_boeing_and_guardrails.md` all exist).
- **`pytest`:** **58/58 passed** (`1.34s`).
- **`npx tsc --noEmit`:** **0 errors**.
- **`npm run build`:** **Clean production build** (`/` static `467 kB`, `/company/[ticker]/tearsheet` dynamic `114 kB`).

### 4. Known Documented Limitations (Transparent, Non-Blocking)
- **`XOM` holding-company CIK split:** `ExxonMobil Holdings Corp` (`CIK 0002115436`) reorganized in 2026 and has only Q2–Q3 2026 `10-Q`s under the new CIK (historical `10-K`s remain under legacy `CIK 0000034088`). Reported honestly as `null`/`N/M`.
- **`AAPL` standalone `interest_expense` (FY2024–FY2026) & `MSFT` `acquisitions`:** Omitted from SEC `us-gaap` `companyfacts` (Apple folded interest into Other income/expense; Microsoft uses a custom `msft:` tag). Handled honestly with documented fallback/null provenance.
- **Transient Yahoo TLS flakiness:** Handled gracefully via 15-min SQLite cache + stale-cache fallback and `yfinance` fallback (zero crashes).


---

## External CFA & Senior Staff Engineer Audit Fixes (v1.0.0)

**Date:** 2027-01-01  
**All 11 audit items fixed and verified:**

### P0 / P1 Financial Math & Accounting Fixes
1. **Beneish M-Score `TATA` (`forensics.py`):** Switched from `(operating_income - OCF) / TA` to standard Beneish (1999) `(net_income - OCF) / TA`, updating formula string, input provenance (`NI (t)`), unit tests, and `METHODOLOGY.md` (with `AQI` two-term approximation disclosure).
   - Updated M-Scores: `AAPL -2.52`, `MSFT -2.64`, `NVDA -1.15`, `GOOGL -2.64`, `META -3.03`, `AMZN -2.61`, `WMT -2.72`, `COST -2.66`, `TSLA -2.89`, `INTC -2.59`, `CVX -3.03`, `BA -2.96`.
2. **Altman Z (Manufacturing) vs. Z'' (Non-Manufacturing) (`forensics.py`):** Original Altman Z (1968) restricted to manufacturing `SIC 2000–3999`; non-manufacturing `GENERAL_CORPORATE` firms now compute **Altman Z''** (`6.56*X1 + 3.26*X2 + 6.72*X3 + 1.05*(BookEquity/TotalLiab)`, cutoffs `>2.60` Safe / `1.10–2.60` Grey / `<1.10` Distress).
   - Updated Z''-Scores: `MSFT 4.59`, `GOOGL 6.79`, `META 5.34`, `AMZN 2.80`, `WMT 1.97` (`GREY`), `COST 2.83`.
   - Labels updated on both Forensics KPI card and printable Tear Sheet.
3. **Reverse DCF SBC Override Fix (`reverse_dcf.py`, `page.tsx`):** Explicit `target_margin` slider overrides are no longer bumped by `+ sbc_pct_rev` when `deduct_sbc=false`; toggling `deductSbc` in the UI clears any stale `target_margin` override.
4. **Current-Maturities Debt Double-Count Prevention (`_helpers.py`):** `compute_total_debt` skips `short_term_debt` when `long_term_debt` resolves to an inclusive tag (`LongTermDebt` or `LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities`) and `short_term_debt` resolves purely to current maturities.

### P1 Engineering & Visualization Fixes
5. **Negative-Crossing ECharts Waterfall (`ForensicsTab.tsx`):** Rewrote the Cash Conversion Bridge using ECharts `type: "custom"` (`[yStart, yEnd]` geometry) so negative steps/subtotals (`JPM`, `BA`, `INTC`) render cleanly across and below `$0`.
6. **Concurrency & SQLite Resilience (`database.py`, `repository.py`, `market_client.py`):** Added `timeout=15.0` and `PRAGMA busy_timeout=15000;`; initialized DB schema once per path via a thread-safe module-level set (removed unused `_connect`); added per-ticker `threading.Lock` with double-checked SQLite cache lookup to eliminate Yahoo thundering herds.

### P2 Production Polish & Portfolio Readiness
7. **FastAPI v1.0.0 Metadata (`main.py`, `routes.py`):** Bumped `version="1.0.0"`, removed `"Phase 1"` wording, `/health` returns `{"status": "ok", "version": "1.0.0"}`, clean tags (`companies`, `analytics`, `peers`, `macro`).
8. **Reverse DCF Formula & Slider Bounds (`reverse_dcf.py`, `ReverseDCFTab.tsx`):** Dynamic `f"Implied {n_years_fc}Y CAGR - Historical 5Y CAGR"` formula; raised slider max bounds (`Sales-to-Capital` to `10.0x`, `Target Operating Margin` to `80%`).
9. **Spot WACC Benchmark Disclosure (`CapitalAllocationTab.tsx`, `METHODOLOGY.md`):** Explicitly notes the 5Y ROIC vs. WACC chart plots today's spot WACC benchmark across the 5-year window.
10. **`CVX` Added & Peer Presets Updated (`seed_flagship_db.py`, `PeersTab.tsx`):** Synced `CVX` (Chevron, `2,551` facts; note: `operating_income` omitted by integrated oil & gas reporting convention, cleanly `N/M` — `M-Score -3.03`, `F-Score 5/9`, `FCF Margin 9.0%`) into `backend/data/glassbox.db` (`10.86 MB`, **16 tickers**) and swapped `XOM` → `CVX` in curated peer presets.
11. **Cleanup & Git Hygiene:** Removed `{false && fmtPercent(0)}` and unused import in `ForensicsTab.tsx`; added dotted underline on Beneish component values; added `run.bat` to root `.gitignore` and `*.tsbuildinfo` to `frontend/.gitignore`; untracked `frontend/tsconfig.tsbuildinfo`.
