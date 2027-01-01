# METHODOLOGY.md — Accounting and Valuation Decisions

GlassBox Equity is built on **Deterministic Corporate Finance**, US-GAAP and IFRS accounting standards, and full transparency of data sources. It does not use any Machine Learning models for stock price prediction or black-box scoring.

---

## 1. Why Is XBRL Normalization Difficult, and How Did We Handle It?

The raw `companyfacts` data in SEC EDGAR is the only free and standard source for the financial statement history of US stocks. However, cleaning it can be full of traps for simple parsers:

- **Different tag names and case sensitivity:** Companies report the same economic concept using different tags. For example, `RevenueFromContractWithCustomerExcludingAssessedTax` versus `Revenues`, or `InterestExpenseNonoperating` with a lowercase `o` at `MSFT` and `TSLA` versus `InterestExpenseOperating` at `JPM`. Because of that, we defined a prioritized list of alternative tags (Tag Waterfall).
- **Disaggregated Line Items:** Some companies do not report the total amount of a line item. For example, instead of reporting total SG&A, `MSFT` reports `GeneralAndAdministrativeExpense` and `SellingAndMarketingExpense` separately. `AAPL` also reports commercial paper and the current portion of long-term debt separately. In these cases, our parser uses a clear sum of the components (`derived_sum_components`) without changing the actual aggregated tags.
- **52- or 53-week fiscal years:** Retailers and hardware companies (`AAPL`, `WMT`, `COST`) do not always have a fixed fiscal year-end date, and their fiscal year sometimes extends into the first days of January of the next calendar year. Periods are classified based on their actual duration (`FY`: 340–385 days, `Q`: 70–110 days, `6M YTD`: 160–205 days, and `9M YTD`: 250–295 days), and quarters are aligned with each company's `fiscal_year_end_mmdd`.
- **Separating cumulative reports (YTD) and calculating TTM:** Cash flow items in `10-Q` filings are usually cumulative. Because of that, standalone quarters are extracted separately (`Q2 = 6M - Q1`, `Q3 = 9M - 6M`, `Q4 = FY - 9M`). For TTM, flow items use the formula `Latest_FY + Latest_YTD - Prior_Year_Same_YTD`. Balance sheet items use the latest snapshot, and `diluted_shares` are never added together across periods.
- **Handling Restatements:** If there are multiple records from different filings for the same period, we always select the record with the latest filing date (`filed`). If the dates are the same, we select the highest `accession_number`.
- **Stock Split Detection:** A `10-K` usually adjusts only the latest three years after a stock split, while years four and five may remain on the old basis. One example is Walmart's 3-for-1 split in FY2022. Sudden year-over-year changes (greater than `1.9x` or lower than `0.55x`) in `diluted_shares` are marked with a `split_adjustment_warning` so they do not cause false negative results in the Piotroski F-Score.
- **CIK Changes in Holding Companies (Real Example: `XOM`):** When a company changes its holding structure and receives a new CIK (such as ExxonMobil Holdings Corp with CIK `0002115436`), the official SEC API only contains new filings under that CIK. GlassBox does not make up a CIK or create financial statements. Missing items are returned as `null` with a clear explanation.

---

## 2. Handling Stock-Based Compensation (SBC) Without Deducting It Twice

One common mistake in stock analysis is that analysts deduct SBC from EBIT or NOPAT again:

- Under **US-GAAP**, operating income (EBIT) and NOPAT already include the SBC expense as a deduction.
- On the other hand, Operating Cash Flow (OCF) adds it back to net income because SBC is a non-cash expense.

To avoid counting it twice, we handle SBC in three areas:

- **Part 1 — Cash Flow Bridge:** Normally, `FCF = OCF - CapEx`. When `Deduct SBC = ON` is enabled, the SBC amount is deducted to show `FCF ex-SBC`, the actual FCF margin, and the `FCF ex-SBC / Net Income` conversion rate.
- **Part 2 — ROIC and EVA:** We always use GAAP-based NOPAT (`EBIT × (1 - Effective Tax Rate)`), and SBC is never deducted again.
- **Part 3 — Reverse DCF:** The default setting (`deduct_sbc = true`) uses the GAAP operating margin as the actual economic baseline. Turning it off (`deduct_sbc = false`) adds the `SBC / Revenue` ratio back to the operating margin. This shows how ignoring stock dilution can artificially lower the market-implied growth requirement.

---

## 3. Invested Capital, Leases, and Negative Equity Guardrails

- **Total Debt:** The sum of short-term debt, long-term debt, and operating lease liabilities (`OperatingLeaseLiability` under ASC 842). To avoid counting the current portion of long-term debt twice, if the long-term debt tag already includes current maturities (`LongTermDebt` or `LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities`) and the short-term debt tag only represents the current portion of long-term debt (`LongTermDebtCurrent`), the current portion is not added again.
- **Excess Cash (2% Rule):** Assuming that companies need cash equal to around 2% of their revenue for daily operations, excess cash is calculated as `max(0, Cash + Short-Term Investments - 0.02 × Revenue)`.
- **Invested Capital:** `IC = Total Debt + Stockholders' Equity - Excess Cash`.
- **Clarifying the WACC Basis in the 5-Year Chart:** The 5-year `ROIC vs. WACC` chart compares each historical year's return against today's Spot WACC (based on the current risk-free rate and capital structure). It does not rebuild historical WACC values for previous years.
- **Negative Equity and IC Guardrails:**
  - If average equity is negative or zero (such as `BA` in FY2021–FY2024), ROE and financial leverage values in DuPont are returned as `null` (`NOT_MEANINGFUL`).
  - If equity has only recently become positive and is very thin, causing leverage to exceed `50x` (such as `BA` in FY2025 with leverage of `210.0x`), a `CAUTION` status is displayed.
  - If average Invested Capital is negative or zero, ROIC and EVA are locked as `NOT_MEANINGFUL`.

---

## 4. WACC Calculation Using Damodaran's Synthetic Credit Rating Method

A simple calculation of "interest expense divided by book debt" often gives the wrong result when interest rates change or when a company has net cash. Instead, we use Damodaran's **Synthetic Credit Rating** method:

- **Risk-Free Rate ($R_f$):** The live rate of the 10-year US Treasury bond, taken from the FRED `DGS10` API or the public FRED CSV file.
- **Beta ($\beta$):** A 5-year monthly OLS regression ($\text{Cov}(r_i, r_m) / \text{Var}(r_m)$) against the `^GSPC` index. The raw value is displayed, while the value used in calculations is limited (clamped) to the range `[0.30, 2.50]`.
- **Cost of Equity ($K_e$):** $K_e = R_f + \beta_{\text{used}} \times \text{ERP} + \text{CRP}$. The default ERP is `4.6%` and can be changed by the user. More details about CRP for non-US companies are provided in Section 8.
- **Pre-Tax Cost of Debt ($K_d$):** The interest coverage ratio (`EBIT / Interest Expense`) is mapped using two separate tables for large companies (`>$5B`) and small or medium-sized companies (`≤$5B`). This adds the company's default spread to $R_f$ (and, for non-US companies, to the sovereign spread). If a company does not report a separate interest expense (such as `AAPL` in FY2024–FY2026), the system first checks whether it has Net Cash (`AAA` rating), and then checks the latest year with a reported interest coverage ratio. The selected source is also recorded.
- **After-Tax WACC:**

$$
\text{WACC} = \frac{E}{E+D} K_e + \frac{D}{E+D} K_d (1 - t_{\text{statutory}})
$$

The statutory tax rate is `21%` for the US and `20%` for Taiwan.

---

## 5. Industry Guardrails Based on SIC Codes

Financial statements of banks, insurance companies, and regulated companies do not have the same structure as those of regular industrial companies. GlassBox automatically locks models that are not valid for an industry based on each company's SIC code:

| Industry Category | SIC Code Range | Locked Models | Accounting Reason |
| :--- | :--- | :--- | :--- |
| `BANK_FINANCIAL` | `6000–6299`, `6700–6797` | Altman Z, Beneish M, ROIC/WACC, Reverse DCF | Balance sheets do not separate current and non-current items. Deposits and debt are raw materials of the business, so FCFF does not make sense. These companies should be valued using DDM or Residual Income. |
| `INSURANCE` | `6300–6499` | Altman Z, Beneish M, ROIC/WACC, Reverse DCF | Insurance reserves and float distort leverage, working capital, and accrual ratios. |
| `REIT` | `6798`, `6500–6553` | Altman Z | Property-based leverage and mandatory dividend distributions (at least 90%) distort retained earnings and working capital weights. |
| `UTILITY` | `4900–4999` | Altman Z | High capital intensity and structural leverage in regulated companies can cause false bankruptcy warnings. |
| `GENERAL_CORPORATE` | All other codes | None (all enabled) | The accounting structure of industrial, service, and technology companies remains applicable. |

---

## 6. Why Is Reverse DCF More Logical Than Stock Price Prediction with Machine Learning?

Predicting next quarter's stock price using neural networks or technical indicators usually mixes short-term market noise with intrinsic value, while the assumptions remain hidden behind unclear model weights. **Reverse DCF asks the question in the opposite way:**

> "Based on today's Enterprise Value (EV), the risk-free rate, capital intensity, and operating margin, how much does the market actually expect this company to grow its revenue each year over the next 5 or 10 years to justify its current price?"

- **Year $N+1$ Terminal Value (Steady-State Terminal Value):** It follows Damodaran's reinvestment relationship:

$$
\text{Rev}_{N+1} = \text{Rev}_N \times (1 + g_{\text{term}})
$$

$$
\text{Terminal Reinvestment} = \frac{\text{Rev}_{N+1} - \text{Rev}_N}{\text{Sales-to-Capital}}
$$

To prevent the terminal value from becoming negative or unreasonable in manual tests with a very low Sales-to-Capital ratio, the terminal reinvestment rate is limited to a maximum of `90%` of positive $\text{NOPAT}_{N+1}$.

- **Precise Numerical Solution:** We use `scipy.optimize.brentq` to find the root of the equation within an annual growth range of `[-45%, +175%]`. When the operating margin is negative, or when no growth rate can justify the current price without improving the operating margin, the system shows the analytical error `NOT_MEANINGFUL` instead of making up a number.

---

## 7. Details of the Forensics Models (Beneish 1999 and Altman Z / Z'')

- **Beneish M-Score:** For the `TATA` index, we use the standard Beneish (1999) definition:

$$
\text{TATA} = \frac{\text{Net Income}_t - \text{OCF}_t}{\text{Total Assets}_t}
$$

For `AQI`, we use the standard two-component approximation `1 - (CA + PPE) / TA`, because long-term investments are not tagged consistently across US-GAAP reports.

- **Separating Altman Z (Manufacturing) from Altman Z'' (Non-Manufacturing):**
  - **Manufacturing companies (`SIC 2000–3999`):** The original Altman (1968) formula:
    `1.2*X1 + 1.4*X2 + 3.3*X3 + 0.6*(MarketCap/TotalLiab) + 1.0*(Rev/TA)`
    Thresholds: above `2.99` = safe, `1.81–2.99` = grey zone, below `1.81` = distress.
  - **Non-manufacturing companies (such as retail and software):** The **Altman Z''** model:
    `6.56*X1 + 3.26*X2 + 6.72*X3 + 1.05*(BookEquity/TotalLiab)`
    This model omits the sales-to-total-assets ratio. Thresholds: above `2.60` = safe, `1.10–2.60` = grey zone, below `1.10` = distress.

---

## 8. Cross-Border IFRS Analysis (`20-F`), IAS 21 Currency Conversion, ADR Ratios, and Damodaran Country Risk

The same auditable structure has also been implemented for foreign issuers that file `20-F` reports using the `ifrs-full` standard. For now, this specifically covers Taiwanese semiconductor ADRs (`TSM`, `UMC`, and `ASX`).

1. **Targeted and Accurate `ifrs-full` Path (`ifrs_parser.py`):** Annual items from `20-F` and `20-F/A` filings are mapped to the same 33 standard metrics. Components are added together when companies report them separately, such as SG&A, depreciation, IFRS 9 short-term investments, and debt. At `TSM` and `UMC`, the `CurrentPortionOfLongtermBorrowings` tag already includes current bonds, so it is not added again to the current bond tags. Since `20-F` companies do not file `10-Q` reports with XBRL, TTM is transparently set equal to the latest `FY`. Missing items, such as `RetainedEarnings` or dividend cash flow at `UMC`, remain `null`.
2. **Currency Conversion Under IAS 21 / ASC 830 (`TWD → USD`):** We use the official daily Federal Reserve series (`FRED DEXTAUS`, cached in SQLite, with a monthly `TWD=X` Yahoo fallback):
   - **Flow items (income statement and cash flow):** Divided by the average exchange rate for the fiscal year.
   - **Point-in-time items (balance sheet):** Divided by the period-end spot exchange rate.
   - Each converted cell stores the original amount in `TWD` and the exact conversion rate in `formula_note`, so they can be viewed in the audit drawer.
3. **Adjusting Market Cap for ADR Ratios (`market_client.py`):** The stock price on the New York Stock Exchange is quoted per ADR, while the share count in the `20-F` report is based on ordinary shares. Therefore, Market Cap is calculated using:

$$
\text{Market Cap} = \text{ADR Price} \times \left(\frac{\text{Ordinary Shares}}{\text{adr\_ratio}}\right)
$$

The ratio is `5.0` for `TSM` and `UMC`, and `2.0` for `ASX`. This prevents a 2× or 5× valuation error.

4. **Damodaran Country Risk Premium (CRP) and Sovereign Default Spread:**

| Country | CDS | CRP | Statutory Tax Rate |
| :--- | :---: | :---: | :---: |
| **US** | `0.00%` | `0.00%` | `21%` |
| **Taiwan (`TW`, Moody's `Aa3`)** | `0.63%` | `0.86%` *(adjusted for equity volatility)* | `20%` |

**Formulas:**

$$
K_e = R_f + \beta_{\text{used}} \times \text{ERP} + \text{CRP}
$$

$$
K_{d,\text{pre-tax}} = R_f + \text{CDS}_{\text{sovereign}} + \text{Spread}_{\text{company}}
$$

**Important Note About Country of Domicile vs. Source of Revenue ($\lambda$):** Applying 100% of Taiwan's country risk premium based on the company's place of registration to a global exporter like TSMC, which earns most of its sales in North America but has its main factories in Taiwan, should be considered a conservative upper limit.