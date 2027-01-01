"""Phase 4 — Pre-seed SQLite database with 15 flagship companies and run full analytics audit."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.analytics.macro_stress import compute_macro_stress
from app.analytics.peers import build_tearsheet
from app.analytics._helpers import load_facts_index
from app.api.routes import get_macro_snapshot, sync_company_ticker
from app.config import settings
from app.db.repository import FinancialRepository
from app.ingestion.market_client import get_market_snapshot

FLAGSHIP_TICKERS = (
    "AAPL",
    "MSFT",
    "NVDA",
    "GOOGL",
    "META",
    "AMZN",
    "WMT",
    "COST",
    "TSLA",
    "INTC",
    "JPM",
    "BAC",
    "CVX",
    "XOM",
    "UNH",
    "BA",
    "TSM",
    "UMC",
    "ASX",
)

CORE_INDUSTRIAL_ITEMS = (
    "revenue",
    "cost_of_revenue",
    "gross_profit",
    "operating_income",
    "net_income",
    "diluted_shares",
    "cash_and_equivalents",
    "total_assets",
    "total_liabilities",
    "stockholders_equity",
    "operating_cash_flow",
    "capex",
)


def _fmt_pct(v: float | None) -> str:
    return f"{v * 100:.1f}%" if v is not None else "N/M"


def _fmt_num(v: float | None, dec: int = 2) -> str:
    return f"{v:.{dec}f}" if v is not None else "N/M"


def main() -> int:
    repo = FinancialRepository(settings.resolved_db_path)

    print(">>> Refreshing FRED macro snapshot...")
    macro = get_macro_snapshot(refresh=True)
    if macro.dgs10:
        print(f"    DGS10={macro.dgs10.value:.2f}% ({macro.dgs10.observation_date}), CPI_YOY={macro.cpi_yoy.value:.2f}% if available")

    print(f"\n>>> Syncing {len(FLAGSHIP_TICKERS)} flagship tickers from live SEC EDGAR + Yahoo chart...")
    for t in FLAGSHIP_TICKERS:
        existing = repo.get_company_by_ticker(t)
        if existing is None:
            sync_res = sync_company_ticker(t, repo=repo)
            print(f"    [SYNCED] {t:<5} {sync_res.name[:34]:<34} | {sync_res.sector_category:<17} | {sync_res.facts_stored} facts")
        else:
            print(f"    [CACHED] {t:<5} {existing['name'][:34]:<34} | {existing['sector_category']}")
        # Ensure live market snapshot cached
        get_market_snapshot(t, repo, force_refresh=False)

    print("\n" + "=" * 145)
    header = (
        f"{'Ticker':<6} {'Sector':<17} {'FY':<5} {'M-Sc':<7} {'F-Sc':<6} {'Z-Sc':<7} "
        f"{'FCF%':<7} {'FCF-SBC%':<9} {'Conv-SBC':<9} {'ROIC':<7} {'WACC':<7} "
        f"{'Rat.':<5} {'PVGO%':<7} {'Impl10Y':<8} {'Hist g':<7} {'Missing Core'}"
    )
    print(header)
    print("-" * len(header))

    failures: list[str] = []
    for t in FLAGSHIP_TICKERS:
        try:
            company = repo.get_company_by_ticker(t)
            assert company is not None
            ts = build_tearsheet(company=company, repo=repo, deduct_sbc=True)
            fy_idx, _ttm, ys = load_facts_index(repo, str(company["cik"]))
            _ms = compute_macro_stress(company, fy_idx, ys, repo)
            latest_fy = ys[-1] if ys else 0
            yf = fy_idx.get(latest_fy, {})

            missing_core: list[str] = []
            if company["sector_category"] == "GENERAL_CORPORATE":
                for m in CORE_INDUSTRIAL_ITEMS:
                    if m not in yf or yf[m].get("value") is None:
                        missing_core.append(m)

            b = ts.forensics.cash_conversion_bridge
            f = ts.forensics
            c = ts.capital_allocation
            d10 = ts.reverse_dcf_10y
            lr = c.roic_history[-1] if c.roic_history else None

            m_s = "LOCKED" if (f.beneish and f.beneish.status == "DISABLED_BY_GUARDRAIL") else _fmt_num(f.beneish.m_score.value if f.beneish else None)
            f_s = f"{int(f.piotroski.score.value)}/{f.piotroski.max_possible_score}" if f.piotroski.score.value is not None else "N/M"
            z_s = "LOCKED" if f.altman_z.status == "DISABLED_BY_GUARDRAIL" else _fmt_num(f.altman_z.z_score.value)
            roic_s = "LOCKED" if (lr and lr.status == "DISABLED_BY_GUARDRAIL") else _fmt_pct(lr.roic.value if lr else None)
            wacc_s = "LOCKED" if (c.wacc_buildup and c.wacc_buildup.status == "DISABLED_BY_GUARDRAIL") else _fmt_pct(c.wacc_buildup.wacc.value if c.wacc_buildup else None)
            rat_s = (c.wacc_buildup.synthetic_credit_rating or "—") if (c.wacc_buildup and c.wacc_buildup.status != "DISABLED_BY_GUARDRAIL") else "—"
            pvgo_s = "LOCKED" if d10.status == "DISABLED_BY_GUARDRAIL" else _fmt_pct(d10.value_decomposition.pvgo_pct_of_ev.value if d10.value_decomposition else None)
            i10_s = "LOCKED" if d10.status == "DISABLED_BY_GUARDRAIL" else _fmt_pct(d10.implied_5y_revenue_cagr.value)
            hg_s = "LOCKED" if d10.status == "DISABLED_BY_GUARDRAIL" else _fmt_pct(d10.historical_5y_revenue_cagr.value)

            print(
                f"{t:<6} {company['sector_category']:<17} {latest_fy:<5} {m_s:<7} {f_s:<6} {z_s:<7} "
                f"{_fmt_pct(b.fcf_margin.value if b else None):<7} "
                f"{_fmt_pct(b.fcf_margin_ex_sbc.value if b else None):<9} "
                f"{_fmt_pct(b.fcf_conversion_ex_sbc_pct.value if (b and b.fcf_conversion_ex_sbc_pct) else None):<9} "
                f"{roic_s:<7} {wacc_s:<7} {rat_s:<5} {pvgo_s:<7} {i10_s:<8} {hg_s:<7} "
                f"{', '.join(missing_core) if missing_core else 'OK'}"
            )
        except Exception as exc:
            failures.append(f"{t}: {exc}")
            print(f"{t:<6} ERROR: {exc}")

    print("=" * 145)
    db_size_mb = settings.resolved_db_path.stat().st_size / (1024 * 1024)
    print(f"Database: {settings.resolved_db_path} ({db_size_mb:.2f} MB)")
    if failures:
        print(f"FAILURES ({len(failures)}): {failures}")
        return 1
    print(f"All {len(FLAGSHIP_TICKERS)} flagship companies synced and verified with zero crashes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
