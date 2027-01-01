# Case Study 03 — Foundry vs. IDM Economics & Cross-Border Valuation (`TSM`, `UMC` vs. `INTC`)

*All figures below are pulled directly from GlassBox Equity's live pre-seeded SQLite database (`SEC EDGAR 10-K/10-Q/20-F XBRL` + `FRED DGS10 = 5.06%` as of `2026-12-30` + `FRED DEXTAUS` FX rates). Zero numbers are estimated or fabricated.*

---

## Executive Question

Leading-edge semiconductor manufacturing is one of the most capital-intensive industries on earth. Comparing **TSMC (`TSM`, Taiwan pure-play foundry, IFRS 20-F)**, **UMC (`UMC`, Taiwan mature-node foundry, IFRS 20-F)**, and **Intel (`INTC`, US Integrated Device Manufacturer turnaround, US-GAAP 10-K)** — with **ASE Technology (`ASX`, Taiwan OSAT packaging)** and **NVIDIA (`NVDA`, US fabless customer)** for context — answers three core institutional questions:

1. Why do two companies spending ~`30–40%` of revenue on CapEx produce radically different returns on invested capital (`37.9%` vs. `-1.1%`)?
2. How does adding Damodaran's **Taiwan Country Risk Premium (`+86 bps` Ke / `+63 bps` Kd)** shift cross-border WACC — and what are the limits of pure domicile-based CRP?
3. What **10-year revenue growth** is the market pricing into each equity under a `5.06%` US Treasury yield?

---

## 1. Audited Side-by-Side Comparison (`deduct_sbc = true`)

| Metric | `TSM` (TW Foundry) | `UMC` (TW Mature Foundry) | `ASX` (TW OSAT) | `INTC` (US IDM) | `NVDA` (US Fabless) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Standard / Filing** | `IFRS · 20-F` | `IFRS · 20-F` | `IFRS · 20-F` | `US-GAAP · 10-K` | `US-GAAP · 10-K` |
| **FX / ADR Ratio** | `TWD→USD · 5:1` | `TWD→USD · 5:1` | `TWD→USD · 2:1` | `USD · 1:1` | `USD · 1:1` |
| **Latest FY (Filing Lag)** | FY2024 | FY2024 | FY2025 | FY2025 | FY2026 |
| **Price / Market Cap** | `$339.09` / `$1,758.5B` | `$12.31` / `$30.4B` | `$30.53` / `$67.6B` | `$55.52` / `$294.6B` | `$134.85` / `$3,261.5B` |
| **Enterprise Value** | `$1,716.7B` | `$29.4B` | `$72.5B` | `$292.2B` | `$3,222.0B` |
| **Revenue** | `$90.15B` | `$7.24B` | `$20.71B` | `$52.85B` | `$215.94B` |
| **Operating Margin** | **`45.68%`** | `22.22%` | `7.97%` | **`-4.19%`** | `60.38%` |
| **CapEx / Revenue** | `33.03%` | `38.12%` | `25.51%` | `27.71%` | **`2.80%`** |
| **SBC / Revenue** | `0.04%` | `0.34%` | `0.38%` | `4.61%` | `2.96%` |
| **FCF Margin (ex-SBC)** | **`30.02%`** | `1.95%` | `-3.85%` | **`-13.97%`** | `41.81%` |
| **ROIC (NOPAT / Avg IC)** | **`37.88%`** | `14.07%` | `9.08%` | **`-1.14%`** | `104.70%` |
| **WACC (incl. CRP)** | `12.84%` | `13.49%` | `13.42%` | `15.30%` | `15.82%` |
| **ROIC − WACC Spread** | **`+25.05%`** | `+0.58%` | `-4.34%` | **`-16.44%`** | `+88.88%` |
| **Economic Profit (EVA)** | **`+$22.42B`** | `+$0.06B` | `-$0.63B` | **`-$20.78B`** | `+$93.96B` |
| **Synthetic Credit Rating** | `AAA` (`126.0x`) | `AAA` (`29.4x`) | `AA` (`6.9x`) | `B-` (`1.5x`) | `AAA` (`298.5x`) |
| **PVGO % of EV** | `84.61%` | `65.43%` | `86.38%` | `96.89%` | `60.81%` |
| **Implied 10Y CAGR (GAAP)** | **`30.88%`** | `23.26%` | `N/M`* | `N/M`* | `18.21%` |
| **Historical CAGR** | `18.66%` | `4.78%` | `0.37%` | `-9.57%` | `68.30%` |
| **Beneish M / Piotroski / Z** | `-2.71` / `8/9` / `16.58` | `-2.74` / `6/9` / `N/M`† | `-2.98` / `6/9` / `3.67` | `-2.59` / `6/9` / `2.80` | `-1.15` / `4/9` / `44.19` |

*\*`ASX` and `INTC` return `N/M` on the 10Y Reverse DCF solver because current economics do not support EV under constant margins (see Section 4). †`UMC`'s `Altman Z` is `INCOMPLETE` because `RetainedEarnings` is omitted from its SEC `ifrs-full` submission.*

*(IAS 21 FX rates via `FRED DEXTAUS`: FY2024 average `32.11 TWD/USD`, spot `2024-12-31` `32.79 TWD/USD`; FY2025 average `31.17 TWD/USD`, spot `2025-12-31` `31.37 TWD/USD`. Filing anchors: `TSM` `20-F` filed `2025-04-17` [`0001193125-25-083423`]; `UMC` `20-F` filed `2025-04-24` [`0001193125-25-092142`]; `ASX` `20-F` filed `2026-04-01` [`0001193125-26-135585`]; `INTC` `10-K` `2026-01-23` / `10-Q` `2026-10-30`; `NVDA` `10-K` `2026-02-25` / `10-Q` `2026-12-09`. Note: SEC EDGAR `companyfacts` for `TSM` and `UMC` stops at `2024-12-31`, so `TTM = FY2024`.)*

---

## 2. Foundry vs. IDM Capital Intensity & Margin Structure

- **`TSM` turns massive CapEx into compounding EVA:** Over FY2020–FY2024, `TSM` invested **`$143.86B` in cumulative CapEx** (`33.0%–52.9%` of annual revenue) — *more* than `INTC`'s `$107.92B` (FY2021–FY2025). Yet because `TSM` aggregates leading-edge demand across fabless giants (`NVDA`, Apple, AMD), utilization stays high and pricing power preserves **`41.0%–49.5%` operating margins**. Even after `$29.78B` in FY2024 CapEx, `TSM` delivered **`$27.06B` in economic FCF (`30.02%` margin)**, **`37.88%` ROIC**, and **`+$22.42B` in annual EVA** — funding `$48.56B` in 5-year cumulative dividends without eroding balance-sheet quality (`$72.06B` excess cash vs. `$32.02B` debt).
- **`INTC` shows the downside operating leverage of an under-utilized IDM:** `INTC` spent **`$107.92B` in CapEx** and **`$79.08B` in R&D** over five years against only `$74.34B` of cumulative OCF while revenue contracted from **`$79.02B` (FY2021) to `$52.85B` (FY2025)** (`-9.57%` CAGR). Operating margin swung from **`+24.62%` (FY2021)** to **`-21.99%` (FY2024)** and **`-4.19%` (FY2025)**, flipping ROIC to **`-1.14%`** (`-$20.78B` EVA) and pushing its synthetic credit rating down to **`B-`** (`+524 bps` spread, `1.48x` coverage). Meanwhile, SBC consumed `$2.43B` (`4.61%` of revenue), worsening FY2025 FCF from `-$4.95B` (`-9.36%`) to **`-$7.38B` (`-13.97%` ex-SBC)** — contrasting sharply with Taiwan's cash-bonus compensation model (`0.04%–0.38%` SBC/revenue).
- **`UMC` illustrates mature-node discipline vs. reinvestment troughs:** Operating at mature nodes without EUV racing, `UMC` earned `43.86%` ROIC during the 2022 shortage cycle (`37.42%` operating margin). As pricing normalized and `UMC` ramped specialty-node CapEx (`38.12%` of FY2024 revenue), ROIC compressed to **`14.07%`** — barely clearing its `13.49%` Taiwan-adjusted WACC (`+58 bps` spread, `+$0.06B` EVA).
- **`NVDA` provides the asset-light fabless foil:** By outsourcing wafer fabrication to `TSM` and packaging to firms like `ASX`, `NVDA` requires only **`2.80%` CapEx/Revenue** (`$6.04B` on `$215.94B` revenue), enabling **`104.70%` ROIC** and **`41.81%` ex-SBC FCF margin**.

---

## 3. Cross-Border Valuation & Damodaran CRP Nuance

Under GlassBox Equity's Damodaran sovereign-risk framework, **Taiwan (Moody's `Aa3`)** carries a **`+63 bps` country default spread (`CDS`)** on pre-tax debt and an equity-volatility-scaled **`+86 bps` Country Risk Premium (`CRP`)** on cost of equity, paired with Taiwan's **`20%`** corporate statutory tax rate (vs. `21%` US):

| Company | `Rf` (`DGS10`) | Beta Used | `Ke` | `Kd` (pre-tax) | Tax | `WACC` (incl. TW Risk) | `WACC` (ex-CRP/CDS) | Net Impact |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`TSM`** | `5.06%` | `1.53` | `12.98%` | `6.28%` | `20%` | **`12.84%`** | `11.98%` | **`+85.4 bps`** |
| **`UMC`** | `5.06%` | `1.80` | `14.18%` | `6.28%` | `20%` | **`13.49%`** | `12.66%` | **`+83.3 bps`** |
| **`ASX`** | `5.06%` | `1.85` | `14.43%` | `6.39%` | `20%` | **`13.42%`** | `12.60%` | **`+82.1 bps`** |
| **`INTC`** | `5.06%` | `2.50` *(cap)* | `16.56%` | `10.30%` | `21%` | **`15.30%`** | `15.30%` | `0.0 bps` *(US)* |

**Crucial Corporate Finance Caveat (Damodaran's $\lambda$ Debate):** Assigning 100% of Taiwan's sovereign CRP by *domicile* treats `TSM` as if all cash flows faced domestic-only macro risk. In practice, because TSMC generates the vast majority of its revenue globally (particularly North America) while concentrating its most advanced wafer fabs physically in Taiwan, Damodaran's **revenue-weighted exposure factor ($\lambda$)** implies a pure domicile CRP of `+86 bps` acts as a **conservative upper bound** on financial/macro country risk — though physical/geopolitical fab concentration means institutional analysts often retain an explicit tail-risk discount. Notice too that despite the `+85 bps` hurdle, `TSM`'s **`12.84%` WACC remains `246 bps` lower than `INTC`'s `15.30%`**, because `INTC`'s capped `2.50` beta and `B-` credit spread dwarf sovereign risk.

---

## 4. Market Expectations (Reverse DCF Reality Check)

1. **`TSM` is priced for sustained AI dominance above historical pace:** With **`84.61%` of its `$1.72T` EV sitting in PVGO** (only `$264.1B` justified by zero-growth FY2024 NOPAT at `12.84%` WACC), the market demands a **`30.88%` 10-year revenue CAGR** on the stale `FY2024` baseline (`$90.15B`) vs. its `18.66%` FY2020–FY2024 CAGR. *(Important data-lag nuance: because SEC `companyfacts` has not yet indexed `TSM`'s FY2025 `20-F`, actual FY2025/FY2026 revenue growth already realized by the market is embedded inside that required `FY2024`-anchored CAGR.)*
2. **`UMC` carries surprisingly aggressive implied growth:** At `$29.4B` EV and a `0.71x` sales-to-capital ratio, `UMC` requires **`23.26%` 10-year revenue CAGR** vs. a `4.78%` historical pace (`65.43%` PVGO) — reflecting substantial embedded optimism around either node scarcity, pricing rebound, or multiple re-rating above steady-state earnings.
3. **`INTC` and `ASX` expose the limit of pure volume-driven growth:**
   - **`INTC` (`96.89%` PVGO on TTM recovery NOPAT):** Its 3-year average GAAP operating margin is **`-8.67%`**, so no revenue growth rate justifies `$292.2B` EV without a structural **margin turnaround**.
   - **`ASX` (`86.38%` PVGO):** At its `7.30%` 3-year average margin, `20%` statutory tax, and `1.28x` sales-to-capital, **incremental ROIC is only `7.49%` vs. `13.42%` WACC**. Expanding top-line revenue at current packaging margins *destroys* value, meaning investors are explicitly paying for **advanced-packaging (AI/CoWoS-adjacent) margin mix expansion**.

---

## Conclusion

Cross-border comparison using **IAS 21 FX translation**, **ADR share alignment**, **Damodaran CRP**, and **SBC-adjusted economics** shows that business-model quality (`TSM` foundry scale vs. `INTC` IDM turnaround) overwhelms sovereign domicile spreads (`+85 bps`). At the same time, anchoring valuation directly to `brentq` Reverse DCF hurdles highlights an often-overlooked reality: **under a `5.06%` risk-free rate, `NVDA` (`18.2%` implied 10Y CAGR vs. `68.3%` historical) actually carries a lower embedded growth bar than `TSM` (`30.9%` on FY2024 facts), `UMC` (`23.3%`), or turnaround-dependent `INTC`/`ASX`.**
