"""Live SEC EDGAR Phase 1 verification script (AAPL, MSFT, WMT, TSLA, JPM).

Does NOT mock SEC responses. Requires a valid SEC_USER_AGENT in backend/.env.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.routes import get_company_financials, get_company_profile, get_macro_snapshot, sync_company_ticker
from app.config import settings
from app.db.repository import FinancialRepository
from app.normalization.taxonomy_map import CANONICAL_METRICS

DEFAULT_TICKERS = ("AAPL", "MSFT", "WMT", "TSLA", "JPM")
KEY_METRICS = (
    "revenue",
    "cost_of_revenue",
    "gross_profit",
    "rd_expense",
    "sga_expense",
    "operating_income",
    "interest_expense",
    "pretax_income",
    "income_tax_expense",
    "net_income",
    "diluted_shares",
    "cash_and_equivalents",
    "short_term_investments",
    "accounts_receivable",
    "inventory",
    "current_assets",
    "ppe_net",
    "total_assets",
    "accounts_payable",
    "short_term_debt",
    "current_liabilities",
    "long_term_debt",
    "operating_lease_liability",
    "total_liabilities",
    "retained_earnings",
    "stockholders_equity",
    "operating_cash_flow",
    "depreciation_and_amortization",
    "stock_based_compensation",
    "capex",
    "acquisitions",
    "share_repurchases",
    "dividends_paid",
)


def _fmt_val(val: float | None, unit: str) -> str:
    if val is None:
        return "None"
    if unit == "shares":
        return f"{val / 1e9:,.3f}B"
    return f"${val / 1e9:,.2f}B"


def _get_metric(period_payload, metric: str):
    for stmt in (period_payload.income_statement, period_payload.balance_sheet, period_payload.cash_flow):
        if metric in stmt:
            return stmt[metric]
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Phase 1 live SEC EDGAR pipeline.")
    parser.add_argument("--tickers", nargs="+", default=list(DEFAULT_TICKERS))
    parser.add_argument("--skip-macro", action="store_true")
    args = parser.parse_args()

    try:
        ua = settings.validate_sec_user_agent()
    except ValueError as exc:
        print(f"\n[BLOCKED] {exc}\n", file=sys.stderr)
        return 2

    print(f"Using SEC_USER_AGENT: {ua}")
    print(f"SQLite DB path: {settings.resolved_db_path}")
    print("=" * 110)

    repo = FinancialRepository(settings.resolved_db_path)

    for ticker in args.tickers:
        t = ticker.upper().strip()
        print(f"\n>>> Syncing {t} from live SEC EDGAR...")
        sync_res = sync_company_ticker(t, repo=repo)
        profile = get_company_profile(t)
        annual = get_company_financials(t, period="annual", years=5)
        ttm = get_company_financials(t, period="ttm", years=1)

        print(
            f"Company: {profile.name} ({profile.ticker}) | CIK: {profile.cik} | "
            f"SIC: {profile.sic} ({profile.sic_description}) | Sector: {profile.sector_category} | "
            f"FYE: {profile.fiscal_year_end_mmdd} | Facts stored: {sync_res.facts_stored}"
        )

        # Print 5Y FY + TTM verification table
        fy_periods = list(reversed(annual.periods))  # oldest -> newest
        ttm_period = ttm.periods[0] if ttm.periods else None
        headers = [f"FY{p.fiscal_year}" for p in fy_periods] + (["TTM"] if ttm_period else [])
        col_w = 13
        header_line = f"{'Metric':<30}" + "".join(f"{h:>{col_w}}" for h in headers) + "   Resolved Tag (Latest FY / Method)"
        print("-" * len(header_line))
        print(header_line)
        print("-" * len(header_line))

        missing_latest: list[str] = []
        split_warnings: list[str] = []
        for metric in KEY_METRICS:
            vals = []
            unit = "USD"
            for p in fy_periods:
                av = _get_metric(p, metric)
                unit = av.unit if av else unit
                vals.append(_fmt_val(av.value if av else None, unit))
                if metric == "diluted_shares" and av and av.provenance.formula_note and "split_adjustment_warning" in av.provenance.formula_note:
                    split_warnings.append(f"FY{p.fiscal_year}: {av.provenance.formula_note}")
            if ttm_period:
                av_ttm = _get_metric(ttm_period, metric)
                vals.append(_fmt_val(av_ttm.value if av_ttm else None, unit))

            latest_av = _get_metric(fy_periods[-1], metric) if fy_periods else None
            if latest_av is None or latest_av.value is None:
                missing_latest.append(metric)
                tag_info = "MISSING"
            else:
                tag_info = f"{latest_av.provenance.raw_xbrl_tag} [{latest_av.provenance.derivation_method}]"
            print(f"{metric:<30}" + "".join(f"{v:>{col_w}}" for v in vals) + f"   {tag_info}")

        print("-" * 110)
        print(f"Latest FY missing items ({len(missing_latest)}/{len(CANONICAL_METRICS)}): {missing_latest or 'None'}")
        if split_warnings:
            print("Split warnings detected:")
            for w in split_warnings:
                print(f"  - {w}")

        if t == "JPM" or profile.sector_category != "GENERAL_CORPORATE":
            print(f"\nSector Guardrail Output for {t} ({profile.sector_category}):")
            for model_name, elig in profile.model_eligibility.items():
                status = "ENABLED" if elig.enabled else "DISABLED"
                print(f"  - {model_name:<24}: {status}" + (f" | {elig.reason}" if elig.reason else ""))

    if not args.skip_macro:
        print("\n" + "=" * 110)
        print(">>> Fetching live FRED macro snapshot...")
        macro = get_macro_snapshot(refresh=True)
        for obs in (macro.dgs10, macro.fedfunds, macro.cpiaucsl, macro.cpi_yoy):
            if obs:
                print(
                    f"  {obs.series_id:<10}: {obs.value:.4f} {obs.unit:<22} "
                    f"(as of {obs.observation_date}, source={obs.source})"
                )

    print("\nPhase 1 live verification completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
