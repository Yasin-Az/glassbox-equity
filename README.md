# GlassBox Equity

**A fundamental analysis, earnings quality, and Reverse DCF workbench powered by SEC EDGAR filings (covering US equities and Taiwanese semiconductor ADRs).**

When looking for fundamental analysis tools for publicly traded companies, most free platforms either show ready-made financial ratios without disclosing their sources, or try to predict stock prices using "black-box" Machine Learning models. I built **GlassBox Equity** to do the exact opposite. Every figure on the screen is calculated using transparent corporate finance formulas directly from official SEC EDGAR XBRL filings and FRED macroeconomic data. With a single click, you can trace any number back to its raw XBRL tag, formula, and official filing directory on `sec.gov`.

The goal of this project is to analyze and value not only US companies (using `10-K`/`10-Q` filings under **US-GAAP**), but also major Taiwanese semiconductor firms listed as ADRs on the NYSE (**`TSM`**, **`UMC`**, and **`ASX`**, filing Form `20-F` under **IFRS**). This makes it possible to compare them side by side against US peers like **`INTC`** and **`NVDA`** with proper IAS 21 currency translation, ADR share-ratio alignment, and country risk built into the discount rate.

> **Core philosophy:** No ML stock-price predictions. No silently filling missing data with zeros. Every number must be auditable.

---

## Screenshots

### 1. TSMC (`TSM`) Forensics & Click-to-Audit Drawer (`IFRS · 20-F · TW`)
![TSMC Forensics and Audit Drawer](docs/screenshots/01_tsmc_forensics_audit.png)
*Shows the `IFRS · 20-F · TW` and `1 ADR = 5 Ord.` badges, the Net Income → OCF → FCF ex-SBC waterfall bridge, and the open Audit Drawer displaying raw `ifrs-full:` tags, IAS 21 `TWD → USD` translation rates (`FRED DEXTAUS`), and direct links to official `sec.gov` filings.*

### 2. Cross-Border Semiconductor Peer Benchmarking (`TW` vs. `US`)
![Global Semis Peer Benchmarking](docs/screenshots/02_global_semis_peers.png)
*Four-quadrant scatter chart comparing value creation (`ROIC − WACC`) against market expectations (`PVGO %`), paired with a side-by-side comparison matrix for `TSM`, `UMC`, `ASX`, `NVDA`, and `INTC`.*

### 3. Reverse DCF Expectations Lab (`MSFT`, 10-Year Horizon)
![Microsoft Reverse DCF Lab](docs/screenshots/03_reverse_dcf_lab.png)
*Separates Enterprise Value into Steady-State value vs. `PVGO`, solves market-implied 10Y revenue CAGR against historical pace, and includes interactive economic levers with a 5×5 sensitivity heatmap.*

---

## What Does This Project Actually Do?

* **One-Click Audit (`Click-to-Audit Drawer`):** Click any dotted-underlined number—from forensic ratios to individual balance sheet cells—to open an audit panel showing the exact formula, raw XBRL tag (`us-gaap:` or `ifrs-full:`), filing date, accession number, and a direct link to the filing directory on `sec.gov`. For Taiwanese ADRs, the original TWD amount and exact FX rate used for conversion are also shown.
* **Cross-Border Coverage (`US-GAAP` + `IFRS 20-F`):**
  * **US Companies:** The XBRL parser automatically handles filing restatements, 52/53-week fiscal calendars, standalone quarter extraction from cumulative YTD reports (`Q2`, `Q3`, `Q4`), and TTM derivations.
  * **Taiwanese ADRs (`TSM`, `UMC`, `ASX`):** `20-F` line items are translated from `TWD` to `USD` under **IAS 21**—using fiscal-year-average exchange rates for Income Statement and Cash Flow items, and period-end spot rates for Balance Sheet items (`FRED DEXTAUS`). ADR conversion ratios (`5:1` for `TSM`/`UMC`, `2:1` for `ASX`) are applied in Market Cap calculations to prevent valuation distortion.
* **Earnings Quality & Forensics:**
  * Cash Conversion Bridge waterfall (`Net Income → OCF → FCF → FCF ex-SBC`) with a global **`Deduct SBC`** toggle showing the real dilution impact of stock-based compensation—without double-deducting it from GAAP EBIT or NOPAT.
  * Computes **Sloan Accruals**, the 8-variable **Beneish M-Score** (`TATA = (NI − OCF) / TA`), the 9-signal **Piotroski F-Score** (with automatic stock-split warning detection), separate **Altman Z** (manufacturing) and **Altman Z''** (non-manufacturing) scores, and a **5-Step DuPont** decomposition guarded against negative or thin book equity (e.g., Boeing).
* **Capital Allocation, ROIC & Damodaran WACC:**
  * 5-year capital allocation scorecard tracking how cash is deployed across CapEx, R&D, acquisitions, buybacks, and dividends relative to OCF.
  * WACC built via Damodaran's **Synthetic Credit Rating** framework using a live risk-free rate (`FRED DGS10`), 5-year monthly OLS beta against `^GSPC`, and **Country Risk Premium (CRP)** for Taiwan (`+86 bps` on `Ke`, `+63 bps` on `Kd`, and Taiwan's `20%` statutory tax rate vs. `21%` in the US).
  * Economic Profit (EVA), Cash Conversion Cycle (`DIO`, `DSO`, `DPO`), and a Macro Stress chart overlaid with `FEDFUNDS` and `CPI YoY`.
* **Reverse DCF Lab:** Instead of guessing a target price, the engine works backward from today's market Enterprise Value. Using SciPy's `brentq` root-finder, it solves the annual 5-year or 10-year revenue CAGR required to justify the current price, alongside Steady-State vs. `PVGO` decomposition, interactive sliders (margin, sales-to-capital, ERP, terminal growth), and a 5×5 sensitivity heatmap.
* **Smart Industry Guardrails (`Sector Guardrails`):** Uses each company's SEC SIC code to automatically lock models that are not valid for that sector—for example, disabling Altman Z, Beneish M, standard ROIC/WACC, and FCFF Reverse DCF for banks (`JPM`, `BAC`) and insurers (`UNH`), with an explicit accounting explanation.
* **Peer Comparison & 1-Page Printable Tear Sheet:** Compare companies side by side with curated presets (including **`Global Semis (TW vs US)`**) on the Quadrant chart, and export a clean single-page executive summary via `/company/[ticker]/tearsheet`.
* **Preloaded 19-Company Database:** Ships with a ready-to-use SQLite database (`backend/data/glassbox.db`, ~12 MB) containing 16 US companies and 3 Taiwanese semiconductor ADRs, plus live on-demand sync for any other US ticker via the search bar.

---

## Architecture & Tech Stack

* **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLite (WAL mode), `httpx`, NumPy, SciPy (`66` automated `pytest` unit tests).
* **Data Sources:** SEC EDGAR API (financial statements & metadata), FRED (`DGS10`, `FEDFUNDS`, `CPIAUCSL`, `DEXTAUS`), and Yahoo Finance Chart API (*strictly for live share price and 5Y monthly beta—zero financial statements come from Yahoo*).
* **Frontend:** Next.js 15 (App Router), TypeScript, Tailwind CSS v4, Apache ECharts.

---

## Technical Documentation & Case Studies

All figures in the case studies below come directly from the preloaded database:

* **[METHODOLOGY.md](METHODOLOGY.md)** — Detailed accounting and valuation documentation (XBRL/IFRS normalization, IAS 21 FX translation, ADR ratios, SBC handling, Damodaran CRP WACC, SIC guardrails, and Reverse DCF math).
* **[Case Study 01 — The SBC Illusion & Market Expectations in Tech & Retail](case_studies/01_sbc_and_expectations_tech.md)** — Compares `AAPL`, `MSFT`, `NVDA`, `META`, `AMZN`, `WMT`, and `COST`, showing how deducting SBC reshapes the cash flow picture of `META` and `AMZN`.
* **[Case Study 02 — Turnaround Forensics (`BA`) & Why Banks Need Guardrails (`JPM`)](case_studies/02_turnaround_forensics_boeing_and_guardrails.md)** — Examines Boeing's negative/thin book equity and explains why industrial ratios fail on financial institutions.
* **[Case Study 03 — Foundry vs. IDM Economics & Cross-Border Valuation (`TSM`, `UMC` vs. `INTC`)](case_studies/03_foundry_vs_idm_tsmc_intel.md)** — Analyzes CapEx intensity, ROIC–WACC spreads, the `+85 bps` Taiwan CRP impact on WACC, and Reverse DCF growth hurdles.

---

## Quickstart

### 1. Backend Setup (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# Edit backend/.env and set SEC_USER_AGENT="GlassBoxEquity your-email@domain.com" (required by SEC EDGAR)
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run the test suite:
```powershell
pytest -v
```

### 2. Frontend Setup (Next.js)
```powershell
cd frontend
npm install
npm run dev -- --port 3000
```

Open `http://localhost:3000` in your browser.

---

## Known Limitations (Technical Transparency)

To keep the scope of the project transparent, key limitations are documented directly rather than hidden:

* **Current IFRS (`20-F`) Scope:** The IFRS parser is specifically built and tested for Taiwanese semiconductor ADRs (`TSM`, `UMC`, `ASX`). It is not a universal parser for all global `20-F` filers across arbitrary currencies.
* **`20-F` Reporting Lag & TTM Basis:** Foreign private issuers do not file XBRL `10-Q` reports in SEC EDGAR, so TTM mirrors the latest full `20-F` fiscal year. Currently, SEC's indexed `companyfacts` data for `TSM` and `UMC` ends at `FY2024`.
* **Spot WACC Benchmark on 5-Year Charts:** The 5-year `ROIC vs. WACC` chart plots today's spot WACC as a constant benchmark across all five years rather than reconstructing historical WACC values.
* **Domicile-Based Country Risk Premium:** Applying 100% of Taiwan's CRP to a global exporter like TSMC represents a conservative upper bound; Damodaran's revenue-weighted exposure factor ($\lambda$) is discussed further in Case Study 03.

---

*Disclaimer: This project is an educational and analytical tool for corporate finance and accounting. It is not investment advice.*