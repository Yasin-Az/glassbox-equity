"""Unit tests for Pillar 2 capital allocation, Damodaran WACC, ROIC, and CCC."""

from __future__ import annotations

import pytest

from app.analytics._helpers import lookup_synthetic_rating
from app.analytics.capital_alloc import compute_capital_allocation


def _row(metric: str, fy: int, val: float | None, fp: str = "FY") -> dict:
    return {
        "cik": "0000000001",
        "canonical_metric": metric,
        "fiscal_year": fy,
        "fiscal_period": fp,
        "period_start": f"{fy}-01-01",
        "period_end": f"{fy}-12-31",
        "value": val,
        "unit": "USD",
        "raw_xbrl_tag": f"us-gaap:{metric}",
        "accession_number": "0000000001-25-000001",
        "filing_date": f"{fy + 1}-02-15",
        "form_type": "10-K",
        "derivation_method": "direct_xbrl",
        "formula_note": None,
    }


def _company(sector: str = "GENERAL_CORPORATE", sic: str = "3571") -> dict:
    return {"cik": "0000000001", "ticker": "ACME", "name": "ACME", "sic": sic, "sector_category": sector}


def _fixture(equity: float = 100.0, include_interest: bool = True, cash: float = 30.0):
    y1 = {
        "revenue": _row("revenue", 2023, 200.0),
        "cost_of_revenue": _row("cost_of_revenue", 2023, 120.0),
        "operating_income": _row("operating_income", 2023, 40.0),
        "pretax_income": _row("pretax_income", 2023, 38.0),
        "income_tax_expense": _row("income_tax_expense", 2023, 7.6),
        "operating_cash_flow": _row("operating_cash_flow", 2023, 45.0),
        "capex": _row("capex", 2023, 10.0),
        "rd_expense": _row("rd_expense", 2023, 8.0),
        "acquisitions": _row("acquisitions", 2023, 2.0),
        "share_repurchases": _row("share_repurchases", 2023, 15.0),
        "dividends_paid": _row("dividends_paid", 2023, 5.0),
        "cash_and_equivalents": _row("cash_and_equivalents", 2023, cash),
        "short_term_investments": _row("short_term_investments", 2023, 0.0),
        "accounts_receivable": _row("accounts_receivable", 2023, 20.0),
        "inventory": _row("inventory", 2023, 12.0),
        "accounts_payable": _row("accounts_payable", 2023, 18.0),
        "short_term_debt": _row("short_term_debt", 2023, 10.0),
        "long_term_debt": _row("long_term_debt", 2023, 40.0),
        "operating_lease_liability": _row("operating_lease_liability", 2023, 5.0),
        "stockholders_equity": _row("stockholders_equity", 2023, equity),
    }
    if include_interest:
        y1["interest_expense"] = _row("interest_expense", 2023, 2.0)

    y2 = {
        "revenue": _row("revenue", 2024, 220.0),
        "cost_of_revenue": _row("cost_of_revenue", 2024, 130.0),
        "operating_income": _row("operating_income", 2024, 44.0),
        "pretax_income": _row("pretax_income", 2024, 42.0),
        "income_tax_expense": _row("income_tax_expense", 2024, 8.4),  # 20% ETR
        "operating_cash_flow": _row("operating_cash_flow", 2024, 50.0),
        "capex": _row("capex", 2024, 12.0),
        "rd_expense": _row("rd_expense", 2024, 10.0),
        "acquisitions": _row("acquisitions", 2024, 3.0),
        "share_repurchases": _row("share_repurchases", 2024, 18.0),
        "dividends_paid": _row("dividends_paid", 2024, 6.0),
        "cash_and_equivalents": _row("cash_and_equivalents", 2024, cash),
        "short_term_investments": _row("short_term_investments", 2024, 0.0),
        "accounts_receivable": _row("accounts_receivable", 2024, 24.0),
        "inventory": _row("inventory", 2024, 14.0),
        "accounts_payable": _row("accounts_payable", 2024, 22.0),
        "short_term_debt": _row("short_term_debt", 2024, 10.0),
        "long_term_debt": _row("long_term_debt", 2024, 40.0),
        "operating_lease_liability": _row("operating_lease_liability", 2024, 5.0),
        "stockholders_equity": _row("stockholders_equity", 2024, equity),
    }
    if include_interest:
        y2["interest_expense"] = _row("interest_expense", 2024, 2.0)

    return {2023: y1, 2024: y2}, dict(y2), [2023, 2024]


def test_damodaran_synthetic_rating_tables():
    # Large cap (>$5B)
    rating_lg, spread_lg, _ = lookup_synthetic_rating(10.0, 50_000_000_000.0)
    assert rating_lg == "AAA" and spread_lg == 0.0059
    rating_bbb, spread_bbb, _ = lookup_synthetic_rating(2.8, 50_000_000_000.0)
    assert rating_bbb == "BBB" and spread_bbb == 0.0147
    # Small cap (<=$5B) has stricter thresholds
    rating_sm, _, _ = lookup_synthetic_rating(10.0, 1_000_000_000.0)
    assert rating_sm == "AA"


def test_roic_wacc_eva_and_ccc_exact():
    fy_idx, ttm_idx, years = _fixture(equity=100.0, cash=30.0)
    res = compute_capital_allocation(
        company=_company(),
        fy_index=fy_idx,
        ttm_index=ttm_idx,
        sorted_years=years,
        dgs10_pct=4.0,
        dgs10_date="2026-12-30",
        market_cap=400.0,
        raw_beta=1.2,
        erp=0.05,
    )
    assert res.wacc_buildup is not None
    assert res.wacc_buildup.synthetic_credit_rating == "AAA"
    # Small-cap ($400 < $5B) uses small-cap table!Wait: 44/2 = 22x > 12.5 -> still AAA
    # Ke = 0.04 + 1.2 * 0.05 = 0.10
    assert res.wacc_buildup.cost_of_equity.value == pytest.approx(0.10)
    # Kd_pre = 0.04 + 0.0059 = 0.0459; Kd_after = 0.0459 * 0.79 = 0.036261
    # E=400, D=55, total=455
    expected_wacc = (400 / 455) * 0.10 + (55 / 455) * (0.0459 * 0.79)
    assert res.wacc_buildup.wacc.value == pytest.approx(expected_wacc, abs=1e-6)

    y24 = res.roic_history[-1]
    # NOPAT = 44 * (1 - 0.20) = 35.2
    # Total Debt = 55; Excess Cash 2024 = 30 - 0.02*220 = 25.6; IC_24 = 55 + 100 - 25.6 = 129.4
    # Excess Cash 2023 = 30 - 0.02*200 = 26.0; IC_23 = 55 + 100 - 26.0 = 129.0
    # Avg IC = 129.2
    assert y24.nopat.value == pytest.approx(35.2)
    assert y24.avg_invested_capital.value == pytest.approx(129.2)
    assert y24.roic.value == pytest.approx(35.2 / 129.2)
    assert y24.economic_profit.value == pytest.approx(((35.2 / 129.2) - expected_wacc) * 129.2)

    # CCC 2024: AvgAR=22, AvgInv=13, AvgAP=20
    ccc24 = res.ccc_history[-1]
    assert ccc24.dso.value == pytest.approx((22.0 / 220.0) * 365.0)
    assert ccc24.dio.value == pytest.approx((13.0 / 130.0) * 365.0)
    assert ccc24.dpo.value == pytest.approx((20.0 / 130.0) * 365.0)
    assert ccc24.ccc.value == pytest.approx(ccc24.dio.value + ccc24.dso.value - ccc24.dpo.value)


def test_negative_invested_capital_guardrail():
    fy_idx, ttm_idx, years = _fixture(equity=-120.0, cash=30.0)
    res = compute_capital_allocation(
        company=_company(),
        fy_index=fy_idx,
        ttm_index=ttm_idx,
        sorted_years=years,
        dgs10_pct=4.5,
        dgs10_date="2026-12-30",
        market_cap=100_000_000_000.0,
        raw_beta=1.3,
    )
    y24 = res.roic_history[-1]
    assert y24.status == "NOT_MEANINGFUL"
    assert y24.roic.value is None
    assert y24.economic_profit.value is None
    assert y24.not_meaningful_reason is not None


def test_missing_interest_expense_net_cash_fallback():
    fy_idx, ttm_idx, years = _fixture(equity=100.0, include_interest=False, cash=80.0)
    res = compute_capital_allocation(
        company=_company(),
        fy_index=fy_idx,
        ttm_index=ttm_idx,
        sorted_years=years,
        dgs10_pct=4.5,
        dgs10_date="2026-12-30",
        market_cap=500_000_000_000.0,
        raw_beta=1.1,
    )
    assert res.wacc_buildup is not None
    assert res.wacc_buildup.synthetic_credit_rating == "AAA"
    assert "net cash" in (res.wacc_buildup.rating_basis_note or "").lower()


def test_bank_disables_roic_wacc():
    fy_idx, ttm_idx, years = _fixture()
    res = compute_capital_allocation(
        company=_company(sector="BANK_FINANCIAL", sic="6021"),
        fy_index=fy_idx,
        ttm_index=ttm_idx,
        sorted_years=years,
        dgs10_pct=4.5,
        dgs10_date="2026-12-30",
        market_cap=500_000_000_000.0,
        raw_beta=1.0,
    )
    assert res.wacc_buildup is not None and res.wacc_buildup.status == "DISABLED_BY_GUARDRAIL"
    assert res.wacc_buildup.wacc.value is None
    assert res.roic_history[-1].status == "DISABLED_BY_GUARDRAIL"
    assert res.roic_history[-1].roic.value is None


def test_compute_total_debt_no_double_count_current_maturities():
    from app.analytics._helpers import compute_total_debt

    st = _row("short_term_debt", 2024, 15.0)
    st["raw_xbrl_tag"] = "us-gaap:LongTermDebtCurrent"
    lt = _row("long_term_debt", 2024, 100.0)
    lt["raw_xbrl_tag"] = "us-gaap:LongTermDebt"
    ol = _row("operating_lease_liability", 2024, 5.0)
    ol["raw_xbrl_tag"] = "us-gaap:OperatingLeaseLiability"

    total, used_rows = compute_total_debt(
        {"short_term_debt": st, "long_term_debt": lt, "operating_lease_liability": ol}
    )
    # Must NOT add st (15.0) on top of inclusive lt (100.0)
    assert total == pytest.approx(105.0)
    assert all(r["canonical_metric"] != "short_term_debt" for r in used_rows)

    # When LT is noncurrent-only, ST current maturities MUST be included
    lt_nc = dict(lt)
    lt_nc["raw_xbrl_tag"] = "us-gaap:LongTermDebtNoncurrent"
    total_nc, _ = compute_total_debt(
        {"short_term_debt": st, "long_term_debt": lt_nc, "operating_lease_liability": ol}
    )
    assert total_nc == pytest.approx(120.0)
