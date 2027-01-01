# Case Study 01 — The SBC Illusion & Market Expectations Across Mega-Cap Tech and Retail

*All figures below are pulled directly from GlassBox Equity's live pre-seeded SQLite database (`SEC EDGAR XBRL` + `FRED DGS10 = 5.06%`, as of `2026-12-30`). Zero numbers are estimated or mocked.*

---

## Executive Question

When investors screen mega-cap companies on **headline Free Cash Flow (FCF)** and **reported earnings multiples**, how sharply does Stock-Based Compensation (SBC) distort cash economics — and what **10-year revenue CAGR** is the market actually pricing into today's stock prices under a `5.06%` risk-free rate?

---

## 1. Side-by-Side Comparison (Seeded Flagship Universe)

| Ticker | Latest FY | FCF | SBC | FCF ex-SBC | FCF Mgn | FCF Mgn (ex-SBC) | FCF/NI Conv | Conv (ex-SBC) | ROIC | WACC | Spread | PVGO % | Impl 10Y g (GAAP) | Impl 10Y g (Non-GAAP) | Hist g |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`AAPL`** | FY2026 | `$136.1B` | `$13.8B` | `$122.3B` | `28.4%` | `25.5%` | `102.9%` | **`92.5%`** | `88.5%` | `9.9%` | `+78.6%` | `73.1%` | `17.6%` | `16.3%` | `5.0%` |
| **`MSFT`** | FY2026 | `$67.0B` | `$12.4B` | `$54.6B` | `20.2%` | `16.4%` | `50.1%` | **`40.8%`** | `33.1%` | `9.9%` | `+23.3%` | `61.0%` | `15.1%` | `13.6%` | `13.7%` |
| **`NVDA`** | FY2026 | `$96.7B` | `$6.4B` | `$90.3B` | `44.8%` | `41.8%` | `80.5%` | **`75.2%`** | `104.7%` | `15.8%` | `+88.9%` | `60.8%` | `18.2%` | `17.5%` | `68.3%` |
| **`META`** | FY2025 | `$46.1B` | `$20.4B` | `$25.7B` | `22.9%` | **`12.8%`** | `76.3%` | **`42.5%`** | `30.8%` | `10.4%` | `+20.4%` | `60.4%` | `11.7%` | **`6.9%`** | `14.3%` |
| **`AMZN`** | FY2025 | `$7.7B` | `$19.5B` | **`-$11.8B`** | `1.1%` | **`-1.6%`** | `9.9%` | **`-15.2%`** | `16.2%` | `11.2%` | `+5.0%` | `76.7%` | `N/M` | `N/M` | `11.1%` |
| **`WMT`** | FY2026 | `$14.9B` | `$3.6B` | `$11.3B` | `2.1%` | `1.6%` | `68.2%` | **`51.7%`** | `14.8%` | `7.2%` | `+7.6%` | `65.6%` | `17.2%` | `14.6%` | `5.6%` |
| **`COST`** | FY2026 | `$9.4B` | `$0.9B` | `$8.5B` | `3.1%` | `2.8%` | `101.7%` | **`91.7%`** | `30.8%` | `8.6%` | `+22.2%` | `76.4%` | `20.6%` | `19.2%` | `7.5%` |

*(SEC filing anchors: `AAPL` 10-K `2026-11-03`; `MSFT` 10-K `2026-07-29` / 10-Q `2026-10-28`; `NVDA` 10-K `2026-02-25` / 10-Q `2026-12-09`; `META` 10-K `2026-01-29` / 10-Q `2026-10-22`; `AMZN` 10-K `2026-02-06` / 10-Q `2026-10-30`; `WMT` 10-K `2026-03-13` / 10-Q `2026-11-30`; `COST` 10-K `2026-10-07` / 10-Q `2026-12-16`.)*

---

## 2. Three Key Forensic Takeaways

### A. Where SBC Completely Changes the Cash Story (`META` & `AMZN`)
- **`META`:** On a headline basis, `META` reports a crisp `22.9%` FCF margin (`$46.1B`). Once **`$20.4B` of SBC** (`17.6%` of OCF) is deducted as an economic dilution cost, FCF drops by **44%** to `$25.7B` (`12.8%` margin), and Net Income cash conversion falls from `76.3%` to **`42.5%`**.
  - On Reverse DCF, treating SBC as "free" (`deduct_sbc=false`) slashes `META`'s implied 10-year revenue CAGR from **`11.7%` down to `6.9%`** — a **480 bps hurdle illusion** purely from ignoring shareholder dilution.
- **`AMZN`:** Amid heavy AI/infrastructure CapEx, `AMZN`'s FY2025 standard FCF appears positive (`+$7.7B`, `1.1%` margin), yet `$19.5B` in SBC flips true economic cash generation **negative (`-$11.8B`, `-1.6%` margin, `-15.2%` conversion)**.

### B. Exceptional Economics Can Still Trigger Forensic Screens (`NVDA`)
- `NVDA` posts extraordinary unit economics: **`104.7%` ROIC vs. `15.8%` WACC (`+$94.0B` EVA)** and **`41.8%` FCF ex-SBC margin** (SBC is only `6.2%` of OCF).
- Yet **`Beneish M-Score = -1.15`** (`> -1.78`, `ELEVATED_RISK`) and **`Sloan Accruals = +10.9%`** (`CAUTION`). Rather than signaling fraud, this illustrates a vital CFA lesson: **probabilistic screens mechanically penalize explosive top-line growth (`68.3%` historical CAGR)** via high Sales Growth (`SGI`) and working-capital build. Analysts should always click through to the underlying 8-variable components before drawing conclusions.

### C. Expectations Reality Check (`AAPL` & `WMT` vs. `COST`)
- **`AAPL` (`$4.94T` EV)** and **`MSFT` (`$3.40T` EV)** both earn world-class ROIC-WACC spreads (`+78.6%` and `+23.3%`) with AAA synthetic credit ratings. Yet at a `5.06%` risk-free rate, `AAPL` requires **`18.0%` 10-year revenue CAGR** (`31.8%` over 5Y) vs. its `5.0%` historical pace — a much wider expectations gap than `MSFT` (`15.1%` implied vs. `13.7%` historical).
- In retail, **`COST` generates more than 2× `WMT`'s ROIC** (`30.8%` vs. `14.8%`) with near-perfect `91.7%` ex-SBC cash conversion vs. `WMT`'s `51.7%`. However, both trade at rich `65.6%–76.4%` PVGO shares of EV, requiring **`17.2%` (`WMT`)** and **`20.6%` (`COST`)** 10-year CAGRs — roughly **3×** their historical growth rates.

---

## Conclusion

Combining **SBC-adjusted Cash Conversion**, **ROIC–WACC Economic Profit**, and **Reverse DCF Expectations** prevents two classic investor errors:
1. Confusing high GAAP/Non-GAAP FCF fueled by equity dilution (`META`, `AMZN`) with true cash returned to owners.
2. Assuming a great business (`AAPL`, `COST`, `WMT`) automatically equals a low-expectations entry price in a `5%+` rate regime.
