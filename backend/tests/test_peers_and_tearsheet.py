"""Unit tests for Phase 4 peer benchmarking aggregator, tearsheet, and FCF ex-SBC conversion %."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.analytics.forensics import compute_forensics
from app.analytics.peers import build_tearsheet, compare_peers
from app.db.repository import FinancialRepository


def _seed_minimal_company(
    repo: FinancialRepository,
    cik: str,
    ticker: str,
    sic: str,
    sector: str,
    equity: float = 100.0,
    sbc: float = 10.0,
):
    repo.upsert_company(
        {
            "cik": cik,
            "ticker": ticker,
            "name": f"{ticker} Test Corp",
            "sic": sic,
            "sic_description": "Test",
            "sector_category": sector,
            "fiscal_year_end_mmdd": "1231",
            "last_synced_at": "2027-01-01T00:00:00+00:00",
        }
    )
    repo.upsert_market_snapshot(
        {
            "ticker": ticker,
            "price": 100.0,
            "beta": 1.1,
            "market_cap": 1_000_000_000_000.0,
            "fetched_at": "2099-01-01T00:00:00+00:00",  # always fresh in unit test
        }
    )
    facts = []
    for fy, rev in ((2023, 80e9), (2024, 100e9)):
        entries = {
            "revenue": rev,
            "cost_of_revenue": rev * 0.5,
            "gross_profit": rev * 0.5,
            "sga_expense": rev * 0.15,
            "operating_income": rev * 0.25,
            "interest_expense": 1e9,
            "pretax_income": rev * 0.24,
            "income_tax_expense": rev * 0.05,
            "net_income": rev * 0.19,
            "operating_cash_flow": rev * 0.28,
            "depreciation_and_amortization": rev * 0.05,
            "stock_based_compensation": sbc * 1e9,
            "capex": rev * 0.05,
            "cash_and_equivalents": 20e9,
            "short_term_investments": 5e9,
            "accounts_receivable": 10e9,
            "inventory": 5e9,
            "current_assets": 45e9,
            "ppe_net": 30e9,
            "total_assets": 120e9,
            "accounts_payable": 8e9,
            "short_term_debt": 5e9,
            "current_liabilities": 20e9,
            "long_term_debt": 25e9,
            "operating_lease_liability": 2e9,
            "total_liabilities": 50e9,
            "retained_earnings": 40e9,
            "stockholders_equity": equity * 1e9,
            "diluted_shares": 10e9,
        }
        for metric, val in entries.items():
            facts.append(
                {
                    "cik": cik,
                    "canonical_metric": metric,
                    "fiscal_year": fy,
                    "fiscal_period": "FY",
                    "period_start": f"{fy}-01-01",
                    "period_end": f"{fy}-12-31",
                    "value": val,
                    "unit": "shares" if metric == "diluted_shares" else "USD",
                    "raw_xbrl_tag": f"us-gaap:{metric}",
                    "accession_number": "0000000001-25-000001",
                    "filing_date": f"{fy + 1}-02-01",
                    "form_type": "10-K",
                    "derivation_method": "direct_xbrl",
                    "formula_note": None,
                }
            )
    repo.upsert_financial_facts(facts)
    repo.upsert_macro_series(
        [
            {"series_id": "DGS10", "observation_date": "2026-12-30", "value": 4.5, "fetched_at": "2027-01-01"},
            {"series_id": "FEDFUNDS", "observation_date": "2026-11-01", "value": 3.8, "fetched_at": "2027-01-01"},
            {"series_id": "CPI_YOY", "observation_date": "2026-11-01", "value": 3.2, "fetched_at": "2027-01-01"},
        ]
    )


def test_fcf_conversion_ex_sbc_exact(tmp_path: Path):
    repo = FinancialRepository(tmp_path / "t.db")
    _seed_minimal_company(repo, "0000000001", "AAA", "3571", "GENERAL_CORPORATE", sbc=10.0)
    co = repo.get_company_by_ticker("AAA")
    rows = repo.get_financial_facts("0000000001", fiscal_periods=["FY"])
    fy_idx: dict[int, dict[str, dict]] = {}
    for r in rows:
        fy_idx.setdefault(int(r["fiscal_year"]), {})[str(r["canonical_metric"])] = r
    res = compute_forensics(co, fy_idx, [2023, 2024], market_cap=1e12, deduct_sbc=True)
    # FY2024: NI=19B, OCF=28B, CapEx=5B, FCF=23B, SBC=10B, FCF_ex_SBC=13B
    bridge = res.cash_conversion_bridge
    assert bridge is not None
    assert bridge.fcf_conversion_pct.value == pytest.approx(23.0 / 19.0)
    assert bridge.fcf_conversion_ex_sbc_pct is not None
    assert bridge.fcf_conversion_ex_sbc_pct.value == pytest.approx(13.0 / 19.0)


def test_compare_peers_mixed_corporate_bank_and_missing(tmp_path: Path):
    repo = FinancialRepository(tmp_path / "peers.db")
    _seed_minimal_company(repo, "0000000001", "AAA", "3571", "GENERAL_CORPORATE", equity=100.0, sbc=5.0)
    _seed_minimal_company(repo, "0000000002", "BBB", "6021", "BANK_FINANCIAL", equity=150.0, sbc=2.0)
    _seed_minimal_company(repo, "0000000003", "NEG", "3721", "GENERAL_CORPORATE", equity=-50.0, sbc=1.0)

    res = compare_peers(["AAA", "BBB", "NEG", "MISSING"], repo, dgs10_pct=4.5, dgs10_date="2026-12-30", deduct_sbc=True)
    by_t = {r.ticker: r for r in res.rows}

    assert by_t["AAA"].status == "OK"
    assert by_t["AAA"].roic is not None
    assert by_t["AAA"].fcf_conversion_pct is not None

    assert by_t["BBB"].status == "GUARDRAIL_PARTIAL"
    assert by_t["BBB"].roic is None
    assert by_t["BBB"].beneish_m_score is None
    assert "standard_roic_wacc" in by_t["BBB"].guardrail_locked_models

    assert by_t["NEG"].roic is None  # negative IC guarded
    assert by_t["MISSING"].status == "NOT_CACHED"


def test_build_tearsheet_consolidated(tmp_path: Path):
    repo = FinancialRepository(tmp_path / "ts.db")
    _seed_minimal_company(repo, "0000000001", "AAA", "3571", "GENERAL_CORPORATE", equity=100.0, sbc=4.0)
    co = repo.get_company_by_ticker("AAA")
    ts = build_tearsheet(co, repo, deduct_sbc=True)
    assert ts.ticker == "AAA"
    assert ts.deduct_sbc is True
    assert ts.dgs10_pct == 4.5
    assert ts.reverse_dcf_5y.forecast_years == 5
    assert ts.reverse_dcf_10y.forecast_years == 10
    assert len(ts.filing_lineage) >= 1
    assert ts.filing_lineage[0].sec_archive_url is not None
