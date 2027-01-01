# Case Study 02 — Turnaround Forensics (`BA`) & Why Sector Guardrails Matter (`JPM`)

*All figures below are pulled directly from GlassBox Equity's live pre-seeded SQLite database (`SEC EDGAR XBRL` + `FRED DGS10 = 5.06%`). Zero numbers are estimated or mocked.*

---

## Executive Question

Financial ratio tools routinely break down in two situations: **(1) distressed turnarounds crossing through negative book equity (`BA`)**, and **(2) banks/insurers where debt and deposits are raw operating material (`JPM`, `UNH`)**. Here is how GlassBox Equity handles both transparently instead of outputting misleading ratios.

---

## 1. Boeing (`BA`, SIC `3721`, `GENERAL_CORPORATE`) — Anatomy of a Turnaround

*SEC filing anchors: FY2025 `10-K` filed `2026-01-30`; Q3 2026 `10-Q` filed `2026-10-27`.*

### 5-Year DuPont & Balance-Sheet Trajectory

| Fiscal Year | Operating Margin | DuPont ROE | Financial Leverage | Guardrail Status |
| :--- | :---: | :---: | :---: | :--- |
| FY2021 | `-4.6%` | `N/M` | `N/M` | `NOT_MEANINGFUL` (Negative Avg Equity) |
| FY2022 | `-5.3%` | `N/M` | `N/M` | `NOT_MEANINGFUL` (Negative Avg Equity) |
| FY2023 | `-1.0%` | `N/M` | `N/M` | `NOT_MEANINGFUL` (Negative Avg Equity) |
| FY2024 | `-16.1%` | `N/M` | `N/M` | `NOT_MEANINGFUL` (Negative Avg Equity) |
| **FY2025** | **`+4.8%`** | **`289.1%`** | **`210.0×`** | **`CAUTION` (Thin Avg Equity Turnaround)** |

### What Naive Tools Get Wrong vs. What GlassBox Surfaces
1. **Negative & Thin-Equity Distortion:** From FY2021–FY2024, Boeing carried negative stockholders' equity (`-$15.0B` to `-$3.9B`), so a naive tool prints absurd negative-divided-by-negative "positive" ROE. GlassBox suppresses ROE and Leverage (`NOT_MEANINGFUL`) across all four years. In FY2025, equity barely crossed positive (`+$5.45B`), making average equity tiny (`+$0.77B`) and inflating raw ROE to **`289.1%`** (`210.0×` leverage) — immediately flagged **`CAUTION`**.
2. **Distress vs. Operating Turnaround Tension:**
   - **Altman Z-Score (Manufacturing, SIC 3721):** **`1.37` (`DISTRESSED`)** — reflects years of accumulated deficit and `$56.4B` total debt (including leases).
   - **FY2025 / TTM Recovery:** `operating_income` swung to `+$4.28B` (FY2025) and `+$9.73B` (TTM), yielding **`ROIC = 11.9%`** vs. **`WACC = 9.6%`** (`A-` synthetic rating from `3.98×` TTM EBIT/Interest).
   - **Cash-Flow Skepticism:** Despite positive GAAP earnings, **FY2025 FCF was `-$1.88B`** (`-$2.30B` ex-SBC, **`-103.0%` conversion**), and `TTM Net Income ($7.66B)` materially exceeded `TTM OCF ($4.01B)` — characteristic of non-cash/divestiture gains during restructuring.
3. **Honest Non-Convergent Reverse DCF:** Because Boeing's 3-year average operating margin (`-4.1%`) remains negative, GlassBox returns **`NOT_MEANINGFUL`** rather than forcing a bogus growth number, prompting the analyst to test margin-recovery scenarios manually via the slider.

---

## 2. JPMorgan Chase (`JPM`, SIC `6021`, `BANK_FINANCIAL`) — Enforcing Sector Guardrails

*SEC filing anchors: FY2025 `10-K` filed `2026-02-13`; Q3 2026 `10-Q` filed `2026-11-03`.*

### Why Industrial Metrics Fail on Banks
- **Unclassified Balance Sheet:** Banks do not report Current Assets, Current Liabilities, Inventory, COGS, or industrial CapEx. Any tool that silently defaults those to `0` emits fabricated ratios.
- **Debt Is Raw Material:** For JPMorgan (`$4.42T` FY2025 total assets, `$362.4B` equity), deposits and wholesale funding are the bank's core operating input — separating "operating" vs. "financing" cash flows is undefined.

### GlassBox Guardrail Output (`SIC 6021`)

| Analytical Model | Status | Explanation |
| :--- | :---: | :--- |
| **Altman Z-Score** | `DISABLED_BY_GUARDRAIL` | Working capital & asset-turnover weights are undefined without current/non-current splits. |
| **Beneish M-Score** | `DISABLED_BY_GUARDRAIL` | `DSRI`, `GMI`, `AQI`, and `TATA` assume manufacturing/services revenue–COGS–receivables structures. |
| **Standard ROIC / WACC** | `DISABLED_BY_GUARDRAIL` | Debt and deposits cannot be separated into financing vs. operating capital. |
| **Reverse DCF (FCFF)** | `DISABLED_BY_GUARDRAIL` | FCFF is undefined for banks; evaluate via **DDM / Residual Income** models instead. |
| **Cash Conversion Bridge** | `ENABLED` (with note) | Contextual note warns that OCF mixes loan/deposit and trading flows with net income. |
| **Piotroski F-Score** | `3/7` (Partial) | Evaluates only valid bank-applicable signals without failing missing industrial lines. |

*(Same guardrails apply automatically to `BAC` (`BANK_FINANCIAL`) and `UNH` (`INSURANCE`, SIC `6324`).)*

---

## Conclusion

Analytical credibility requires knowing **when NOT to print a number**. By pairing deterministic SEC XBRL provenance with automated negative-equity, thin-equity, and SIC-code guardrails, GlassBox Equity surfaces nuance where naive dashboards mislead.
