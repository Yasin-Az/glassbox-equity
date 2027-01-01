# METHODOLOGY.md — Accounting & Valuation Design Decisions

GlassBox Equity is built around **deterministic corporate finance, US-GAAP accounting integrity, and complete audit lineage**. Zero machine-learning price predictors or black-box scores are used anywhere in the platform.

---

## 1. Why XBRL Normalization Is Hard (And How We Solve It)

Raw SEC EDGAR `companyfacts` JSON is the only free institutional-grade historical filing source for US equities, but it is notoriously hostile to naive parsers:

1. **Tag Aliases & Case Sensitivity:** Companies report identical economic concepts under different US-GAAP tags (e.g., `RevenueFromContractWithCustomerExcludingAssessedTax` vs. `Revenues`; `InterestExpense` vs. `InterestExpenseNonoperating` with lowercase `o` for `MSFT` and `TSLA` vs. `InterestExpenseOperating` for `JPM`). GlassBox uses prioritized fallback tag waterfalls in `backend/app/normalization/taxonomy_map.py`.
2. **Disaggregated Line Items:** Some filers omit combined totals (e.g., `MSFT` omits `SellingGeneralAndAdministrativeExpense` and reports `GeneralAndAdministrativeExpense` and `SellingAndMarketingExpense` separately; `AAPL` reports `CommercialPaper` and `LongTermDebtCurrent` separately). Our parser applies explicit, audited composite fallbacks (`derived_sum_components`) without overwriting true combined tags.
3. **52/53-Week Fiscal Calendars:** Retailers and hardware firms (`AAPL`, `WMT`, `COST`) end fiscal years on fluctuating dates (including early-January spillovers into the next calendar year). We bucket durations with realistic tolerances (`FY` 340–385d, `Q` 70–110d, `6M YTD` 160–205d, `9M YTD` 250–295d) and anchor quarters to each company's `fiscal_year_end_mmdd` via day-offset math.
4. **YTD Disambiguation & TTM Derivation:** Cash flow items are typically reported cumulatively YTD on Form `10-Q`. Standalone quarters are derived explicitly (`Q2 = 6M - Q1`, `Q3 = 9M - 6M`, `Q4 = FY - 9M`). TTM flows compute `Latest_FY + Latest_YTD - Prior_Year_Same_YTD`; Balance Sheet items take the latest snapshot; `diluted_shares` is **never summed** across periods.
5. **Restatement Resolution:** When the same `(period_end, duration_bucket)` appears across multiple filings, GlassBox always retains the observation with the latest `filed` date (tie-break by highest `accession_number`).
6. **Stock-Split Anomalies:** Form `10-K` typically restates only 3 fiscal years after a split, leaving years 4–5 on an unadjusted pre-split share basis (observed directly in `WMT`'s FY2022 3-for-1 split). Abrupt YoY jumps (`> 1.9x` or `< 0.55x`) in `diluted_shares` trigger `split_adjustment_warning`, causing Piotroski F-Score dilution checks to skip transparently (`WARNING_SPLIT_UNADJUSTED`) rather than emit false negatives.
7. **Holding-Company CIK Splits (Observed Edge Case: `XOM`):** When an issuer reorganizes under a new parent CIK mid-year (e.g., `ExxonMobil Holdings Corp`, CIK `0002115436`), SEC's `companyfacts` API contains only filings submitted under that new CIK (e.g., Q2–Q3 `10-Q`s with no `10-K` yet). GlassBox refuses to silently spoof CIKs or fabricate missing annual statements — unavailable lines remain `null` with explicit provenance reasons.

---

## 2. Stock-Based Compensation (SBC) Without Double-Counting

A common analytical mistake in equity research is subtracting SBC from `NOPAT` or `EBIT`:

- Under **US-GAAP**, `Operating Income (EBIT)` and `NOPAT` **already deduct SBC** as a real compensation expense.
- By contrast, `Operating Cash Flow (OCF)` **adds SBC back** as a non-cash item.

GlassBox handles this cleanly across all three pillars:
- **Pillar 1 (Cash Flow Bridge):** Standard `FCF = OCF - CapEx`. Toggling **`Deduct SBC = ON`** appends `- SBC` → `FCF ex-SBC = FCF - SBC`, `FCF Margin ex-SBC`, and `FCF ex-SBC / Net Income` conversion.
- **Pillar 2 (ROIC & EVA):** Always uses GAAP `NOPAT = EBIT × (1 - Effective Tax Rate)`. SBC is **never subtracted a second time**.
- **Pillar 3 (Reverse DCF):** Default **`deduct_sbc = true`** uses GAAP Operating Margin (true economic baseline). Toggling **`deduct_sbc = false`** adds `SBC / Revenue` back to the margin/NOPAT baseline to illustrate how treating SBC as "free" artificially lowers the market-implied growth hurdle.

---

## 3. Invested Capital, Leases & Negative Equity Guardrails

- **Total Debt:** `Short-Term Debt + Long-Term Debt + Operating Lease Liability` (capturing ASC 842 on-balance-sheet lease commitments). To prevent double-counting current maturities, when `long_term_debt` resolves to an inclusive tag (`us-gaap:LongTermDebt` or `us-gaap:LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities`) and `short_term_debt` resolves purely to current maturities (`LongTermDebtCurrent` or `LongTermDebtAndCapitalLeaseObligationsCurrent`), the current-maturities line is excluded from the sum.
- **Excess Cash (2% Rule):** `Excess Cash = max(0, Cash + Short-Term Investments - 0.02 × Revenue)`, reserving 2% of revenue as necessary operating cash rather than treating every dollar as surplus.
- **Invested Capital:** `IC = Total Debt + Stockholders' Equity - Excess Cash`.
- **Spot WACC Benchmark Disclosure:** Five-year ROIC vs. WACC trend charts compare each historical year's ROIC against **today's spot Damodaran WACC benchmark** across the 5-year window (not reconstructed historical risk-free rates or historical betas).
- **Negative Equity & Invested Capital Guardrails:**
  - If `Average Stockholders' Equity ≤ 0` (e.g., `BA` FY2021–FY2024), DuPont `ROE` and `Financial Leverage` return `null` (`NOT_MEANINGFUL`).
  - If `Average Stockholders' Equity` is thinly positive causing `Financial Leverage > 50x` (e.g., `BA` FY2025 at `210.0x`), DuPont flags `CAUTION`.
  - If `Average Invested Capital ≤ 0`, `ROIC` and `EVA` return `null` (`NOT_MEANINGFUL`).

---

## 4. Damodaran-Style Synthetic Credit Rating WACC

Using historical `Interest Expense / Book Debt` breaks down when debt matures, rates shift, or companies hold net cash. GlassBox implements Aswath Damodaran's **Synthetic Credit Rating** approach:

- **Risk-Free Rate ($R_f$):** Live FRED `DGS10` (10-Year US Treasury yield), fetched via API key or automatic public CSV fallback.
- **Beta ($\beta$):** Live 5-year monthly OLS regression ($\text{Cov}(r_i, r_m) / \text{Var}(r_m)$) against `^GSPC`, displayed raw and clamped to `[0.30, 2.50]`.
- **Cost of Equity:** $K_e = R_f + \beta_{\text{used}} \times \text{ERP}$ (default `ERP = 4.6%`, user-adjustable).
- **Pre-Tax Cost of Debt ($K_d$):** Maps `EBIT / Interest Expense` onto separate **Large-Cap (`>$5B`)** and **Small/Mid-Cap (`≤$5B`)** rating brackets to add the corresponding default spread to $R_f$. When standalone `interest_expense` is omitted (e.g., `AAPL` FY2024–FY2026), the engine cleanly falls back to net-cash AAA check or the most recent reported FY interest coverage, documenting the exact fallback period in provenance.
- **After-Tax WACC:** $\text{WACC} = \frac{E}{E+D} K_e + \frac{D}{E+D} K_d (1 - 0.21)$.

---

## 5. Sector-Aware SIC Guardrails

Financial institutions and regulated/property balance sheets break standard industrial ratios. GlassBox classifies every SEC SIC code and locks invalid models automatically:

| Sector Category | SIC Ranges | Locked Models | Accounting Rationale |
| :--- | :--- | :--- | :--- |
| `BANK_FINANCIAL` | `6000–6299`, `6700–6797` | Altman Z, Beneish M, ROIC/WACC, FCFF Reverse DCF | Unclassified balance sheets; deposits/debt are raw operating material; FCFF undefined (use DDM / Residual Income). |
| `INSURANCE` | `6300–6499` | Altman Z, Beneish M, ROIC/WACC, FCFF Reverse DCF | Policyholder reserves & float distort industrial leverage, working capital, and accrual indices. |
| `REIT` | `6798`, `6500–6553` | Altman Z | Property-backed leverage & mandatory ≥90% distributions distort RE/TA and WC/TA weights. |
| `UTILITY` | `4900–4999` | Altman Z | Regulated rate-base capital intensity triggers false manufacturing distress signals. |
| `GENERAL_CORPORATE` | All others | None (all enabled) | Standard industrial/consumer/tech corporate accounting applies. |

---

## 6. Why Reverse DCF Beats ML Stock-Price Prediction

Predicting next-quarter stock prices with LSTMs or technical-indicator classifiers conflates short-term sentiment noise with intrinsic value and hides assumptions behind opaque weights. **Reverse DCF flips the question:**

> *"Given today's market Enterprise Value, risk-free rate, capital intensity, and operating margin, what 5-year or 10-year revenue CAGR must this company actually deliver to justify its current price?"*

- **Year `N+1` Steady-State Terminal Value:** Follows Damodaran's reinvestment identity (`Rev_{N+1} = Rev_N × (1 + g_term)`, `Terminal Reinvestment = (Rev_{N+1} - Rev_N) / Sales-to-Capital`, capped at `90%` of positive `NOPAT_{N+1}` so extreme low-capital-efficiency overrides never yield negative perpetuity value).
- **Exact Root-Finding:** Uses grid-bracketed `scipy.optimize.brentq` over `[-45%, +175%]` annual CAGR, reporting explicit `NOT_MEANINGFUL` diagnostics whenever non-positive margins or extreme expectations make convergence impossible without margin expansion.

---

## 7. Forensic Model Details (Beneish 1999 & Altman Z / Z'')

- **Beneish M-Score (`TATA` & `AQI`):** Uses the standard Beneish (1999) total-accruals definition **`TATA = (Net Income_t - OCF_t) / Total Assets_t`**. Asset Quality Index (`AQI`) uses the standard two-term non-current asset approximation **`1 - (CA + PPE) / TA`** (excluding separate long-term marketable securities where not uniformly tagged across US-GAAP filers).
- **Altman Z (Manufacturing) vs. Altman Z'' (Non-Manufacturing):**
  - Public manufacturing firms (**`SIC 2000–3999`**): Original Altman Z (1968) — `1.2*X1 + 1.4*X2 + 3.3*X3 + 0.6*(MarketCap/TotalLiab) + 1.0*(Rev/TA)` (`> 2.99` Safe, `1.81–2.99` Grey, `< 1.81` Distress).
  - Non-manufacturing `GENERAL_CORPORATE` firms (e.g., Retail, Software): **Altman Z''** — `6.56*X1 + 3.26*X2 + 6.72*X3 + 1.05*(BookEquity/TotalLiab)` (omitting `Sales/TA`, with cutoffs `> 2.60` Safe, `1.10–2.60` Grey, `< 1.10` Distress).
