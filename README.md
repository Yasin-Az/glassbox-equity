# GlassBox Equity

**Auditable SEC EDGAR Fundamental Analysis, Earnings Quality & Reverse DCF Workbench**

GlassBox Equity is a full-stack institutional research terminal for US public equities — built to mirror the workflow of a CFA charterholder or equity research analyst. **Every calculated figure is deterministic, grounded in official SEC US-GAAP XBRL filings and live FRED macro data, and clickable to inspect its exact formula and official SEC filing archive.**

> **Core Philosophy:** Zero black-box ML price predictions. Zero fake/mock fallbacks. Complete click-to-audit provenance.

---

## Key Capabilities

- **Glass-Box Click-to-Audit Drawer:** Click *any* dotted-underlined number (KPI, ratio, chart input, or statement cell) to inspect its formula, rationale, raw `us-gaap:` XBRL tag, accession number, filing date, derivation method, and a direct link to the official `sec.gov/Archives/edgar/` filing.
- **Pillar 1 — Earnings Quality & Forensics:** Cash Conversion Bridge waterfall (`Net Income → OCF → FCF → FCF ex-SBC` with global `Deduct SBC` toggle), Sloan Accruals Ratio, Beneish 8-Variable M-Score, Piotroski 9-Signal F-Score (split-adjustment aware), Altman Z-Score, and 5-Step DuPont ROE decomposition (negative/thin-equity guarded).
- **Pillar 2 — Capital Allocation & ROIC:** 5-Year Capital Allocation scorecard (`CapEx`, `R&D`, `Acquisitions`, `Buybacks`, `Dividends` vs. `OCF`), ROIC vs. **Damodaran-Style Synthetic Credit Rating WACC** (live FRED `DGS10` + 5Y monthly OLS beta vs. `^GSPC`), Economic Profit (EVA), Cash Conversion Cycle (`DIO`/`DSO`/`DPO`), and FRED Macro Stress overlay (`FEDFUNDS`, `CPI_YOY`).
- **Pillar 3 — Reverse DCF Expectations Lab:** Steady-State EV vs. `PVGO` split, grid-bracketed `scipy.optimize.brentq` solver for **5Y or 10Y implied revenue CAGR** vs. historical pace, non-double-counted SBC toggle, interactive economic sliders, and a 5×5 ECharts sensitivity heatmap.
- **Peer Benchmarking Quadrant:** Curated presets (`Big Tech`, `Retail`, `Semis`, `Financials`, `Industrials & Energy`) + custom tickers, comparison matrix, and ECharts `ROIC−WACC Spread vs. PVGO% / Implied 10Y g` quadrant scatter chart.
- **Printable 1-Page Executive Tear Sheet:** Dedicated `/company/[ticker]/tearsheet` route styled with clean `@media print` CSS for instant Save-as-PDF equity research summaries.
- **Sector-Aware SIC Guardrails:** Automatically locks non-applicable industrial models for Banks (`JPM`, `BAC`), Insurers (`UNH`), REITs, and Utilities with concise accounting rationales.
- **Pre-Seeded 15-Company Flagship Database:** Ships with `backend/data/glassbox.db` (`~10 MB`) pre-synced for instant exploration (`AAPL`, `MSFT`, `NVDA`, `GOOGL`, `META`, `AMZN`, `WMT`, `COST`, `TSLA`, `INTC`, `JPM`, `BAC`, `XOM`, `UNH`, `BA`), plus live on-demand sync for any US ticker.

---

## Architecture

```text
SEC EDGAR REST API (submissions + companyfacts) + FRED (DGS10 / FEDFUNDS / CPIAUCSL) + Yahoo Price/5Y Beta
        │
        ▼
Python Ingestion & XBRL Normalization Engine (rate limit ≤8 req/s, restatements, 52/53-week, YTD/Q4/TTM)
        │
        ▼
SQLite Local Store (companies, financial_facts, macro_series, market_snapshots)
        │
        ▼
Deterministic Analytics Layer (forensics | capital_alloc | reverse_dcf | macro_stress | peers)
        │
        ▼
FastAPI REST API  ──►  Next.js 15 App Router + TypeScript + Tailwind v4 + Apache ECharts
```

---

## Local Quickstart

### 1. Backend (FastAPI + Python 3.11+)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# Edit backend/.env to set SEC_USER_AGENT="GlassBoxEquity you@yourdomain.com"
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run tests:
```powershell
pytest -v
```

*(Optional)* Re-seed all 15 flagship companies:
```powershell
python scripts/seed_flagship_db.py
```

### 2. Frontend (Next.js + ECharts)
```powershell
cd frontend
npm install
# Optional: copy .env.local.example .env.local (defaults to http://127.0.0.1:8000)
npm run dev -- --port 3000
```

Open `http://localhost:3000`.

---

## Deployment Guide

- **Backend (Render / Fly.io / Railway):** Deploy `backend/` with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, set `SEC_USER_AGENT` and `CORS_ORIGINS` (your Vercel URL, comma-separated; optional `FRED_API_KEY`), and include the pre-seeded `backend/data/glassbox.db` (`~10.25 MB`) for sub-second cold demos.
- **Frontend (Vercel):** Deploy `frontend/` with root directory `frontend` and set `NEXT_PUBLIC_API_URL` to your deployed backend URL.

---

## Research Documentation & Case Studies

- [METHODOLOGY.md](METHODOLOGY.md) — Rigorous accounting, XBRL normalization, SBC, WACC, and Reverse DCF design documentation.
- [Case Study 01: The SBC Illusion & Market Expectations](case_studies/01_sbc_and_expectations_tech.md) — Real SEC EDGAR data comparing `AAPL`, `MSFT`, `NVDA`, `META`, `AMZN`, `WMT`, and `COST`.
- [Case Study 02: Turnaround Forensics (`BA`) & Bank Guardrails (`JPM`)](case_studies/02_turnaround_forensics_boeing_and_guardrails.md) — Handling negative/thin equity and financial institutions cleanly.
- [PROGRESS.md](PROGRESS.md) — Phase-by-phase engineering & verification log.
