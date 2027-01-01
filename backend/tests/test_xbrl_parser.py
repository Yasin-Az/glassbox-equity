"""Unit tests for XBRL parser, provenance, repository roundtrip, and FRED CPI YoY."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from app.db.repository import FinancialRepository
from app.ingestion.fred_client import compute_cpi_yoy_series
from app.ingestion.sec_client import build_archive_url
from app.normalization.taxonomy_map import CANONICAL_METRICS
from app.normalization.xbrl_parser import (
    classify_duration_bucket,
    infer_fiscal_year_and_quarter,
    parse_company_facts,
)


def _flow(
    start: str,
    end: str,
    val: float,
    filed: str,
    form: str = "10-K",
    accn: str = "0000000001-25-000001",
) -> dict[str, object]:
    return {"start": start, "end": end, "val": val, "filed": filed, "form": form, "accn": accn}


def _instant(
    end: str,
    val: float,
    filed: str,
    form: str = "10-K",
    accn: str = "0000000001-25-000001",
) -> dict[str, object]:
    return {"end": end, "val": val, "filed": filed, "form": form, "accn": accn}


def _idx(facts, metric: str, fy: int, fp: str):
    for f in facts:
        if f.canonical_metric == metric and f.fiscal_year == fy and f.fiscal_period == fp:
            return f
    return None


def test_canonical_metric_count_matches_spec():
    assert len(CANONICAL_METRICS) == 33


def test_duration_bucketing_52_53_week():
    # 364 days (52-week FY) and 371 days (53-week FY)
    assert classify_duration_bucket(date(2024, 9, 29), date(2025, 9, 27)) == "FY"
    assert classify_duration_bucket(date(2022, 9, 25), date(2023, 9, 30)) == "FY"
    # Standalone quarter
    assert classify_duration_bucket(date(2025, 1, 1), date(2025, 3, 31)) == "Q"
    assert classify_duration_bucket(date(2024, 9, 29), date(2024, 12, 28)) == "Q"
    # 6M and 9M YTD
    assert classify_duration_bucket(date(2025, 1, 1), date(2025, 6, 30)) == "YTD_6M"
    assert classify_duration_bucket(date(2025, 1, 1), date(2025, 9, 30)) == "YTD_9M"
    # Instant
    assert classify_duration_bucket(None, date(2025, 9, 30)) == "INSTANT"
    # Out-of-range stub / multi-year
    assert classify_duration_bucket(date(2025, 1, 1), date(2025, 2, 1)) is None
    assert classify_duration_bucket(date(2023, 1, 1), date(2025, 1, 1)) is None


def test_infer_fiscal_year_52_53_week_spillover_into_january():
    # Calendar year-end company whose 52/53-week year ended Jan 2, 2025 -> still FY2024
    assert infer_fiscal_year_and_quarter(date(2025, 1, 2), "1231", "FY") == (2024, "FY")
    # Apple FYE 0927: Q1 ending Dec 28, 2024 belongs to FY2025
    assert infer_fiscal_year_and_quarter(date(2024, 12, 28), "0927", "Q") == (2025, "Q1")
    # Walmart FYE 0131: Q1 ending Apr 30, 2025 belongs to FY2026
    assert infer_fiscal_year_and_quarter(date(2025, 4, 30), "0131", "Q") == (2026, "Q1")


def test_restatement_resolution_keeps_latest_filed_and_accn_tiebreak():
    payload = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            _flow("2023-01-01", "2023-12-31", 100.0, "2024-02-15", "10-K", "0001-24-000001"),
                            _flow("2023-01-01", "2023-12-31", 105.0, "2025-02-15", "10-K", "0001-25-000001"),
                            # Same filed date, higher accession number wins tie-break
                            _flow("2023-01-01", "2023-12-31", 107.0, "2025-02-15", "10-K/A", "0001-25-000009"),
                        ]
                    }
                }
            }
        }
    }
    facts, _ = parse_company_facts(payload, cik="320193", fiscal_year_end_mmdd="1231")
    rev_2023 = _idx(facts, "revenue", 2023, "FY")
    assert rev_2023 is not None
    assert rev_2023.value == 107.0
    assert rev_2023.form_type == "10-K/A"
    assert rev_2023.accession_number == "0001-25-000009"


def test_ytd_quarter_and_q4_derivation():
    payload = {
        "facts": {
            "us-gaap": {
                "NetCashProvidedByUsedInOperatingActivities": {
                    "units": {
                        "USD": [
                            _flow("2024-01-01", "2024-03-31", 25.0, "2024-05-01", "10-Q", "0001-24-1"),
                            _flow("2024-01-01", "2024-06-30", 55.0, "2024-08-01", "10-Q", "0001-24-2"),
                            _flow("2024-01-01", "2024-09-30", 90.0, "2024-11-01", "10-Q", "0001-24-3"),
                            _flow("2024-01-01", "2024-12-31", 130.0, "2025-02-15", "10-K", "0001-25-1"),
                        ]
                    }
                }
            }
        }
    }
    facts, _ = parse_company_facts(payload, cik="0000000001", fiscal_year_end_mmdd="1231")
    q1 = _idx(facts, "operating_cash_flow", 2024, "Q1")
    q2 = _idx(facts, "operating_cash_flow", 2024, "Q2")
    q3 = _idx(facts, "operating_cash_flow", 2024, "Q3")
    q4 = _idx(facts, "operating_cash_flow", 2024, "Q4")

    assert q1 is not None and q1.value == 25.0 and q1.derivation_method == "direct_xbrl"
    assert q2 is not None and q2.value == 30.0 and q2.derivation_method == "derived_q_from_ytd"
    assert q3 is not None and q3.value == 35.0 and q3.derivation_method == "derived_q_from_ytd"
    assert q4 is not None and q4.value == 40.0 and q4.derivation_method == "derived_q4_fy_minus_9m"


def test_ttm_computation_flow_instant_and_shares():
    payload = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            _flow("2024-01-01", "2024-12-31", 400.0, "2025-02-15", "10-K", "a1"),
                            _flow("2024-01-01", "2024-06-30", 190.0, "2025-08-01", "10-Q", "a2"),
                            _flow("2025-01-01", "2025-06-30", 220.0, "2025-08-01", "10-Q", "a3"),
                        ]
                    }
                },
                "NetIncomeLoss": {
                    "units": {
                        "USD": [
                            _flow("2024-01-01", "2024-12-31", 80.0, "2025-02-15", "10-K", "b1"),
                        ]
                    }
                },
                "Assets": {
                    "units": {
                        "USD": [
                            _instant("2024-12-31", 500.0, "2025-02-15", "10-K", "c1"),
                            _instant("2025-06-30", 540.0, "2025-08-01", "10-Q", "c2"),
                        ]
                    }
                },
                "WeightedAverageNumberOfDilutedSharesOutstanding": {
                    "units": {
                        "shares": [
                            _flow("2024-01-01", "2024-12-31", 1000.0, "2025-02-15", "10-K", "s1"),
                            _flow("2025-04-01", "2025-06-30", 980.0, "2025-08-01", "10-Q", "s2"),
                        ]
                    }
                },
            }
        }
    }
    facts, _ = parse_company_facts(payload, cik="0000000001", fiscal_year_end_mmdd="1231")

    rev_ttm = _idx(facts, "revenue", 2025, "TTM")
    assert rev_ttm is not None
    # 400 + 220 - 190 = 430
    assert rev_ttm.value == 430.0
    assert rev_ttm.derivation_method == "derived_ttm_fy_plus_ytd_diff"

    ni_ttm = _idx(facts, "net_income", 2024, "TTM")
    assert ni_ttm is not None
    assert ni_ttm.value == 80.0
    assert ni_ttm.derivation_method == "ttm_equals_latest_fy"

    assets_ttm = _idx(facts, "total_assets", 2025, "TTM")
    assert assets_ttm is not None
    assert assets_ttm.value == 540.0
    assert assets_ttm.derivation_method == "latest_snapshot"

    shares_ttm = _idx(facts, "diluted_shares", 2025, "TTM")
    assert shares_ttm is not None
    assert shares_ttm.value == 980.0
    assert shares_ttm.derivation_method == "latest_weighted_avg_shares"


def test_sign_conventions_positive_outflows_and_preserved_tax_benefit():
    payload = {
        "facts": {
            "us-gaap": {
                "PaymentsToAcquirePropertyPlantAndEquipment": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", -50.0, "2025-02-15")]}
                },
                "PaymentsForRepurchaseOfCommonStock": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", -120.0, "2025-02-15")]}
                },
                "PaymentsOfDividendsCommonStock": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", 30.0, "2025-02-15")]}
                },
                "PaymentsToAcquireBusinessesNetOfCashAcquired": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", -15.0, "2025-02-15")]}
                },
                "CostOfRevenue": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", -200.0, "2025-02-15")]}
                },
                "ResearchAndDevelopmentExpense": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", -40.0, "2025-02-15")]}
                },
                "SellingGeneralAndAdministrativeExpense": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", -60.0, "2025-02-15")]}
                },
                "InterestExpense": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", -12.0, "2025-02-15")]}
                },
                "IncomeTaxExpenseBenefit": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", -18.0, "2025-02-15")]}
                },
                "NetIncomeLoss": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", -25.0, "2025-02-15")]}
                },
            }
        }
    }
    facts, _ = parse_company_facts(payload, cik="0000000001", fiscal_year_end_mmdd="1231")

    for metric, expected in (
        ("capex", 50.0),
        ("share_repurchases", 120.0),
        ("dividends_paid", 30.0),
        ("acquisitions", 15.0),
        ("cost_of_revenue", 200.0),
        ("rd_expense", 40.0),
        ("sga_expense", 60.0),
        ("interest_expense", 12.0),
        ("income_tax_expense", -18.0),  # preserve tax benefit sign
        ("net_income", -25.0),  # preserve net loss sign
    ):
        fact = _idx(facts, metric, 2024, "FY")
        assert fact is not None
        assert fact.value == expected


def test_split_adjustment_warning_on_diluted_shares():
    payload = {
        "facts": {
            "us-gaap": {
                "WeightedAverageNumberOfDilutedSharesOutstanding": {
                    "units": {
                        "shares": [
                            _flow("2020-01-01", "2020-12-31", 2_500_000_000, "2021-02-01"),
                            _flow("2021-01-01", "2021-12-31", 10_000_000_000, "2022-02-01"),  # 4x split jump
                            _flow("2022-01-01", "2022-12-31", 9_900_000_000, "2023-02-01"),
                            _flow("2023-01-01", "2023-12-31", 990_000_000, "2024-02-01"),  # 0.1x reverse split jump
                        ]
                    }
                }
            }
        }
    }
    facts, _ = parse_company_facts(payload, cik="0000000001", fiscal_year_end_mmdd="1231")
    f2021 = _idx(facts, "diluted_shares", 2021, "FY")
    f2022 = _idx(facts, "diluted_shares", 2022, "FY")
    f2023 = _idx(facts, "diluted_shares", 2023, "FY")

    assert f2021 is not None and f2021.formula_note and "split_adjustment_warning" in f2021.formula_note
    assert f2022 is not None and (f2022.formula_note is None or "4.00x" not in f2022.formula_note)
    assert f2023 is not None and f2023.formula_note and "split_adjustment_warning" in f2023.formula_note


def test_computed_fallbacks_gross_profit_leases_liabilities_and_st_debt():
    payload = {
        "facts": {
            "us-gaap": {
                "Revenues": {"units": {"USD": [_flow("2024-01-01", "2024-12-31", 300.0, "2025-02-15")]}},
                "CostOfRevenue": {"units": {"USD": [_flow("2024-01-01", "2024-12-31", 180.0, "2025-02-15")]}},
                "Assets": {"units": {"USD": [_instant("2024-12-31", 1000.0, "2025-02-15")]}},
                "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest": {
                    "units": {"USD": [_instant("2024-12-31", 400.0, "2025-02-15")]}
                },
                "OperatingLeaseLiabilityCurrent": {
                    "units": {"USD": [_instant("2024-12-31", 20.0, "2025-02-15")]}
                },
                "OperatingLeaseLiabilityNoncurrent": {
                    "units": {"USD": [_instant("2024-12-31", 80.0, "2025-02-15")]}
                },
                "CommercialPaper": {"units": {"USD": [_instant("2024-12-31", 10.0, "2025-02-15")]}},
                "LongTermDebtCurrent": {"units": {"USD": [_instant("2024-12-31", 15.0, "2025-02-15")]}},
            }
        }
    }
    facts, _ = parse_company_facts(payload, cik="0000000001", fiscal_year_end_mmdd="1231")
    gp = _idx(facts, "gross_profit", 2024, "FY")
    liab = _idx(facts, "total_liabilities", 2024, "FY")
    lease = _idx(facts, "operating_lease_liability", 2024, "FY")
    st_debt = _idx(facts, "short_term_debt", 2024, "FY")

    assert gp is not None and gp.value == 120.0 and gp.derivation_method == "derived_gross_profit"
    assert liab is not None and liab.value == 600.0 and liab.derivation_method == "derived_total_liabilities"
    assert lease is not None and lease.value == 100.0 and lease.derivation_method == "derived_sum_components"
    assert st_debt is not None and st_debt.value == 25.0 and st_debt.derivation_method == "derived_sum_components"


def test_archive_url_format():
    assert (
        build_archive_url("0000320193", "0000320193-24-000123")
        == "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/"
    )
    assert build_archive_url(None, "0000320193-24-000123") is None


def test_repository_upsert_and_missing_integrity(tmp_path: Path):
    repo = FinancialRepository(tmp_path / "test.db")
    repo.upsert_company(
        {
            "cik": "0000320193",
            "ticker": "AAPL",
            "name": "Apple Inc.",
            "sic": "3571",
            "sic_description": "Electronic Computers",
            "sector_category": "GENERAL_CORPORATE",
            "fiscal_year_end_mmdd": "0928",
            "last_synced_at": "2025-11-01T00:00:00+00:00",
        }
    )
    repo.upsert_financial_facts(
        [
            {
                "cik": "0000320193",
                "canonical_metric": "revenue",
                "fiscal_year": 2024,
                "fiscal_period": "FY",
                "period_start": "2023-10-01",
                "period_end": "2024-09-28",
                "value": 391_035_000_000.0,
                "unit": "USD",
                "raw_xbrl_tag": "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
                "accession_number": "0000320193-24-000123",
                "filing_date": "2024-11-01",
                "form_type": "10-K",
                "derivation_method": "direct_xbrl",
                "formula_note": None,
            }
        ]
    )
    # Upsert update same unique slot
    repo.upsert_financial_facts(
        [
            {
                "cik": "0000320193",
                "canonical_metric": "revenue",
                "fiscal_year": 2024,
                "fiscal_period": "FY",
                "period_start": "2023-10-01",
                "period_end": "2024-09-28",
                "value": 391_040_000_000.0,
                "unit": "USD",
                "raw_xbrl_tag": "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
                "accession_number": "0000320193-24-000124",
                "filing_date": "2024-11-05",
                "form_type": "10-K/A",
                "derivation_method": "direct_xbrl",
                "formula_note": None,
            }
        ]
    )
    rows = repo.get_financial_facts("0000320193", fiscal_periods=["FY"])
    assert len(rows) == 1
    assert rows[0]["value"] == 391_040_000_000.0
    assert rows[0]["form_type"] == "10-K/A"


def test_compute_cpi_yoy_series():
    obs = [
        {"series_id": "CPIAUCSL", "observation_date": "2024-01-01", "value": 300.0, "fetched_at": "t"},
        {"series_id": "CPIAUCSL", "observation_date": "2025-01-01", "value": 309.0, "fetched_at": "t"},
        {"series_id": "CPIAUCSL", "observation_date": "2025-02-01", "value": 310.0, "fetched_at": "t"},
    ]
    yoy = compute_cpi_yoy_series(obs, fetched_at="t")
    assert len(yoy) == 1
    assert yoy[0]["observation_date"] == "2025-01-01"
    assert yoy[0]["value"] == pytest.approx(3.0, abs=1e-4)


def test_sga_sum_fallback_lowercase_interest_and_derived_gp_ttm():
    payload = {
        "facts": {
            "us-gaap": {
                "RevenueFromContractWithCustomerExcludingAssessedTax": {
                    "units": {
                        "USD": [
                            _flow("2024-01-01", "2024-12-31", 1000.0, "2025-02-15", "10-K", "r1"),
                            _flow("2024-01-01", "2024-09-30", 700.0, "2025-11-01", "10-Q", "r2"),
                            _flow("2025-01-01", "2025-09-30", 800.0, "2025-11-01", "10-Q", "r3"),
                        ]
                    }
                },
                "CostOfRevenue": {
                    "units": {
                        "USD": [
                            _flow("2024-01-01", "2024-12-31", 600.0, "2025-02-15", "10-K", "c1"),
                            _flow("2024-01-01", "2024-09-30", 420.0, "2025-11-01", "10-Q", "c2"),
                            _flow("2025-01-01", "2025-09-30", 470.0, "2025-11-01", "10-Q", "c3"),
                        ]
                    }
                },
                "GeneralAndAdministrativeExpense": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", 8.0, "2025-02-15")]}
                },
                "SellingAndMarketingExpense": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", 26.0, "2025-02-15")]}
                },
                "InterestExpenseNonoperating": {
                    "units": {"USD": [_flow("2024-01-01", "2024-12-31", 3.05, "2025-02-15")]}
                },
            }
        }
    }
    facts, _ = parse_company_facts(payload, cik="0000789019", fiscal_year_end_mmdd="1231")

    sga = _idx(facts, "sga_expense", 2024, "FY")
    assert sga is not None and sga.value == 34.0 and sga.derivation_method == "derived_sum_components"

    interest = _idx(facts, "interest_expense", 2024, "FY")
    assert interest is not None and interest.value == 3.05
    assert interest.raw_xbrl_tag == "us-gaap:InterestExpenseNonoperating"

    # TTM rev = 1000 + 800 - 700 = 1100; TTM cogs = 600 + 470 - 420 = 650; TTM GP = 450
    gp_ttm = _idx(facts, "gross_profit", 2025, "TTM")
    assert gp_ttm is not None and gp_ttm.value == 450.0
    assert gp_ttm.derivation_method == "derived_ttm_fy_plus_ytd_diff"

