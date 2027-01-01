"""Unit tests for Pillar 3 Reverse DCF solver, PVGO, SBC view toggle, and guardrails."""

from __future__ import annotations

import pytest

from app.analytics.reverse_dcf import _compute_dcf_ev, compute_reverse_dcf
from app.schemas.analytics import ReverseDCFRequest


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


def _fixture(margin: float = 0.25, sbc: float = 5.0):
    revs = [60.0, 70.0, 82.0, 91.0, 100.0]
    fy_index: dict[int, dict[str, dict]] = {}
    for i, rev in enumerate(revs):
        y = 2021 + i
        fy_index[y] = {
            "revenue": _row("revenue", y, rev),
            "operating_income": _row("operating_income", y, rev * margin),
            "pretax_income": _row("pretax_income", y, rev * margin),
            "income_tax_expense": _row("income_tax_expense", y, rev * margin * 0.20),
            "stock_based_compensation": _row("stock_based_compensation", y, sbc),
            "cash_and_equivalents": _row("cash_and_equivalents", y, 20.0),
            "short_term_investments": _row("short_term_investments", y, 0.0),
            "short_term_debt": _row("short_term_debt", y, 0.0),
            "long_term_debt": _row("long_term_debt", y, 10.0),
            "operating_lease_liability": _row("operating_lease_liability", y, 0.0),
            "stockholders_equity": _row("stockholders_equity", y, 40.0),
            "interest_expense": _row("interest_expense", y, 1.0),
        }
    ttm = dict(fy_index[2025])
    return fy_index, ttm, sorted(fy_index.keys())


def test_reverse_dcf_roundtrip_exact_and_heatmap_shape():
    fy_idx, ttm, years = _fixture(margin=0.25, sbc=5.0)
    company = {"cik": "0000000001", "ticker": "ACME", "name": "ACME", "sic": "3571", "sector_category": "GENERAL_CORPORATE"}
    res = compute_reverse_dcf(
        company=company,
        fy_index=fy_idx,
        ttm_index=ttm,
        sorted_years=years,
        dgs10_pct=4.5,
        dgs10_date="2026-12-30",
        market_cap=400.0,
        raw_beta=1.0,
        request=ReverseDCFRequest(deduct_sbc=True),
    )
    assert res.status == "OK"
    assert res.implied_5y_revenue_cagr.value is not None
    assert res.historical_5y_revenue_cagr.value == pytest.approx((100.0 / 60.0) ** 0.25 - 1.0, abs=1e-6)
    assert res.value_decomposition is not None
    assert res.value_decomposition.pvgo.value is not None

    # Plugging solved g back into _compute_dcf_ev must recover Current EV exactly
    ev_actual = res.value_decomposition.enterprise_value.value
    ev_check = _compute_dcf_ev(
        rev_0=100.0,
        g=res.implied_5y_revenue_cagr.value,
        target_margin=res.assumptions["target_margin"].value,
        tax_rate=res.assumptions["effective_tax_rate"].value,
        sales_to_capital=res.assumptions["sales_to_capital"].value,
        wacc=res.wacc_buildup.wacc.value,
        g_term=res.assumptions["terminal_growth"].value,
    )
    assert ev_check == pytest.approx(ev_actual, rel=1e-4)

    assert res.sensitivity_heatmap is not None
    assert len(res.sensitivity_heatmap.margin_axis) == 5
    assert len(res.sensitivity_heatmap.wacc_axis) == 5
    assert len(res.sensitivity_heatmap.cells) == 25


def test_reverse_dcf_sbc_toggle_lowers_hurdle_without_double_counting():
    fy_idx, ttm, years = _fixture(margin=0.25, sbc=6.0)
    company = {"cik": "0000000001", "ticker": "ACME", "name": "ACME", "sic": "7372", "sector_category": "GENERAL_CORPORATE"}

    gaap_view = compute_reverse_dcf(
        company, fy_idx, ttm, years, 4.5, "2026-12-30", 500.0, 1.0, ReverseDCFRequest(deduct_sbc=True)
    )
    nongaap_view = compute_reverse_dcf(
        company, fy_idx, ttm, years, 4.5, "2026-12-30", 500.0, 1.0, ReverseDCFRequest(deduct_sbc=False)
    )
    # GAAP view uses 25% margin directly (NOT 25% - 6%!)
    assert gaap_view.assumptions["target_margin"].value == pytest.approx(0.25)
    # Non-GAAP view adds SBC/Rev (+6%) -> 31% margin, lowering the implied growth hurdle
    assert nongaap_view.assumptions["target_margin"].value == pytest.approx(0.31)
    assert nongaap_view.implied_5y_revenue_cagr.value < gaap_view.implied_5y_revenue_cagr.value


def test_reverse_dcf_negative_margin_handles_gracefully():
    fy_idx, ttm, years = _fixture(margin=-0.05, sbc=2.0)
    company = {"cik": "0000000001", "ticker": "LOSS", "name": "LOSS", "sic": "3721", "sector_category": "GENERAL_CORPORATE"}
    res = compute_reverse_dcf(company, fy_idx, ttm, years, 4.5, "2026-12-30", 200.0, 1.3)
    assert res.status == "NOT_MEANINGFUL"
    assert res.implied_5y_revenue_cagr.value is None
    assert res.diagnostic_note is not None


def test_reverse_dcf_bank_guardrail():
    fy_idx, ttm, years = _fixture()
    jpm = {"cik": "0000019617", "ticker": "JPM", "name": "JPM", "sic": "6021", "sector_category": "BANK_FINANCIAL"}
    res = compute_reverse_dcf(jpm, fy_idx, ttm, years, 4.5, "2026-12-30", 600_000_000_000.0, 1.0)
    assert res.status == "DISABLED_BY_GUARDRAIL"
    assert res.implied_5y_revenue_cagr.value is None
    assert res.sensitivity_heatmap is None


def test_reverse_dcf_10y_horizon_and_terminal_reinvestment_cap():
    fy_idx, ttm, years = _fixture(margin=0.25, sbc=4.0)
    company = {"cik": "0000000001", "ticker": "ACME", "name": "ACME", "sic": "3571", "sector_category": "GENERAL_CORPORATE"}

    r5 = compute_reverse_dcf(
        company, fy_idx, ttm, years, 4.5, "2026-12-30", 600.0, 1.0, ReverseDCFRequest(forecast_years=5)
    )
    r10 = compute_reverse_dcf(
        company, fy_idx, ttm, years, 4.5, "2026-12-30", 600.0, 1.0, ReverseDCFRequest(forecast_years=10)
    )
    assert r5.forecast_years == 5 and r10.forecast_years == 10
    assert r5.implied_5y_revenue_cagr.value is not None and r10.implied_5y_revenue_cagr.value is not None
    # Compounding over 10Y requires a lower annual CAGR than 5Y for the same EV > steady-state EV
    assert r10.implied_5y_revenue_cagr.value < r5.implied_5y_revenue_cagr.value
    # Exact roundtrip for 10Y solver
    ev_actual = r10.value_decomposition.enterprise_value.value
    ev_check = _compute_dcf_ev(
        rev_0=100.0,
        g=r10.implied_5y_revenue_cagr.value,
        target_margin=r10.assumptions["target_margin"].value,
        tax_rate=r10.assumptions["effective_tax_rate"].value,
        sales_to_capital=r10.assumptions["sales_to_capital"].value,
        wacc=r10.wacc_buildup.wacc.value,
        g_term=r10.assumptions["terminal_growth"].value,
        forecast_years=10,
    )
    assert ev_check == pytest.approx(ev_actual, rel=1e-4)

    # Low sales_to_capital cap check: terminal reinvestment must never exceed 90% of positive NOPAT_{N+1}
    r_low_stc = compute_reverse_dcf(
        company, fy_idx, ttm, years, 4.5, "2026-12-30", 400.0, 1.0, ReverseDCFRequest(sales_to_capital=0.10)
    )
    assert r_low_stc.terminal_reinvestment_rate is not None
    assert r_low_stc.terminal_reinvestment_rate <= 0.90


def test_reverse_dcf_explicit_target_margin_not_double_added_when_deduct_sbc_false():
    fy_idx, ttm, years = _fixture(margin=0.25, sbc=6.0)
    company = {"cik": "0000000001", "ticker": "ACME", "name": "ACME", "sic": "7372", "sector_category": "GENERAL_CORPORATE"}

    res = compute_reverse_dcf(
        company,
        fy_idx,
        ttm,
        years,
        4.5,
        "2026-12-30",
        500.0,
        1.0,
        ReverseDCFRequest(target_margin=0.30, deduct_sbc=False, forecast_years=10),
    )
    # Explicit user slider override (0.30) must be used directly — NOT 0.30 + 0.06 = 0.36
    assert res.assumptions["target_margin"].value == pytest.approx(0.30)
    assert "10Y CAGR" in res.implied_vs_historical_spread.formula
