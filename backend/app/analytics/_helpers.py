"""Shared helpers for Phase 2 analytics engines: provenance linking, safe math, and Damodaran credit ratings."""

from __future__ import annotations

from typing import Any

from app.db.repository import FinancialRepository
from app.ingestion.sec_client import build_archive_url
from app.normalization.sector_guardrails import evaluate_model_eligibility
from app.schemas.analytics import InputProvenance, ModelGuardrailStatus

STATUTORY_TAX_RATE = 0.21
DEFAULT_ERP = 0.046

# Damodaran sovereign rating & Country Risk Premium (CRP) table
# Keys: ISO-2 country code
COUNTRY_RISK_TABLE: dict[str, dict[str, Any]] = {
    "US": {
        "name": "United States",
        "moodys_rating": "Aa1/Aaa (Mature Benchmark)",
        "country_default_spread": 0.0,
        "country_risk_premium": 0.0,
        "statutory_tax_rate": 0.21,
    },
    "TW": {
        "name": "Taiwan",
        "moodys_rating": "Aa3",
        "country_default_spread": 0.0063,  # 63 bps
        "country_risk_premium": 0.0086,    # 86 bps (equity volatility scaled)
        "statutory_tax_rate": 0.20,        # Taiwan corporate income tax rate
    },
}


def get_country_risk(country: str | None) -> dict[str, Any]:
    """Return Damodaran country risk parameters; defaults to mature US benchmark."""
    code = (country or "US").upper().strip()
    return COUNTRY_RISK_TABLE.get(code, COUNTRY_RISK_TABLE["US"])

# Damodaran Synthetic Credit Rating Tables (Interest Coverage = EBIT / Interest Expense)
# Tuples: (min_coverage_exclusive, max_coverage_inclusive, rating, default_spread)
LARGE_CAP_RATING_TABLE: tuple[tuple[float, float, str, float], ...] = (
    (8.50, float("inf"), "AAA", 0.0059),
    (6.50, 8.50, "AA", 0.0070),
    (5.50, 6.50, "A+", 0.0092),
    (4.25, 5.50, "A", 0.0107),
    (3.00, 4.25, "A-", 0.0121),
    (2.50, 3.00, "BBB", 0.0147),
    (2.25, 2.50, "BB+", 0.0174),
    (2.00, 2.25, "BB", 0.0221),
    (1.75, 2.00, "B+", 0.0314),
    (1.50, 1.75, "B", 0.0361),
    (1.25, 1.50, "B-", 0.0524),
    (0.80, 1.25, "CCC", 0.0851),
    (0.65, 0.80, "CC", 0.1178),
    (0.20, 0.65, "C", 0.1700),
    (float("-inf"), 0.20, "D", 0.2000),
)

SMALL_CAP_RATING_TABLE: tuple[tuple[float, float, str, float], ...] = (
    (12.50, float("inf"), "AAA", 0.0059),
    (9.50, 12.50, "AA", 0.0070),
    (7.50, 9.50, "A+", 0.0092),
    (6.00, 7.50, "A", 0.0107),
    (4.50, 6.00, "A-", 0.0121),
    (4.00, 4.50, "BBB", 0.0147),
    (3.50, 4.00, "BB+", 0.0174),
    (3.00, 3.50, "BB", 0.0221),
    (2.50, 3.00, "B+", 0.0314),
    (2.00, 2.50, "B", 0.0361),
    (1.50, 2.00, "B-", 0.0524),
    (1.25, 1.50, "CCC", 0.0851),
    (0.80, 1.25, "CC", 0.1178),
    (0.50, 0.80, "C", 0.1700),
    (float("-inf"), 0.50, "D", 0.2000),
)


def lookup_synthetic_rating(
    interest_coverage: float,
    market_cap: float | None,
) -> tuple[str, float, str]:
    """Return (rating, default_spread, table_label) from Damodaran synthetic rating tables."""
    is_large = (market_cap or 0.0) > 5_000_000_000.0
    table = LARGE_CAP_RATING_TABLE if is_large else SMALL_CAP_RATING_TABLE
    label = "Large-Cap (>$5B)" if is_large else "Small/Mid-Cap (<=$5B)"
    for lo, hi, rating, spread in table:
        if lo < interest_coverage <= hi:
            return rating, spread, label
    return "D", 0.2000, label


def clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def safe_div(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0:
        return None
    return num / den


def build_guardrail_statuses(sector_category: str, sic: str | None) -> dict[str, ModelGuardrailStatus]:
    elig = evaluate_model_eligibility(sector_category, sic=sic)  # type: ignore[arg-type]
    statuses: dict[str, ModelGuardrailStatus] = {}
    for name, item in elig.items():
        if not item.enabled:
            st = "DISABLED_BY_GUARDRAIL"
        elif item.reason:
            st = "ENABLED_WITH_NOTE"
        else:
            st = "ENABLED"
        statuses[name] = ModelGuardrailStatus(
            model_name=name,
            enabled=item.enabled,
            status=st,  # type: ignore[arg-type]
            reason=item.reason,
        )
    return statuses


def row_to_input_provenance(
    label: str,
    row: dict[str, Any] | None,
    cik: str,
    missing_reason: str | None = None,
) -> InputProvenance:
    if row is None:
        return InputProvenance(
            label=label,
            value=None,
            source="SEC_EDGAR",
            missing_reason=missing_reason or f"Missing SEC EDGAR fact for {label}.",
        )
    accn = row.get("accession_number")
    val = row.get("value")
    return InputProvenance(
        label=label,
        value=float(val) if val is not None else None,
        unit=str(row.get("unit")) if row.get("unit") else None,
        source="SEC_EDGAR",
        raw_xbrl_tag=str(row.get("raw_xbrl_tag")) if row.get("raw_xbrl_tag") else None,
        accession_number=str(accn) if accn else None,
        filing_date=str(row.get("filing_date")) if row.get("filing_date") else None,
        form_type=str(row.get("form_type")) if row.get("form_type") else None,
        fiscal_year=int(row["fiscal_year"]) if row.get("fiscal_year") is not None else None,
        fiscal_period=str(row.get("fiscal_period")) if row.get("fiscal_period") else None,
        derivation_method=str(row.get("derivation_method")) if row.get("derivation_method") else None,
        formula_note=str(row.get("formula_note")) if row.get("formula_note") else None,
        sec_archive_url=build_archive_url(cik, str(accn) if accn else None),
        missing_reason=missing_reason if val is None else None,
    )


def load_facts_index(
    repo: FinancialRepository, cik: str
) -> tuple[dict[int, dict[str, dict[str, Any]]], dict[str, dict[str, Any]], list[int]]:
    """Return (fy_index[year][metric] -> row, ttm_index[metric] -> row, sorted_fy_years_asc)."""
    rows = repo.get_financial_facts(cik, fiscal_periods=["FY", "TTM"])
    fy_index: dict[int, dict[str, dict[str, Any]]] = {}
    ttm_index: dict[str, dict[str, Any]] = {}

    for row in rows:
        fy = int(row["fiscal_year"])
        fp = str(row["fiscal_period"])
        metric = str(row["canonical_metric"])
        if fp == "FY":
            fy_index.setdefault(fy, {})[metric] = row
        elif fp == "TTM":
            prev = ttm_index.get(metric)
            if prev is None or (str(row.get("period_end") or ""), fy) > (
                str(prev.get("period_end") or ""),
                int(prev["fiscal_year"]),
            ):
                ttm_index[metric] = row

    return fy_index, ttm_index, sorted(fy_index.keys())


def val_of(row: dict[str, Any] | None) -> float | None:
    if row is None or row.get("value") is None:
        return None
    return float(row["value"])


def compute_effective_tax_rate(
    tax_row: dict[str, Any] | None,
    ebt_row: dict[str, Any] | None,
    statutory_fallback: float = STATUTORY_TAX_RATE,
) -> tuple[float, str]:
    """Effective tax rate = clamp(tax/ebt, 0.0, 0.35), else country statutory fallback."""
    tax = val_of(tax_row)
    ebt = val_of(ebt_row)
    if tax is None or ebt is None or ebt <= 0:
        return (
            statutory_fallback,
            f"Statutory fallback ({statutory_fallback * 100:.1f}%) because pretax_income <= 0 or missing.",
        )
    raw_etr = tax / ebt
    clamped = clamp(raw_etr, 0.0, 0.35)
    note = f"clamp({tax / 1e9:.2f}B / {ebt / 1e9:.2f}B = {raw_etr * 100:.1f}%, 0%, 35%)"
    return clamped, note


_LT_DEBT_INCLUSIVE_TAGS = {
    "us-gaap:LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",
    "us-gaap:LongTermDebt",
}
_ST_DEBT_CURRENT_MATURITY_TAGS = {
    "us-gaap:LongTermDebtCurrent",
    "us-gaap:LongTermDebtAndCapitalLeaseObligationsCurrent",
}


def compute_total_debt(
    year_facts: dict[str, dict[str, Any]],
) -> tuple[float | None, list[dict[str, Any]]]:
    """Total Debt = Short-Term Debt + Long-Term Debt + Operating Lease Liability.

    Prevents double-counting current maturities when `long_term_debt` resolved to an
    inclusive tag (e.g., `LongTermDebt` or `LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities`)
    and `short_term_debt` resolved purely to current maturities of long-term debt.

    Returns None only if all three components are missing.
    """
    st_r = year_facts.get("short_term_debt")
    lt_r = year_facts.get("long_term_debt")
    ol_r = year_facts.get("operating_lease_liability")

    lt_tag = str(lt_r.get("raw_xbrl_tag") or "").strip() if lt_r else ""
    st_tag = str(st_r.get("raw_xbrl_tag") or "").strip() if st_r else ""
    skip_st = (
        val_of(lt_r) is not None
        and lt_tag in _LT_DEBT_INCLUSIVE_TAGS
        and st_tag in _ST_DEBT_CURRENT_MATURITY_TAGS
    )

    candidate_rows = [r for r in ((None if skip_st else st_r), lt_r, ol_r) if r is not None]
    present = [r for r in candidate_rows if val_of(r) is not None]
    if not present:
        return None, []
    total = sum(val_of(r) or 0.0 for r in present)
    return total, candidate_rows


def compute_excess_cash(
    year_facts: dict[str, dict[str, Any]],
) -> tuple[float | None, float | None, list[dict[str, Any]]]:
    """Excess Cash = max(0, Cash + ST Investments - 0.02 * Revenue).

    Returns (excess_cash, total_cash, used_rows).
    """
    cash_r = year_facts.get("cash_and_equivalents")
    sti_r = year_facts.get("short_term_investments")
    rev_r = year_facts.get("revenue")
    cash = val_of(cash_r)
    sti = val_of(sti_r)
    if cash is None and sti is None:
        return None, None, []
    total_cash = (cash or 0.0) + (sti or 0.0)
    rev = val_of(rev_r)
    op_cash_buffer = 0.02 * rev if rev is not None and rev > 0 else 0.0
    excess = max(0.0, total_cash - op_cash_buffer)
    used = [r for r in (cash_r, sti_r, rev_r) if r is not None]
    return excess, total_cash, used
