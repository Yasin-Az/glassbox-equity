"""Unit tests for SIC sector classification and model eligibility guardrails."""

from __future__ import annotations

import pytest

from app.normalization.sector_guardrails import classify_sic, evaluate_model_eligibility


@pytest.mark.parametrize(
    ("sic", "expected"),
    [
        ("6021", "BANK_FINANCIAL"),  # National Commercial Banks (e.g. JPM)
        ("6211", "BANK_FINANCIAL"),  # Security Brokers & Dealers
        ("6000", "BANK_FINANCIAL"),  # Lower boundary
        ("6299", "BANK_FINANCIAL"),  # Upper boundary
        ("6700", "BANK_FINANCIAL"),  # Holding Offices boundary
        ("6797", "BANK_FINANCIAL"),  # Upper boundary before REIT 6798
        ("6311", "INSURANCE"),       # Life Insurance
        ("6331", "INSURANCE"),       # Fire, Marine & Casualty Insurance
        ("6411", "INSURANCE"),       # Insurance Agents
        ("6798", "REIT"),            # REIT
        ("6500", "REIT"),            # Real Estate
        ("6553", "REIT"),            # Real Estate boundary
        ("4911", "UTILITY"),         # Electric Services
        ("4924", "UTILITY"),         # Natural Gas Distribution
        ("4999", "UTILITY"),         # Utility upper boundary
        ("3571", "GENERAL_CORPORATE"),  # AAPL
        ("7372", "GENERAL_CORPORATE"),  # MSFT
        ("5331", "GENERAL_CORPORATE"),  # WMT
        ("3711", "GENERAL_CORPORATE"),  # TSLA
        (None, "GENERAL_CORPORATE"),
        ("", "GENERAL_CORPORATE"),
    ],
)
def test_classify_sic(sic: str | None, expected: str):
    assert classify_sic(sic) == expected


def test_bank_financial_guardrails():
    elig = evaluate_model_eligibility("BANK_FINANCIAL", sic="6021")
    assert elig["altman_z_score"].enabled is False
    assert elig["beneish_m_score"].enabled is False
    assert elig["standard_roic_wacc"].enabled is False
    assert elig["reverse_dcf_fcff"].enabled is False
    assert elig["cash_conversion_bridge"].enabled is True
    assert elig["cash_conversion_bridge"].reason is not None


def test_insurance_guardrails():
    elig = evaluate_model_eligibility("INSURANCE", sic="6331")
    assert elig["altman_z_score"].enabled is False
    assert elig["beneish_m_score"].enabled is False
    assert elig["standard_roic_wacc"].enabled is False
    assert elig["reverse_dcf_fcff"].enabled is False
    assert elig["cash_conversion_bridge"].enabled is True
    assert elig["cash_conversion_bridge"].reason is not None


def test_reit_and_utility_guardrails():
    reit = evaluate_model_eligibility("REIT", sic="6798")
    assert reit["altman_z_score"].enabled is False
    assert reit["standard_roic_wacc"].enabled is True
    assert reit["reverse_dcf_fcff"].enabled is True

    util = evaluate_model_eligibility("UTILITY", sic="4911")
    assert util["altman_z_score"].enabled is False
    assert util["beneish_m_score"].enabled is True
    assert util["standard_roic_wacc"].enabled is True
    assert util["reverse_dcf_fcff"].enabled is True


def test_general_corporate_all_enabled():
    corp = evaluate_model_eligibility("GENERAL_CORPORATE", sic="3571")
    assert all(m.enabled for m in corp.values())
    assert all(m.reason is None for m in corp.values())
