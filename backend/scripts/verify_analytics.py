"""Live Phase 2 analytical verification script (AAPL, MSFT, WMT, TSLA, JPM, BA)."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.routes import (
    get_company_capital_allocation,
    get_company_forensics,
    get_company_macro_stress,
    post_company_reverse_dcf,
    sync_company_ticker,
)
from app.config import settings
from app.db.repository import FinancialRepository
from app.schemas.analytics import ReverseDCFRequest

TICKERS = ("AAPL", "MSFT", "WMT", "TSLA", "JPM", "BA")


def _fmt_pct(v: float | None) -> str:
    return f"{v * 100:.1f}%" if v is not None else "N/A"


def _fmt_b(v: float | None) -> str:
    return f"${v / 1e9:,.1f}B" if v is not None else "N/A"


def _fmt_num(v: float | None, decimals: int = 2) -> str:
    return f"{v:.{decimals}f}" if v is not None else "N/A"


def main() -> int:
    repo = FinancialRepository(settings.resolved_db_path)

    # Ensure BA (and any uncached ticker) is synced live from SEC EDGAR
    for t in TICKERS:
        if repo.get_company_by_ticker(t) is None:
            print(f">>> Syncing {t} from live SEC EDGAR...")
            sync_res = sync_company_ticker(t, repo=repo)
            print(f"    Synced {sync_res.name} ({sync_res.sector_category}, {sync_res.facts_stored} facts)")

    print("\n" + "=" * 130)
    header = (
        f"{'Ticker':<6} {'Sector':<17} {'M-Score':<9} {'F-Score':<8} {'Z-Score':<8} "
        f"{'FCF':<9} {'FCF-SBC':<9} {'ROIC':<7} {'WACC':<7} {'Rating':<6} "
        f"{'PVGO%':<7} {'Impl 5Y':<8} {'Impl 10Y':<9} {'Hist g':<8} {'TermReinv':<9}"
    )
    print(header)
    print("-" * len(header))

    for t in TICKERS:
        f_res = get_company_forensics(t, deduct_sbc=True)
        c_res = get_company_capital_allocation(t, deduct_sbc=True)
        d_res = post_company_reverse_dcf(t, ReverseDCFRequest(deduct_sbc=True, forecast_years=5))
        d10_res = post_company_reverse_dcf(t, ReverseDCFRequest(deduct_sbc=True, forecast_years=10))
        m_res = get_company_macro_stress(t)

        m_str = (
            "LOCKED"
            if (f_res.beneish and f_res.beneish.status == "DISABLED_BY_GUARDRAIL")
            else (_fmt_num(f_res.beneish.m_score.value) if (f_res.beneish and f_res.beneish.m_score.value is not None) else (f_res.beneish.status if f_res.beneish else "N/A"))
        )
        f_str = (
            f"{int(f_res.piotroski.score.value)}/{f_res.piotroski.max_possible_score}"
            if f_res.piotroski.score.value is not None
            else "N/A"
        )
        z_str = (
            "LOCKED"
            if f_res.altman_z.status == "DISABLED_BY_GUARDRAIL"
            else _fmt_num(f_res.altman_z.z_score.value)
        )
        fcf = f_res.cash_conversion_bridge.standard_fcf.value if f_res.cash_conversion_bridge else None
        fcf_sbc = f_res.cash_conversion_bridge.fcf_ex_sbc.value if f_res.cash_conversion_bridge else None

        latest_roic = c_res.roic_history[-1] if c_res.roic_history else None
        roic_str = (
            "LOCKED"
            if (latest_roic and latest_roic.status == "DISABLED_BY_GUARDRAIL")
            else ("N/M" if (latest_roic and latest_roic.status == "NOT_MEANINGFUL") else _fmt_pct(latest_roic.roic.value if latest_roic else None))
        )
        wacc_str = (
            "LOCKED"
            if (c_res.wacc_buildup and c_res.wacc_buildup.status == "DISABLED_BY_GUARDRAIL")
            else _fmt_pct(c_res.wacc_buildup.wacc.value if c_res.wacc_buildup else None)
        )
        rating = (
            c_res.wacc_buildup.synthetic_credit_rating
            if (c_res.wacc_buildup and c_res.wacc_buildup.synthetic_credit_rating)
            else "N/A"
        )
        pvgo_str = (
            "LOCKED"
            if d_res.status == "DISABLED_BY_GUARDRAIL"
            else _fmt_pct(d_res.value_decomposition.pvgo_pct_of_ev.value if d_res.value_decomposition else None)
        )
        impl_str = (
            "LOCKED"
            if d_res.status == "DISABLED_BY_GUARDRAIL"
            else ("N/M" if d_res.implied_5y_revenue_cagr.value is None else _fmt_pct(d_res.implied_5y_revenue_cagr.value))
        )
        impl10_str = (
            "LOCKED"
            if d10_res.status == "DISABLED_BY_GUARDRAIL"
            else ("N/M" if d10_res.implied_5y_revenue_cagr.value is None else _fmt_pct(d10_res.implied_5y_revenue_cagr.value))
        )
        trr_str = (
            "LOCKED"
            if d_res.status == "DISABLED_BY_GUARDRAIL"
            else _fmt_pct(d_res.terminal_reinvestment_rate)
        )
        hist_str = (
            "LOCKED"
            if d_res.status == "DISABLED_BY_GUARDRAIL"
            else _fmt_pct(d_res.historical_5y_revenue_cagr.value)
        )

        print(
            f"{t:<6} {f_res.sector_category:<17} {m_str:<9} {f_str:<8} {z_str:<8} "
            f"{_fmt_b(fcf):<9} {_fmt_b(fcf_sbc):<9} {roic_str:<7} {wacc_str:<7} {rating:<6} "
            f"{pvgo_str:<7} {impl_str:<8} {impl10_str:<9} {hist_str:<8} {trr_str:<9}"
        )

        # Print key guardrail / edge-case diagnostics
        if t in ("AAPL", "MSFT", "TSLA", "WMT"):
            d_nongaap = post_company_reverse_dcf(t, ReverseDCFRequest(deduct_sbc=False))
            print(
                f"   -> {t} SBC Toggle check: GAAP implied g = {impl_str} vs Non-GAAP (SBC added back) = "
                f"{_fmt_pct(d_nongaap.implied_5y_revenue_cagr.value)} | "
                f"Rating note: {c_res.wacc_buildup.rating_basis_note if c_res.wacc_buildup else 'N/A'}"
            )
            print(f"   -> {t} Macro stress: {m_res.resilience_summary}")
        elif t == "JPM":
            print(
                f"   -> JPM Guardrails: Beneish={f_res.beneish.status if f_res.beneish else 'N/A'}, "
                f"AltmanZ={f_res.altman_z.status}, ROIC/WACC={c_res.wacc_buildup.status if c_res.wacc_buildup else 'N/A'}, "
                f"ReverseDCF={d_res.status}"
            )
        elif t == "BA":
            latest_dp = f_res.dupont_5y[-1] if f_res.dupont_5y else None
            print(
                f"   -> BA Negative Equity Guardrail: DuPont status={latest_dp.status if latest_dp else 'N/A'} "
                f"({latest_dp.not_meaningful_reason if latest_dp else ''})"
            )
            print(
                f"   -> BA ROIC Guardrail: status={latest_roic.status if latest_roic else 'N/A'} "
                f"| IC={_fmt_b(latest_roic.invested_capital.value if latest_roic else None)} "
                f"| ReverseDCF={d_res.status} ({d_res.diagnostic_note})"
            )

    print("=" * 130)
    print("Phase 2 live analytical verification completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
