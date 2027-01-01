"""Unit tests for Cross-Border IFRS (20-F), IAS 21 FX translation, ADR market cap, CRP WACC, and SQLite migration."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from app.analytics.capital_alloc import compute_capital_allocation
from app.db.database import init_db
from app.db.repository import FinancialRepository
from app.ingestion.fx_client import FXRateProvider
from app.ingestion.market_client import get_market_snapshot
from app.normalization.ifrs_parser import has_ifrs_annual_facts, parse_ifrs_company_facts


def _tw_fx_provider() -> FXRateProvider:
    obs = [
        {"observation_date": "2023-06-30", "value": 30.0},
        {"observation_date": "2023-12-29", "value": 31.0},
        {"observation_date": "2024-06-28", "value": 32.0},
        {"observation_date": "2024-12-30", "value": 33.0},
    ]
    return FXRateProvider("TWD", obs, "FRED DEXTAUS")


def _annual_20f_item(
    val: float,
    fy: int,
    *,
    instant: bool = False,
    filed: str = "2025-04-17",
    accn: str = "0001628280-25-018123",
    form: str = "20-F",
) -> dict:
    item = {
        "end": f"{fy}-12-31",
        "val": val,
        "form": form,
        "filed": filed,
        "accn": accn,
    }
    if not instant:
        item["start"] = f"{fy}-01-01"
    return item


def test_fx_rate_provider_avg_and_period_end():
    fx = _tw_fx_provider()
    avg_2024, desc_2024 = fx.get_fy_avg_fx(2024)
    assert avg_2024 == pytest.approx(32.5)
    assert "FY2024 avg" in desc_2024
    assert "FRED DEXTAUS" in desc_2024

    # Exact holiday fallback: 2024-12-31 falls back to 2024-12-30 spot rate (33.0)
    spot_2024, spot_desc = fx.get_period_end_fx("2024-12-31")
    assert spot_2024 == pytest.approx(33.0)
    assert "2024-12-30" in spot_desc

    # Nearest-year fallback when future year is missing
    fb_2025, fb_desc = fx.get_fy_avg_fx(2025)
    assert fb_2025 > 0
    assert "nearest fallback" in fb_desc


def test_has_ifrs_annual_facts_routing():
    ifrs_only = {"facts": {"ifrs-full": {"Revenue": {"units": {"TWD": []}}}, "us-gaap": {}}}
    assert has_ifrs_annual_facts(ifrs_only) is True

    gaap_present = {
        "facts": {
            "ifrs-full": {"Revenue": {"units": {"TWD": []}}},
            "us-gaap": {"Assets": {"units": {"USD": []}}},
        }
    }
    assert has_ifrs_annual_facts(gaap_present) is False

    neither = {"facts": {"ifrs-full": {}, "us-gaap": {}}}
    assert has_ifrs_annual_facts(neither) is False


def test_parse_ifrs_ias21_fx_ttm_and_debt_no_double_count():
    fx = _tw_fx_provider()  # FY2024 avg = 32.5, FY2024 spot (2024-12-30) = 33.0
    company_facts = {
        "facts": {
            "ifrs-full": {
                "Revenue": {
                    "units": {"TWD": [_annual_20f_item(325_000_000_000.0, 2024)]}
                },
                "CostOfSales": {
                    "units": {"TWD": [_annual_20f_item(130_000_000_000.0, 2024)]}
                },
                "GeneralAndAdministrativeExpense": {
                    "units": {"TWD": [_annual_20f_item(19_500_000_000.0, 2024)]}
                },
                "SalesAndMarketingExpense": {
                    "units": {"TWD": [_annual_20f_item(13_000_000_000.0, 2024)]}
                },
                "AdjustedWeightedAverageShares": {
                    "units": {"shares": [_annual_20f_item(25_000_000_000.0, 2024)]}
                },
                "Assets": {
                    "units": {"TWD": [_annual_20f_item(660_000_000_000.0, 2024, instant=True)]}
                },
                # CurrentPortionOfLongtermBorrowings ALREADY subsumes current bonds on TSM/UMC
                "CurrentPortionOfLongtermBorrowings": {
                    "units": {"TWD": [_annual_20f_item(66_000_000_000.0, 2024, instant=True)]}
                },
                "CurrentBondsIssuedAndCurrentPortionOfNoncurrentBondsIssued": {
                    "units": {"TWD": [_annual_20f_item(50_000_000_000.0, 2024, instant=True)]}
                },
                "NoncurrentPortionOfNoncurrentBondsIssued": {
                    "units": {"TWD": [_annual_20f_item(99_000_000_000.0, 2024, instant=True)]}
                },
                "LongtermBorrowings": {
                    "units": {"TWD": [_annual_20f_item(33_000_000_000.0, 2024, instant=True)]}
                },
            }
        }
    }

    facts, fye = parse_ifrs_company_facts(
        company_facts_json=company_facts,
        cik="1046179",
        fx_provider=fx,
        reporting_currency="TWD",
        fiscal_year_end_mmdd="1231",
    )
    assert fye == "1231"
    by_key = {(f.canonical_metric, f.fiscal_year, f.fiscal_period): f for f in facts}

    # Flow item translated using FY avg FX = 32.5
    rev_fy = by_key[("revenue", 2024, "FY")]
    assert rev_fy.unit == "USD"
    assert rev_fy.value == pytest.approx(325_000_000_000.0 / 32.5)
    assert "IAS 21 FX translation" in (rev_fy.formula_note or "")
    assert "FRED DEXTAUS" in (rev_fy.formula_note or "")

    # Derived gross profit = revenue - cost_of_revenue
    gp_fy = by_key[("gross_profit", 2024, "FY")]
    assert gp_fy.value == pytest.approx(195_000_000_000.0 / 32.5)

    # Composite SG&A = G&A + Sales & Marketing
    sga_fy = by_key[("sga_expense", 2024, "FY")]
    assert sga_fy.value == pytest.approx(32_500_000_000.0 / 32.5)
    assert sga_fy.derivation_method == "derived_ifrs_sum_components"

    # Balance sheet instant item translated using period-end spot FX = 33.0
    assets_fy = by_key[("total_assets", 2024, "FY")]
    assert assets_fy.value == pytest.approx(660_000_000_000.0 / 33.0)
    assert "spot 33.00 TWD/USD" in (assets_fy.formula_note or "")

    # CurrentBonds MUST NOT be double-counted on top of CurrentPortionOfLongtermBorrowings
    st_debt = by_key[("short_term_debt", 2024, "FY")]
    assert st_debt.value == pytest.approx(66_000_000_000.0 / 33.0)
    assert "CurrentBonds" not in (st_debt.raw_xbrl_tag or "")

    # Long-term debt sums noncurrent bonds + longterm borrowings
    lt_debt = by_key[("long_term_debt", 2024, "FY")]
    assert lt_debt.value == pytest.approx(132_000_000_000.0 / 33.0)

    # Ordinary shares NOT FX-translated
    shares_fy = by_key[("diluted_shares", 2024, "FY")]
    assert shares_fy.unit == "shares"
    assert shares_fy.value == pytest.approx(25_000_000_000.0)

    # TTM mirrors latest FY cleanly
    rev_ttm = by_key[("revenue", 2024, "TTM")]
    assert rev_ttm.derivation_method == "ttm_equals_latest_fy"
    assert rev_ttm.value == pytest.approx(rev_fy.value)
    assert by_key[("total_assets", 2024, "TTM")].derivation_method == "latest_snapshot"
    assert by_key[("diluted_shares", 2024, "TTM")].derivation_method == "latest_weighted_avg_shares"


def test_adr_market_cap_scaling(tmp_path: Path):
    db_path = tmp_path / "adr_test.db"
    repo = FinancialRepository(db_path)

    repo.upsert_company(
        {
            "cik": "0001046179",
            "ticker": "TSM",
            "name": "TSMC",
            "sic": "3674",
            "sic_description": "Semiconductors",
            "sector_category": "GENERAL_CORPORATE",
            "fiscal_year_end_mmdd": "1231",
            "last_synced_at": "2026-12-30T00:00:00+00:00",
            "country": "TW",
            "accounting_standard": "IFRS",
            "reporting_currency": "TWD",
            "adr_ratio": 5.0,
        }
    )
    repo.upsert_financial_facts(
        [
            {
                "cik": "0001046179",
                "canonical_metric": "diluted_shares",
                "fiscal_year": 2024,
                "fiscal_period": "TTM",
                "period_start": "2024-01-01",
                "period_end": "2024-12-31",
                "value": 25_000_000_000.0,
                "unit": "shares",
                "raw_xbrl_tag": "ifrs-full:AdjustedWeightedAverageShares",
                "accession_number": "0001628280-25-018123",
                "filing_date": "2025-04-17",
                "form_type": "20-F",
                "derivation_method": "latest_weighted_avg_shares",
                "formula_note": None,
            }
        ]
    )

    repo.upsert_company(
        {
            "cik": "0001045810",
            "ticker": "NVDA",
            "name": "NVIDIA",
            "sic": "3674",
            "sic_description": "Semiconductors",
            "sector_category": "GENERAL_CORPORATE",
            "fiscal_year_end_mmdd": "0128",
            "last_synced_at": "2026-12-30T00:00:00+00:00",
        }
    )
    repo.upsert_financial_facts(
        [
            {
                "cik": "0001045810",
                "canonical_metric": "diluted_shares",
                "fiscal_year": 2025,
                "fiscal_period": "TTM",
                "period_start": "2024-01-29",
                "period_end": "2025-01-26",
                "value": 25_000_000_000.0,
                "unit": "shares",
                "raw_xbrl_tag": "us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding",
                "accession_number": "0001045810-25-000023",
                "filing_date": "2025-02-26",
                "form_type": "10-K",
                "derivation_method": "latest_weighted_avg_shares",
                "formula_note": None,
            }
        ]
    )

    with (
        patch("app.ingestion.market_client._fetch_chart_5y", return_value=(200.0, {})),
        patch("app.ingestion.market_client._get_gspc_monthly", return_value={}),
    ):
        tsm_snap = get_market_snapshot("TSM", repo, force_refresh=True)
        nvda_snap = get_market_snapshot("NVDA", repo, force_refresh=True)

    # TSM: 25B ordinary shares / 5.0 ADR ratio = 5B ADRs * $200 = $1.0T
    assert tsm_snap["market_cap"] == pytest.approx(1_000_000_000_000.0)
    assert "adr_shares_5to1" in tsm_snap["source"]
    # NVDA (US, adr_ratio=1.0): 25B shares * $200 = $5.0T
    assert nvda_snap["market_cap"] == pytest.approx(5_000_000_000_000.0)
    assert nvda_snap["source"] == "yahoo_chart_5y_plus_sec_shares"


def _simple_roic_fixture(fy: int = 2024) -> tuple[dict, dict, list[int]]:
    def _r(metric: str, val: float) -> dict:
        return {
            "cik": "0000000001",
            "canonical_metric": metric,
            "fiscal_year": fy,
            "fiscal_period": "FY",
            "period_start": f"{fy}-01-01",
            "period_end": f"{fy}-12-31",
            "value": val,
            "unit": "USD",
            "raw_xbrl_tag": f"test:{metric}",
            "accession_number": "0000000001-25-000001",
            "filing_date": f"{fy + 1}-04-01",
            "form_type": "20-F",
            "derivation_method": "direct_ifrs_20f",
            "formula_note": None,
        }

    row_map = {
        "revenue": _r("revenue", 100_000_000_000.0),
        "operating_income": _r("operating_income", 40_000_000_000.0),
        "interest_expense": _r("interest_expense", 2_000_000_000.0),
        "pretax_income": _r("pretax_income", 38_000_000_000.0),
        "income_tax_expense": _r("income_tax_expense", 7_600_000_000.0),
        "cash_and_equivalents": _r("cash_and_equivalents", 20_000_000_000.0),
        "long_term_debt": _r("long_term_debt", 50_000_000_000.0),
        "stockholders_equity": _r("stockholders_equity", 150_000_000_000.0),
    }
    return {fy: row_map}, dict(row_map), [fy]


def test_damodaran_crp_wacc_tw_vs_us():
    fy_idx, ttm_idx, years = _simple_roic_fixture()
    us_comp = {"cik": "0000000001", "ticker": "USA", "name": "US Co", "sic": "3674", "sector_category": "GENERAL_CORPORATE", "country": "US"}
    tw_comp = {"cik": "0000000001", "ticker": "TWC", "name": "TW Co", "sic": "3674", "sector_category": "GENERAL_CORPORATE", "country": "TW"}

    us_res = compute_capital_allocation(
        company=us_comp, fy_index=fy_idx, ttm_index=ttm_idx, sorted_years=years,
        dgs10_pct=4.5, dgs10_date="2026-12-30", market_cap=450_000_000_000.0, raw_beta=1.2, erp=0.046,
    )
    tw_res = compute_capital_allocation(
        company=tw_comp, fy_index=fy_idx, ttm_index=ttm_idx, sorted_years=years,
        dgs10_pct=4.5, dgs10_date="2026-12-30", market_cap=450_000_000_000.0, raw_beta=1.2, erp=0.046,
    )

    us_w, tw_w = us_res.wacc_buildup, tw_res.wacc_buildup
    assert us_w is not None and tw_w is not None

    # US unchanged: CRP=0, CDS=0, statutory tax=21%
    assert us_w.country_default_spread == 0.0
    assert us_w.country_risk_premium is not None and us_w.country_risk_premium.value == 0.0
    assert us_w.statutory_tax_rate.value == pytest.approx(0.21)
    assert us_w.cost_of_equity.value == pytest.approx(0.045 + 1.2 * 0.046)
    assert us_w.cost_of_debt_pretax.value == pytest.approx(0.045 + 0.0059)
    assert us_w.cost_of_debt_aftertax.value == pytest.approx((0.045 + 0.0059) * 0.79)
    assert us_w.wacc.value == pytest.approx(0.9 * (0.045 + 1.2 * 0.046) + 0.1 * ((0.045 + 0.0059) * 0.79))

    # TW adds CRP (+0.86%) to Ke, CDS (+0.63%) to Kd_pretax, statutory tax=20%
    assert tw_w.country_default_spread == pytest.approx(0.0063)
    assert tw_w.country_risk_premium is not None and tw_w.country_risk_premium.value == pytest.approx(0.0086)
    assert tw_w.statutory_tax_rate.value == pytest.approx(0.20)
    assert tw_w.cost_of_equity.value == pytest.approx(0.045 + 1.2 * 0.046 + 0.0086)
    assert tw_w.cost_of_debt_pretax.value == pytest.approx(0.045 + 0.0063 + 0.0059)
    assert tw_w.cost_of_debt_aftertax.value == pytest.approx((0.045 + 0.0063 + 0.0059) * 0.80)
    assert tw_w.wacc.value == pytest.approx(
        0.9 * (0.045 + 1.2 * 0.046 + 0.0086) + 0.1 * ((0.045 + 0.0063 + 0.0059) * 0.80)
    )
    assert tw_w.wacc.value > us_w.wacc.value


def test_sqlite_companies_legacy_migration_preserves_rows(tmp_path: Path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE companies (
            cik TEXT PRIMARY KEY,
            ticker TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            sic TEXT,
            sic_description TEXT,
            sector_category TEXT NOT NULL,
            fiscal_year_end_mmdd TEXT,
            last_synced_at TEXT
        )
        """
    )
    conn.execute(
        """
        INSERT INTO companies (cik, ticker, name, sic, sic_description, sector_category, fiscal_year_end_mmdd, last_synced_at)
        VALUES ('0000320193', 'AAPL', 'Apple Inc.', '3571', 'Electronic Computers', 'GENERAL_CORPORATE', '0930', '2026-12-01T00:00:00+00:00')
        """
    )
    conn.commit()
    conn.close()

    # Running init_db migrates in place without dropping Apple
    init_db(db_path)
    repo = FinancialRepository(db_path)
    aapl = repo.get_company_by_ticker("AAPL")
    assert aapl is not None
    assert aapl["name"] == "Apple Inc."
    assert aapl["country"] == "US"
    assert aapl["accounting_standard"] == "US-GAAP"
    assert aapl["reporting_currency"] == "USD"
    assert aapl["adr_ratio"] == pytest.approx(1.0)
