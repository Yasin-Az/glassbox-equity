"""Unit tests for Pillar 1 forensics engine (hand-verified fixtures + guardrails)."""

from __future__ import annotations

import pytest

from app.analytics.forensics import compute_forensics


def _row(metric: str, fy: int, val: float | None, note: str | None = None) -> dict:
    return {
        "cik": "0000000001",
        "canonical_metric": metric,
        "fiscal_year": fy,
        "fiscal_period": "FY",
        "period_start": f"{fy}-01-01",
        "period_end": f"{fy}-12-31",
        "value": val,
        "unit": "shares" if metric == "diluted_shares" else "USD",
        "raw_xbrl_tag": f"us-gaap:{metric}",
        "accession_number": "0000000001-25-000001",
        "filing_date": f"{fy + 1}-02-15",
        "form_type": "10-K",
        "derivation_method": "direct_xbrl",
        "formula_note": note,
    }


def _corporate_company(ticker: str = "ACME", sector: str = "GENERAL_CORPORATE", sic: str = "3571") -> dict:
    return {"cik": "0000000001", "ticker": ticker, "name": f"{ticker} Corp", "sic": sic, "sector_category": sector}


def _healthy_two_year_fixture(split_warning: bool = False, negative_equity: bool = False, missing_sga: bool = False):
    split_note = "split_adjustment_warning: YoY ratio 3.00x" if split_warning else None
    y1 = {
        "revenue": _row("revenue", 2023, 100.0),
        "gross_profit": _row("gross_profit", 2023, 40.0),
        "operating_income": _row("operating_income", 2023, 20.0),
        "pretax_income": _row("pretax_income", 2023, 18.0),
        "income_tax_expense": _row("income_tax_expense", 2023, 3.0),
        "net_income": _row("net_income", 2023, 15.0),
        "operating_cash_flow": _row("operating_cash_flow", 2023, 20.0),
        "depreciation_and_amortization": _row("depreciation_and_amortization", 2023, 5.0),
        "stock_based_compensation": _row("stock_based_compensation", 2023, 2.0),
        "capex": _row("capex", 2023, 6.0),
        "accounts_receivable": _row("accounts_receivable", 2023, 10.0),
        "current_assets": _row("current_assets", 2023, 50.0),
        "ppe_net": _row("ppe_net", 2023, 40.0),
        "total_assets": _row("total_assets", 2023, 100.0),
        "current_liabilities": _row("current_liabilities", 2023, 25.0),
        "long_term_debt": _row("long_term_debt", 2023, 20.0),
        "total_liabilities": _row("total_liabilities", 2023, 45.0),
        "retained_earnings": _row("retained_earnings", 2023, 30.0),
        "stockholders_equity": _row("stockholders_equity", 2023, -10.0 if negative_equity else 55.0),
        "diluted_shares": _row("diluted_shares", 2023, 10.0),
    }
    y2 = {
        "revenue": _row("revenue", 2024, 120.0),
        "gross_profit": _row("gross_profit", 2024, 54.0),  # GM 45% > 40%
        "operating_income": _row("operating_income", 2024, 24.0),
        "pretax_income": _row("pretax_income", 2024, 22.0),
        "income_tax_expense": _row("income_tax_expense", 2024, 4.0),
        "net_income": _row("net_income", 2024, 18.0),
        "operating_cash_flow": _row("operating_cash_flow", 2024, 28.0),
        "depreciation_and_amortization": _row("depreciation_and_amortization", 2024, 6.0),
        "stock_based_compensation": _row("stock_based_compensation", 2024, 3.0),
        "capex": _row("capex", 2024, 8.0),
        "accounts_receivable": _row("accounts_receivable", 2024, 12.0),
        "current_assets": _row("current_assets", 2024, 66.0),
        "ppe_net": _row("ppe_net", 2024, 44.0),
        "total_assets": _row("total_assets", 2024, 115.0),
        "current_liabilities": _row("current_liabilities", 2024, 22.0),
        "long_term_debt": _row("long_term_debt", 2024, 15.0),
        "total_liabilities": _row("total_liabilities", 2024, 40.0),
        "retained_earnings": _row("retained_earnings", 2024, 42.0),
        "stockholders_equity": _row("stockholders_equity", 2024, -15.0 if negative_equity else 75.0),
        "diluted_shares": _row("diluted_shares", 2024, 30.0 if split_warning else 9.5, note=split_note),
    }
    if not missing_sga:
        y1["sga_expense"] = _row("sga_expense", 2023, 15.0)
        y2["sga_expense"] = _row("sga_expense", 2024, 18.0)
    return {2023: y1, 2024: y2}, [2023, 2024]


def test_cash_conversion_bridge_and_sbc_toggle():
    fy_idx, years = _healthy_two_year_fixture()
    res_no = compute_forensics(_corporate_company(), fy_idx, years, market_cap=200.0, deduct_sbc=False)
    res_yes = compute_forensics(_corporate_company(), fy_idx, years, market_cap=200.0, deduct_sbc=True)

    # Standard FCF = OCF 28 - CapEx 8 = 20; FCF ex-SBC = 20 - 3 = 17
    assert res_no.cash_conversion_bridge is not None
    assert res_no.cash_conversion_bridge.standard_fcf.value == pytest.approx(20.0)
    assert res_no.cash_conversion_bridge.fcf_ex_sbc.value == pytest.approx(17.0)
    assert res_no.cash_conversion_bridge.fcf_margin.value == pytest.approx(20.0 / 120.0)
    assert res_no.cash_conversion_bridge.fcf_margin_ex_sbc.value == pytest.approx(17.0 / 120.0)
    assert len(res_no.cash_conversion_bridge.steps) == 7
    assert len(res_yes.cash_conversion_bridge.steps) == 9
    assert res_yes.cash_conversion_bridge.steps[-1].key == "fcf_ex_sbc"
    assert res_yes.cash_conversion_bridge.steps[-1].value == pytest.approx(17.0)


def test_sloan_accruals_ratio():
    fy_idx, years = _healthy_two_year_fixture()
    res = compute_forensics(_corporate_company(), fy_idx, years, market_cap=200.0)
    # (NI 18 - OCF 28) / Avg TA ((100 + 115)/2 = 107.5) = -10 / 107.5
    assert res.sloan_accruals.value == pytest.approx(-10.0 / 107.5)


def test_beneish_exact_formula_and_missing_sga_incomplete():
    fy_idx, years = _healthy_two_year_fixture()
    res = compute_forensics(_corporate_company(), fy_idx, years, market_cap=200.0)
    assert res.beneish is not None
    assert res.beneish.m_score.value is not None

    # Hand-calculated components:
    dsri = (12 / 120) / (10 / 100)  # 1.0
    gmi = (40 / 100) / (54 / 120)
    aqi = (1 - (66 + 44) / 115) / (1 - (50 + 40) / 100)
    sgi = 120 / 100
    depi = (5 / (5 + 40)) / (6 / (6 + 44))
    sgai = (18 / 120) / (15 / 100)  # 1.0
    lvgi = ((15 + 22) / 115) / ((20 + 25) / 100)
    tata = (18 - 28) / 115  # Beneish (1999): (NI - OCF) / TA
    expected_m = (
        -4.84 + 0.92 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi
        + 0.115 * depi - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi
    )
    assert res.beneish.m_score.value == pytest.approx(expected_m, abs=1e-6)
    tata_comp = next(c for c in res.beneish.components if c.key == "TATA")
    assert tata_comp.inputs[0].label == "NI (t)"
    assert "Net Income" in tata_comp.formula

    # Missing SGA must mark INCOMPLETE rather than silently defaulting to 0
    fy_idx_miss, years_miss = _healthy_two_year_fixture(missing_sga=True)
    res_miss = compute_forensics(_corporate_company(), fy_idx_miss, years_miss, market_cap=200.0)
    assert res_miss.beneish is not None
    assert res_miss.beneish.status == "INCOMPLETE"
    assert res_miss.beneish.m_score.value is None
    assert "SGAI" in res_miss.beneish.missing_components


def test_piotroski_perfect_9_and_split_warning_guard():
    fy_idx, years = _healthy_two_year_fixture()
    res = compute_forensics(_corporate_company(), fy_idx, years, market_cap=200.0)
    assert res.piotroski.score.value == 9.0
    assert res.piotroski.evaluated_signals == 9

    fy_idx_split, years_split = _healthy_two_year_fixture(split_warning=True)
    res_split = compute_forensics(_corporate_company(), fy_idx_split, years_split, market_cap=200.0)
    dil = next(s for s in res_split.piotroski.signals if s.key == "no_dilution")
    assert dil.status == "WARNING_SPLIT_UNADJUSTED"
    assert dil.passed is None
    assert res_split.piotroski.evaluated_signals == 8
    assert res_split.piotroski.score.value == 8.0


def test_altman_z_exact_formula():
    fy_idx, years = _healthy_two_year_fixture()
    res = compute_forensics(_corporate_company(sic="3571"), fy_idx, years, market_cap=200.0)
    # Manufacturing SIC 3571 -> Original Altman Z (1968)
    expected_z = 1.2 * (44 / 115) + 1.4 * (42 / 115) + 3.3 * (24 / 115) + 0.6 * (200 / 40) + 1.0 * (120 / 115)
    assert res.altman_z.z_score.value == pytest.approx(expected_z, abs=1e-6)
    assert res.altman_z.z_score.label == "Altman Z-Score (Manufacturing)"
    assert res.altman_z.status == "SAFE"

    # Non-manufacturing SIC 7372 (software) -> Altman Z'' (omits X5)
    res_z2 = compute_forensics(_corporate_company(sic="7372"), fy_idx, years, market_cap=200.0)
    expected_z2 = 6.56 * (44 / 115) + 3.26 * (42 / 115) + 6.72 * (24 / 115) + 1.05 * (75 / 40)
    assert res_z2.altman_z.z_score.value == pytest.approx(expected_z2, abs=1e-6)
    assert res_z2.altman_z.z_score.label == "Altman Z''-Score (Non-Manufacturing)"
    assert len(res_z2.altman_z.components) == 4
    assert res_z2.altman_z.status == "SAFE"


def test_dupont_negative_equity_guardrail():
    fy_idx, years = _healthy_two_year_fixture(negative_equity=True)
    res = compute_forensics(_corporate_company(), fy_idx, years, market_cap=200.0)
    latest_dp = res.dupont_5y[-1]
    assert latest_dp.status == "NOT_MEANINGFUL"
    assert latest_dp.roe.value is None
    assert latest_dp.financial_leverage.value is None
    assert latest_dp.not_meaningful_reason is not None
    # Non-equity drivers remain available
    assert latest_dp.operating_margin.value == pytest.approx(24.0 / 120.0)


def test_bank_sector_guardrails_disable_invalid_models():
    fy_idx, years = _healthy_two_year_fixture()
    jpm = _corporate_company(ticker="JPM", sector="BANK_FINANCIAL", sic="6021")
    res = compute_forensics(jpm, fy_idx, years, market_cap=500.0)
    assert res.beneish is not None and res.beneish.status == "DISABLED_BY_GUARDRAIL"
    assert res.beneish.m_score.value is None
    assert res.altman_z.status == "DISABLED_BY_GUARDRAIL"
    assert res.altman_z.z_score.value is None
    assert res.cash_conversion_bridge is not None
    assert res.cash_conversion_bridge.guardrail_note is not None
