"""XBRL companyfacts parser: restatement resolution, 52/53-week bucketing, Q4/TTM, provenance."""

from __future__ import annotations

import calendar
import logging
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

from app.normalization.taxonomy_map import (
    AUX_TAG_GROUPS,
    CANONICAL_METRICS,
    METRIC_SPEC_MAP,
    CanonicalMetricSpec,
)

logger = logging.getLogger(__name__)

ALLOWED_FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}
ANNUAL_FORMS = {"10-K", "10-K/A"}
QUARTERLY_FORMS = {"10-Q", "10-Q/A"}


@dataclass(frozen=True)
class RawFactCandidate:
    tag: str
    value: float
    unit: str
    start: date | None
    end: date
    filed: str
    form: str
    accn: str
    duration_bucket: str  # INSTANT, FY, Q, YTD_6M, YTD_9M


@dataclass
class NormalizedFact:
    cik: str
    canonical_metric: str
    fiscal_year: int
    fiscal_period: str  # FY, Q1, Q2, Q3, Q4, TTM
    period_start: str | None
    period_end: str | None
    value: float | None
    unit: str
    raw_xbrl_tag: str | None
    accession_number: str | None
    filing_date: str | None
    form_type: str | None
    derivation_method: str
    formula_note: str | None = None

    def to_db_dict(self) -> dict[str, Any]:
        return {
            "cik": self.cik,
            "canonical_metric": self.canonical_metric,
            "fiscal_year": self.fiscal_year,
            "fiscal_period": self.fiscal_period,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "value": self.value,
            "unit": self.unit,
            "raw_xbrl_tag": self.raw_xbrl_tag,
            "accession_number": self.accession_number,
            "filing_date": self.filing_date,
            "form_type": self.form_type,
            "derivation_method": self.derivation_method,
            "formula_note": self.formula_note,
        }


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def classify_duration_bucket(start: date | None, end: date) -> str | None:
    """Bucket SEC XBRL facts by duration with 52/53-week fiscal calendar tolerances."""
    if start is None:
        return "INSTANT"
    days = (end - start).days
    if 340 <= days <= 385:
        return "FY"
    if 70 <= days <= 110:
        return "Q"
    if 160 <= days <= 205:
        return "YTD_6M"
    if 250 <= days <= 295:
        return "YTD_9M"
    return None


def _safe_date(year: int, month: int, day: int) -> date:
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, max_day))


def _normalize_fye_mmdd(raw_fye: str | None, fallback_fy_ends: list[date]) -> str:
    """Return a clean 4-digit MMDD string for the company's fiscal year-end."""
    if raw_fye:
        digits = "".join(ch for ch in str(raw_fye) if ch.isdigit())
        if len(digits) == 4:
            mm, dd = int(digits[:2]), int(digits[2:])
            if 1 <= mm <= 12 and 1 <= dd <= 31:
                return f"{mm:02d}{dd:02d}"
    if fallback_fy_ends:
        # Use mode of (month, round_to_month_end_ish) from most recent 10-K ends
        latest = max(fallback_fy_ends)
        return f"{latest.month:02d}{latest.day:02d}"
    return "1231"


def infer_fiscal_year_and_quarter(
    period_end: date,
    fye_mmdd: str,
    bucket: str,
) -> tuple[int, str] | None:
    """Map a period_end date to (fiscal_year, fiscal_period) respecting 52/53-week calendars."""
    fye_month = int(fye_mmdd[:2])
    fye_day = int(fye_mmdd[2:])

    # Check candidate fiscal years around period_end.year
    candidates: list[tuple[int, int, date]] = []
    for y in (period_end.year - 1, period_end.year, period_end.year + 1):
        fye_date = _safe_date(y, fye_month, fye_day)
        candidates.append((y, (fye_date - period_end).days, fye_date))

    if bucket == "FY":
        # Match closest FYE within +/- 20 days (handles 52/53-week shifts & early Jan ends)
        best = min(candidates, key=lambda c: abs(c[1]))
        if abs(best[1]) <= 20:
            return (best[0], "FY")
        # Fallback to period_end.year if fiscal year-end changed historically
        return (period_end.year, "FY")

    if bucket == "YTD_9M":
        for y, days_before_fye, _ in candidates:
            if 65 <= days_before_fye <= 115:
                return (y, "Q3")
        return None

    if bucket == "YTD_6M":
        for y, days_before_fye, _ in candidates:
            if 155 <= days_before_fye <= 210:
                return (y, "Q2")
        return None

    # Q or INSTANT: determine nearest quarter relative to FYE
    for y, days_before_fye, _ in candidates:
        if -20 <= days_before_fye <= 20:
            return (y, "Q4")
        if 65 <= days_before_fye <= 115:
            return (y, "Q3")
        if 155 <= days_before_fye <= 210:
            return (y, "Q2")
        if 245 <= days_before_fye <= 305:
            return (y, "Q1")
    return None


def _extract_tag_candidates(
    us_gaap: dict[str, Any],
    tag: str,
    unit: str,
) -> list[RawFactCandidate]:
    """Extract and restatement-resolve candidates for one US-GAAP tag."""
    node = us_gaap.get(tag)
    if not node:
        return []
    raw_items = node.get("units", {}).get(unit, [])
    if not raw_items:
        return []

    # Restatement resolution: group by exact (period_end, duration_bucket)
    # and keep the fact with the latest filed date (tie-break by highest accn).
    resolved: dict[tuple[str, str], RawFactCandidate] = {}
    for item in raw_items:
        form = str(item.get("form", "")).strip()
        if form not in ALLOWED_FORMS:
            continue
        end = _parse_iso_date(item.get("end"))
        if end is None:
            continue
        start = _parse_iso_date(item.get("start"))
        bucket = classify_duration_bucket(start, end)
        if bucket is None:
            continue
        # For FY flow bucket, prefer 10-K / 10-K/A reports
        if bucket == "FY" and form not in ANNUAL_FORMS:
            continue

        val_raw = item.get("val")
        if val_raw is None:
            continue
        try:
            val = float(val_raw)
        except (TypeError, ValueError):
            continue

        filed = str(item.get("filed", "")).strip()
        accn = str(item.get("accn", "")).strip()
        key = (end.isoformat(), bucket)
        existing = resolved.get(key)
        candidate = RawFactCandidate(
            tag=f"us-gaap:{tag}",
            value=val,
            unit=unit,
            start=start,
            end=end,
            filed=filed,
            form=form,
            accn=accn,
            duration_bucket=bucket,
        )
        if existing is None or (filed, accn) > (existing.filed, existing.accn):
            resolved[key] = candidate

    return list(resolved.values())


def _apply_sign(value: float, sign_convention: str) -> float:
    return abs(value) if sign_convention == "positive_magnitude" else value


def _detect_fye_from_facts(us_gaap: dict[str, Any], raw_fye: str | None) -> str:
    fy_ends: list[date] = []
    for probe_tag in ("Assets", "NetIncomeLoss", "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"):
        cands = _extract_tag_candidates(us_gaap, probe_tag, "USD")
        for c in cands:
            if c.duration_bucket == "FY" or (c.duration_bucket == "INSTANT" and c.form in ANNUAL_FORMS):
                fy_ends.append(c.end)
    return _normalize_fye_mmdd(raw_fye, fy_ends)


def _resolve_best_per_period(
    us_gaap: dict[str, Any],
    tags: tuple[str, ...],
    unit: str,
    fye_mmdd: str,
    allowed_buckets: set[str],
    sign_convention: str = "preserve_sign",
) -> dict[tuple[int, str, str], RawFactCandidate]:
    """Return best candidate per (fiscal_year, fiscal_period, bucket) using tag waterfall priority.

    Lower index in `tags` wins if both tags cover the same (fiscal_year, fiscal_period, bucket).
    Within the same tag, restatement resolution keeps the latest (filed, accn).
    """
    winners: dict[tuple[int, str, str], RawFactCandidate] = {}
    for tag in tags:
        cands = _extract_tag_candidates(us_gaap, tag, unit)
        for cand in cands:
            if cand.duration_bucket not in allowed_buckets:
                continue
            mapped = infer_fiscal_year_and_quarter(cand.end, fye_mmdd, cand.duration_bucket)
            if mapped is None:
                continue
            fy, fp = mapped
            key = (fy, fp, cand.duration_bucket)
            existing = winners.get(key)
            if existing is None:
                winners[key] = replace(cand, value=_apply_sign(cand.value, sign_convention))
            elif existing.tag == cand.tag:
                # Same tag, e.g. fiscal year-end shift mapping two end dates to same slot
                if (cand.filed, cand.accn, cand.end) > (existing.filed, existing.accn, existing.end):
                    winners[key] = replace(cand, value=_apply_sign(cand.value, sign_convention))
            # If existing came from a higher-priority tag, keep existing.
    return winners


def _candidate_to_fact(
    cik: str,
    metric: str,
    fy: int,
    fp: str,
    cand: RawFactCandidate,
    derivation_method: str = "direct_xbrl",
    formula_note: str | None = None,
) -> NormalizedFact:
    return NormalizedFact(
        cik=cik,
        canonical_metric=metric,
        fiscal_year=fy,
        fiscal_period=fp,
        period_start=cand.start.isoformat() if cand.start else None,
        period_end=cand.end.isoformat(),
        value=cand.value,
        unit=cand.unit,
        raw_xbrl_tag=cand.tag,
        accession_number=cand.accn or None,
        filing_date=cand.filed or None,
        form_type=cand.form or None,
        derivation_method=derivation_method,
        formula_note=formula_note,
    )


def _derive_composite_tag(tags: list[str | None]) -> str | None:
    cleaned = [t for t in tags if t]
    if not cleaned:
        return None
    # Deduplicate while preserving order
    seen: set[str] = set()
    uniq: list[str] = []
    for t in cleaned:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return " + ".join(uniq)


def _latest_accn_meta(facts: list[NormalizedFact]) -> tuple[str | None, str | None, str | None]:
    valid = [f for f in facts if f.filing_date or f.accession_number]
    if not valid:
        return (None, None, None)
    best = max(valid, key=lambda f: (f.filing_date or "", f.accession_number or ""))
    return (best.accession_number, best.filing_date, best.form_type)


def _annotate_split_warnings(diluted_facts: dict[tuple[int, str], NormalizedFact]) -> None:
    """Flag abrupt YoY jumps (>1.9x or <0.55x) in annual diluted_shares as split anomalies."""
    fy_entries = sorted(
        [(fy, fact) for (fy, fp), fact in diluted_facts.items() if fp == "FY" and fact.value and fact.value > 0],
        key=lambda x: x[0],
    )
    for idx in range(1, len(fy_entries)):
        prev_fy, prev_fact = fy_entries[idx - 1]
        curr_fy, curr_fact = fy_entries[idx]
        if prev_fy + 1 != curr_fy:
            continue
        assert prev_fact.value is not None and curr_fact.value is not None
        ratio = curr_fact.value / prev_fact.value
        if ratio > 1.9 or ratio < 0.55:
            msg = (
                f"split_adjustment_warning: diluted_shares YoY ratio {ratio:.2f}x "
                f"(FY{prev_fy}={prev_fact.value:,.0f} -> FY{curr_fy}={curr_fact.value:,.0f}); "
                "prior filing may reflect unadjusted pre-split share count (10-K typically restates 3 years)."
            )
            curr_fact.formula_note = f"{curr_fact.formula_note}; {msg}" if curr_fact.formula_note else msg
            prev_note = (
                f"split_adjustment_warning: abrupt change of {ratio:.2f}x into FY{curr_fy}; "
                "verify stock-split basis before dilution comparison."
            )
            prev_fact.formula_note = f"{prev_fact.formula_note}; {prev_note}" if prev_fact.formula_note else prev_note


def parse_company_facts(
    company_facts_json: dict[str, Any],
    cik: str,
    fiscal_year_end_mmdd: str | None = None,
) -> tuple[list[NormalizedFact], str]:
    """Parse SEC companyfacts JSON into normalized canonical facts with full provenance.

    Returns:
        (list_of_normalized_facts, resolved_fye_mmdd)
    """
    cik_padded = str(cik).zfill(10)
    us_gaap = company_facts_json.get("facts", {}).get("us-gaap", {}) or {}
    fye_mmdd = _detect_fye_from_facts(us_gaap, fiscal_year_end_mmdd)

    # metric -> {(fy, fp): NormalizedFact}
    facts_by_metric: dict[str, dict[tuple[int, str], NormalizedFact]] = {}
    # Store YTD helpers for flow metrics: metric -> {(fy, 'YTD_6M'|'YTD_9M'): RawFactCandidate}
    ytd_by_metric: dict[str, dict[tuple[int, str], RawFactCandidate]] = {}

    for spec in CANONICAL_METRICS:
        if spec.nature == "instant":
            buckets = {"INSTANT"}
        else:
            buckets = {"FY", "Q", "YTD_6M", "YTD_9M"}

        winners = _resolve_best_per_period(
            us_gaap=us_gaap,
            tags=spec.tags,
            unit=spec.unit,
            fye_mmdd=fye_mmdd,
            allowed_buckets=buckets,
            sign_convention=spec.sign_convention,
        )

        slot_map: dict[tuple[int, str], NormalizedFact] = {}
        ytd_map: dict[tuple[int, str], RawFactCandidate] = {}

        for (fy, fp, bucket), cand in winners.items():
            if spec.nature == "instant":
                # Keep balance sheet snapshot. If FY 10-K exists for Q4, prefer 10-K for FY slot.
                if fp == "Q4":
                    slot_map[(fy, "Q4")] = _candidate_to_fact(cik_padded, spec.name, fy, "Q4", cand)
                    existing_fy = slot_map.get((fy, "FY"))
                    if existing_fy is None or (
                        cand.form in ANNUAL_FORMS and (existing_fy.form_type not in ANNUAL_FORMS)
                    ) or (
                        cand.form == existing_fy.form_type
                        and (cand.filed, cand.accn) > (existing_fy.filing_date or "", existing_fy.accession_number or "")
                    ):
                        slot_map[(fy, "FY")] = _candidate_to_fact(cik_padded, spec.name, fy, "FY", cand)
                else:
                    slot_map[(fy, fp)] = _candidate_to_fact(cik_padded, spec.name, fy, fp, cand)
            else:
                if bucket == "FY":
                    slot_map[(fy, "FY")] = _candidate_to_fact(cik_padded, spec.name, fy, "FY", cand)
                elif bucket == "Q":
                    slot_map[(fy, fp)] = _candidate_to_fact(cik_padded, spec.name, fy, fp, cand)
                elif bucket in ("YTD_6M", "YTD_9M"):
                    ytd_map[(fy, bucket)] = cand

        facts_by_metric[spec.name] = slot_map
        ytd_by_metric[spec.name] = ytd_map

    # ------------------------------------------------------------------
    # Derive standalone Q2, Q3, Q4 from YTD where missing (flow items)
    # ------------------------------------------------------------------
    for spec in CANONICAL_METRICS:
        if spec.nature != "flow":
            continue
        slot_map = facts_by_metric[spec.name]
        ytd_map = ytd_by_metric[spec.name]
        all_years = sorted({fy for fy, _ in slot_map.keys()} | {fy for fy, _ in ytd_map.keys()})

        for fy in all_years:
            q1 = slot_map.get((fy, "Q1"))
            q2 = slot_map.get((fy, "Q2"))
            q3 = slot_map.get((fy, "Q3"))
            q4 = slot_map.get((fy, "Q4"))
            fy_fact = slot_map.get((fy, "FY"))
            ytd6 = ytd_map.get((fy, "YTD_6M"))
            ytd9 = ytd_map.get((fy, "YTD_9M"))

            # Q2 = 6M_YTD - Q1
            if q2 is None and ytd6 is not None and q1 is not None and q1.value is not None:
                val = ytd6.value - q1.value
                # Compute Q2 start date as day after Q1 end when available
                q1_end = _parse_iso_date(q1.period_end)
                q2_start = (q1_end + timedelta(days=1)).isoformat() if q1_end else None
                slot_map[(fy, "Q2")] = NormalizedFact(
                    cik=cik_padded,
                    canonical_metric=spec.name,
                    fiscal_year=fy,
                    fiscal_period="Q2",
                    period_start=q2_start,
                    period_end=ytd6.end.isoformat(),
                    value=val,
                    unit=spec.unit,
                    raw_xbrl_tag=_derive_composite_tag([ytd6.tag, q1.raw_xbrl_tag]),
                    accession_number=ytd6.accn or q1.accession_number,
                    filing_date=ytd6.filed or q1.filing_date,
                    form_type=ytd6.form or q1.form_type,
                    derivation_method="derived_q_from_ytd",
                    formula_note=f"Q2 = 6M_YTD ({ytd6.value:,.2f}) - Q1 ({q1.value:,.2f})",
                )

            # Q3 = 9M_YTD - 6M_YTD
            if q3 is None and ytd9 is not None and ytd6 is not None:
                val = ytd9.value - ytd6.value
                q3_start = (ytd6.end + timedelta(days=1)).isoformat()
                slot_map[(fy, "Q3")] = NormalizedFact(
                    cik=cik_padded,
                    canonical_metric=spec.name,
                    fiscal_year=fy,
                    fiscal_period="Q3",
                    period_start=q3_start,
                    period_end=ytd9.end.isoformat(),
                    value=val,
                    unit=spec.unit,
                    raw_xbrl_tag=_derive_composite_tag([ytd9.tag, ytd6.tag]),
                    accession_number=ytd9.accn or ytd6.accn,
                    filing_date=ytd9.filed or ytd6.filed,
                    form_type=ytd9.form or ytd6.form,
                    derivation_method="derived_q_from_ytd",
                    formula_note=f"Q3 = 9M_YTD ({ytd9.value:,.2f}) - 6M_YTD ({ytd6.value:,.2f})",
                )

            # Q4 = FY - 9M_YTD
            if q4 is None and fy_fact is not None and fy_fact.value is not None and ytd9 is not None:
                val = fy_fact.value - ytd9.value
                q4_start = (ytd9.end + timedelta(days=1)).isoformat()
                slot_map[(fy, "Q4")] = NormalizedFact(
                    cik=cik_padded,
                    canonical_metric=spec.name,
                    fiscal_year=fy,
                    fiscal_period="Q4",
                    period_start=q4_start,
                    period_end=fy_fact.period_end,
                    value=val,
                    unit=spec.unit,
                    raw_xbrl_tag=_derive_composite_tag([fy_fact.raw_xbrl_tag, ytd9.tag]),
                    accession_number=fy_fact.accession_number or ytd9.accn,
                    filing_date=fy_fact.filing_date or ytd9.filed,
                    form_type=fy_fact.form_type or ytd9.form,
                    derivation_method="derived_q4_fy_minus_9m",
                    formula_note=f"Q4 = FY ({fy_fact.value:,.2f}) - 9M_YTD ({ytd9.value:,.2f})",
                )

    # ------------------------------------------------------------------
    # Composite / Computed Fallbacks for Missing Canonical Metrics
    # ------------------------------------------------------------------
    _apply_computed_fallbacks(cik_padded, us_gaap, fye_mmdd, facts_by_metric, ytd_by_metric)

    # ------------------------------------------------------------------
    # Split-adjustment anomaly warnings on annual diluted_shares
    # ------------------------------------------------------------------
    _annotate_split_warnings(facts_by_metric["diluted_shares"])

    # ------------------------------------------------------------------
    # TTM Computation
    # ------------------------------------------------------------------
    _compute_ttm_facts(cik_padded, facts_by_metric, ytd_by_metric)

    # Flatten
    all_facts: list[NormalizedFact] = []
    for spec in CANONICAL_METRICS:
        slot_map = facts_by_metric[spec.name]
        for key in sorted(slot_map.keys()):
            all_facts.append(slot_map[key])

    return all_facts, fye_mmdd


def _apply_computed_fallbacks(
    cik: str,
    us_gaap: dict[str, Any],
    fye_mmdd: str,
    facts_by_metric: dict[str, dict[tuple[int, str], NormalizedFact]],
    ytd_by_metric: dict[str, dict[tuple[int, str], RawFactCandidate]],
) -> None:
    """Fill missing canonical items via documented GAAP accounting identities / component sums."""
    # 1. operating_lease_liability = OperatingLeaseLiabilityCurrent + OperatingLeaseLiabilityNoncurrent
    lease_curr = _resolve_best_per_period(
        us_gaap, AUX_TAG_GROUPS["lease_current"], "USD", fye_mmdd, {"INSTANT"}, "positive_magnitude"
    )
    lease_nc = _resolve_best_per_period(
        us_gaap, AUX_TAG_GROUPS["lease_noncurrent"], "USD", fye_mmdd, {"INSTANT"}, "positive_magnitude"
    )
    lease_map = facts_by_metric["operating_lease_liability"]
    lease_periods = {(fy, fp) for fy, fp, _ in set(lease_curr.keys()) | set(lease_nc.keys())}
    for fy, fp in lease_periods:
        c_cand = lease_curr.get((fy, fp, "INSTANT"))
        nc_cand = lease_nc.get((fy, fp, "INSTANT"))
        if c_cand and nc_cand:
            # Prefer exact sum of current + noncurrent if existing tag is only noncurrent
            existing = lease_map.get((fy, fp))
            if existing is None or existing.raw_xbrl_tag == "us-gaap:OperatingLeaseLiabilityNoncurrent":
                total_val = c_cand.value + nc_cand.value
                note = f"operating_lease_liability = current ({c_cand.value:,.2f}) + noncurrent ({nc_cand.value:,.2f})"
                fact = NormalizedFact(
                    cik=cik,
                    canonical_metric="operating_lease_liability",
                    fiscal_year=fy,
                    fiscal_period=fp,
                    period_start=None,
                    period_end=max(c_cand.end, nc_cand.end).isoformat(),
                    value=total_val,
                    unit="USD",
                    raw_xbrl_tag=_derive_composite_tag([c_cand.tag, nc_cand.tag]),
                    accession_number=nc_cand.accn or c_cand.accn,
                    filing_date=max(c_cand.filed, nc_cand.filed),
                    form_type=nc_cand.form or c_cand.form,
                    derivation_method="derived_sum_components",
                    formula_note=note,
                )
                lease_map[(fy, fp)] = fact
                if fp == "Q4":
                    existing_fy = lease_map.get((fy, "FY"))
                    if existing_fy is None or existing_fy.raw_xbrl_tag == "us-gaap:OperatingLeaseLiabilityNoncurrent":
                        lease_map[(fy, "FY")] = replace(fact, fiscal_period="FY")

    # 2. short_term_debt: combine ShortTermBorrowings/CommercialPaper + LongTermDebtCurrent when reported separately
    st_primary = _resolve_best_per_period(
        us_gaap, AUX_TAG_GROUPS["st_debt_primary"], "USD", fye_mmdd, {"INSTANT"}, "positive_magnitude"
    )
    st_curr_lt = _resolve_best_per_period(
        us_gaap, AUX_TAG_GROUPS["st_debt_current_portion"], "USD", fye_mmdd, {"INSTANT"}, "positive_magnitude"
    )
    debt_curr_total = _resolve_best_per_period(
        us_gaap, AUX_TAG_GROUPS["debt_current_total"], "USD", fye_mmdd, {"INSTANT"}, "positive_magnitude"
    )
    st_map = facts_by_metric["short_term_debt"]
    all_st_periods = {(fy, fp) for fy, fp, _ in set(st_primary.keys()) | set(st_curr_lt.keys())}
    for fy, fp in all_st_periods:
        p = st_primary.get((fy, fp, "INSTANT"))
        cl = st_curr_lt.get((fy, fp, "INSTANT"))
        dt = debt_curr_total.get((fy, fp, "INSTANT"))
        # Only sum when DebtCurrent total tag is NOT reported (avoids double-counting)
        if p and cl and not dt:
            total_val = p.value + cl.value
            note = f"short_term_debt = {p.tag} ({p.value:,.2f}) + {cl.tag} ({cl.value:,.2f})"
            fact = NormalizedFact(
                cik=cik,
                canonical_metric="short_term_debt",
                fiscal_year=fy,
                fiscal_period=fp,
                period_start=None,
                period_end=max(p.end, cl.end).isoformat(),
                value=total_val,
                unit="USD",
                raw_xbrl_tag=_derive_composite_tag([p.tag, cl.tag]),
                accession_number=cl.accn or p.accn,
                filing_date=max(p.filed, cl.filed),
                form_type=cl.form or p.form,
                derivation_method="derived_sum_components",
                formula_note=note,
            )
            st_map[(fy, fp)] = fact
            if fp == "Q4":
                existing_fy = st_map.get((fy, "FY"))
                if existing_fy is None or existing_fy.derivation_method == "direct_xbrl":
                    st_map[(fy, "FY")] = replace(fact, fiscal_period="FY")

    # 3. gross_profit = revenue - cost_of_revenue (when missing), including YTD helpers for accurate TTM
    rev_map = facts_by_metric["revenue"]
    cogs_map = facts_by_metric["cost_of_revenue"]
    gp_map = facts_by_metric["gross_profit"]
    rev_ytd = ytd_by_metric["revenue"]
    cogs_ytd = ytd_by_metric["cost_of_revenue"]
    gp_ytd = ytd_by_metric["gross_profit"]

    for ykey in set(rev_ytd.keys()) | set(cogs_ytd.keys()):
        if ykey not in gp_ytd and ykey in rev_ytd and ykey in cogs_ytd:
            r_c, c_c = rev_ytd[ykey], cogs_ytd[ykey]
            gp_ytd[ykey] = RawFactCandidate(
                tag=_derive_composite_tag([r_c.tag, c_c.tag]) or "derived:gross_profit",
                value=r_c.value - c_c.value,
                unit="USD",
                start=r_c.start,
                end=max(r_c.end, c_c.end),
                filed=max(r_c.filed, c_c.filed),
                form=r_c.form or c_c.form,
                accn=r_c.accn or c_c.accn,
                duration_bucket=r_c.duration_bucket,
            )
        elif ykey not in cogs_ytd and ykey in rev_ytd and ykey in gp_ytd:
            r_c, g_c = rev_ytd[ykey], gp_ytd[ykey]
            cogs_ytd[ykey] = RawFactCandidate(
                tag=_derive_composite_tag([r_c.tag, g_c.tag]) or "derived:cost_of_revenue",
                value=abs(r_c.value - g_c.value),
                unit="USD",
                start=r_c.start,
                end=max(r_c.end, g_c.end),
                filed=max(r_c.filed, g_c.filed),
                form=r_c.form or g_c.form,
                accn=r_c.accn or g_c.accn,
                duration_bucket=r_c.duration_bucket,
            )

    for key in set(rev_map.keys()) | set(cogs_map.keys()):
        if key not in gp_map and key in rev_map and key in cogs_map:
            rev, cogs = rev_map[key], cogs_map[key]
            if rev.value is not None and cogs.value is not None:
                accn, fdate, form = _latest_accn_meta([rev, cogs])
                gp_map[key] = NormalizedFact(
                    cik=cik,
                    canonical_metric="gross_profit",
                    fiscal_year=key[0],
                    fiscal_period=key[1],
                    period_start=rev.period_start,
                    period_end=rev.period_end,
                    value=rev.value - cogs.value,
                    unit="USD",
                    raw_xbrl_tag=_derive_composite_tag([rev.raw_xbrl_tag, cogs.raw_xbrl_tag]),
                    accession_number=accn,
                    filing_date=fdate,
                    form_type=form,
                    derivation_method="derived_gross_profit",
                    formula_note=f"gross_profit = revenue ({rev.value:,.2f}) - cost_of_revenue ({cogs.value:,.2f})",
                )
        elif key not in cogs_map and key in rev_map and key in gp_map:
            rev, gp = rev_map[key], gp_map[key]
            if rev.value is not None and gp.value is not None:
                accn, fdate, form = _latest_accn_meta([rev, gp])
                cogs_map[key] = NormalizedFact(
                    cik=cik,
                    canonical_metric="cost_of_revenue",
                    fiscal_year=key[0],
                    fiscal_period=key[1],
                    period_start=rev.period_start,
                    period_end=rev.period_end,
                    value=abs(rev.value - gp.value),
                    unit="USD",
                    raw_xbrl_tag=_derive_composite_tag([rev.raw_xbrl_tag, gp.raw_xbrl_tag]),
                    accession_number=accn,
                    filing_date=fdate,
                    form_type=form,
                    derivation_method="derived_cost_of_revenue",
                    formula_note=f"cost_of_revenue = abs(revenue ({rev.value:,.2f}) - gross_profit ({gp.value:,.2f}))",
                )

    # 4. sga_expense = GeneralAndAdministrativeExpense + SellingAndMarketingExpense
    #    when combined SellingGeneralAndAdministrativeExpense is not reported (e.g., MSFT).
    ga_all = _resolve_best_per_period(
        us_gaap, AUX_TAG_GROUPS["sga_ga"], "USD", fye_mmdd, {"FY", "Q", "YTD_6M", "YTD_9M"}, "positive_magnitude"
    )
    sm_all = _resolve_best_per_period(
        us_gaap, AUX_TAG_GROUPS["sga_sm"], "USD", fye_mmdd, {"FY", "Q", "YTD_6M", "YTD_9M"}, "positive_magnitude"
    )
    sga_map = facts_by_metric["sga_expense"]
    sga_ytd = ytd_by_metric["sga_expense"]
    for fy, fp, bucket in set(ga_all.keys()) & set(sm_all.keys()):
        ga_c = ga_all[(fy, fp, bucket)]
        sm_c = sm_all[(fy, fp, bucket)]
        if bucket in ("YTD_6M", "YTD_9M"):
            if (fy, bucket) not in sga_ytd:
                sga_ytd[(fy, bucket)] = RawFactCandidate(
                    tag=_derive_composite_tag([ga_c.tag, sm_c.tag]) or "derived:sga_expense",
                    value=ga_c.value + sm_c.value,
                    unit="USD",
                    start=ga_c.start or sm_c.start,
                    end=max(ga_c.end, sm_c.end),
                    filed=max(ga_c.filed, sm_c.filed),
                    form=ga_c.form or sm_c.form,
                    accn=ga_c.accn or sm_c.accn,
                    duration_bucket=bucket,
                )
        else:
            slot = (fy, "FY") if bucket == "FY" else (fy, fp)
            existing = sga_map.get(slot)
            if existing is None or existing.raw_xbrl_tag in (
                "us-gaap:GeneralAndAdministrativeExpense",
                "us-gaap:SellingAndMarketingExpense",
            ):
                sga_map[slot] = NormalizedFact(
                    cik=cik,
                    canonical_metric="sga_expense",
                    fiscal_year=slot[0],
                    fiscal_period=slot[1],
                    period_start=(ga_c.start or sm_c.start).isoformat() if (ga_c.start or sm_c.start) else None,
                    period_end=max(ga_c.end, sm_c.end).isoformat(),
                    value=ga_c.value + sm_c.value,
                    unit="USD",
                    raw_xbrl_tag=_derive_composite_tag([ga_c.tag, sm_c.tag]),
                    accession_number=ga_c.accn or sm_c.accn,
                    filing_date=max(ga_c.filed, sm_c.filed),
                    form_type=ga_c.form or sm_c.form,
                    derivation_method="derived_sum_components",
                    formula_note=f"sga_expense = G&A ({ga_c.value:,.2f}) + S&M ({sm_c.value:,.2f})",
                )

    # 5. total_liabilities = total_assets - equity_including_nci (when Liabilities tag missing)
    assets_map = facts_by_metric["total_assets"]
    liab_map = facts_by_metric["total_liabilities"]
    eq_nci = _resolve_best_per_period(
        us_gaap, AUX_TAG_GROUPS["equity_including_nci"], "USD", fye_mmdd, {"INSTANT"}, "preserve_sign"
    )
    for key, asset_fact in list(assets_map.items()):
        if key in liab_map or asset_fact.value is None:
            continue
        fy, fp = key
        lookup_fp = "Q4" if fp == "FY" else fp
        eq_cand = eq_nci.get((fy, lookup_fp, "INSTANT"))
        if eq_cand is not None:
            accn = asset_fact.accession_number or eq_cand.accn
            fdate = max(asset_fact.filing_date or "", eq_cand.filed or "") or None
            liab_map[key] = NormalizedFact(
                cik=cik,
                canonical_metric="total_liabilities",
                fiscal_year=fy,
                fiscal_period=fp,
                period_start=None,
                period_end=asset_fact.period_end,
                value=asset_fact.value - eq_cand.value,
                unit="USD",
                raw_xbrl_tag=_derive_composite_tag([asset_fact.raw_xbrl_tag, eq_cand.tag]),
                accession_number=accn,
                filing_date=fdate,
                form_type=asset_fact.form_type or eq_cand.form,
                derivation_method="derived_total_liabilities",
                formula_note=f"total_liabilities = total_assets ({asset_fact.value:,.2f}) - {eq_cand.tag} ({eq_cand.value:,.2f})",
            )


def _compute_ttm_facts(
    cik: str,
    facts_by_metric: dict[str, dict[tuple[int, str], NormalizedFact]],
    ytd_by_metric: dict[str, dict[tuple[int, str], RawFactCandidate]],
) -> None:
    """Compute TTM values per PROJECT_SPEC.md Section 3.2 rule 5."""
    # Determine company-wide latest FY year from core anchor metrics
    anchor_fy_years: list[int] = []
    for anchor in ("revenue", "net_income", "total_assets", "operating_cash_flow"):
        for fy, fp in facts_by_metric.get(anchor, {}).keys():
            if fp == "FY":
                anchor_fy_years.append(fy)
    company_latest_fy = max(anchor_fy_years) if anchor_fy_years else None

    for spec in CANONICAL_METRICS:
        slot_map = facts_by_metric[spec.name]
        if not slot_map:
            continue

        if spec.nature == "instant":
            # Balance sheet items: latest available period snapshot
            valid_items = [
                (k, f) for k, f in slot_map.items() if k[1] != "TTM" and f.period_end and f.value is not None
            ]
            if not valid_items:
                continue
            (fy, fp), best = max(
                valid_items,
                key=lambda item: (item[1].period_end or "", item[1].filing_date or "", item[1].accession_number or ""),
            )
            slot_map[(fy, "TTM")] = replace(
                best,
                fiscal_year=fy,
                fiscal_period="TTM",
                derivation_method="latest_snapshot",
                formula_note=(
                    f"Latest balance sheet snapshot from FY{fy} {fp} (period_end {best.period_end})"
                    + (f"; {best.formula_note}" if best.formula_note else "")
                ),
            )
            continue

        if spec.nature == "weighted_avg_shares":
            # Never sum share counts across periods; use latest reported weighted-average count
            valid_items = [
                (k, f) for k, f in slot_map.items() if k[1] != "TTM" and f.period_end and f.value is not None
            ]
            if not valid_items:
                continue
            (fy, fp), best = max(
                valid_items,
                key=lambda item: (item[1].period_end or "", 1 if item[0][1] == "FY" else 0, item[1].filing_date or ""),
            )
            slot_map[(fy, "TTM")] = replace(
                best,
                fiscal_year=fy,
                fiscal_period="TTM",
                derivation_method="latest_weighted_avg_shares",
                formula_note=(
                    f"Latest reported weighted-average diluted shares from FY{fy} {fp} (period_end {best.period_end})"
                    + (f"; {best.formula_note}" if best.formula_note else "")
                ),
            )
            continue

        # Flow items: TTM = Latest_FY + Latest_YTD - Prior_Year_Same_YTD (or Latest_FY if no newer 10-Q)
        fy_keys = sorted([fy for fy, fp in slot_map.keys() if fp == "FY" and slot_map[(fy, "FY")].value is not None])
        if not fy_keys:
            continue
        latest_fy = fy_keys[-1]
        if company_latest_fy is not None and latest_fy < company_latest_fy:
            # Avoid presenting a stale prior-year FY as current TTM when the company has newer FY filings
            continue
        fy_fact = slot_map[(latest_fy, "FY")]
        assert fy_fact.value is not None

        next_fy = latest_fy + 1
        ytd_map = ytd_by_metric.get(spec.name, {})

        # Try Q3 (9M_YTD), Q2 (6M_YTD), Q1 in descending recency
        ttm_fact: NormalizedFact | None = None
        for label, ytd_key in (("Q3", "YTD_9M"), ("Q2", "YTD_6M"), ("Q1", "Q1")):
            if ytd_key in ("YTD_9M", "YTD_6M"):
                curr_ytd = ytd_map.get((next_fy, ytd_key))
                prev_ytd = ytd_map.get((latest_fy, ytd_key))
                if curr_ytd is not None and prev_ytd is not None:
                    ttm_val = fy_fact.value + curr_ytd.value - prev_ytd.value
                    ttm_fact = NormalizedFact(
                        cik=cik,
                        canonical_metric=spec.name,
                        fiscal_year=next_fy,
                        fiscal_period="TTM",
                        period_start=None,
                        period_end=curr_ytd.end.isoformat(),
                        value=ttm_val,
                        unit=spec.unit,
                        raw_xbrl_tag=_derive_composite_tag([fy_fact.raw_xbrl_tag, curr_ytd.tag, prev_ytd.tag]),
                        accession_number=curr_ytd.accn or fy_fact.accession_number,
                        filing_date=curr_ytd.filed or fy_fact.filing_date,
                        form_type=curr_ytd.form or fy_fact.form_type,
                        derivation_method="derived_ttm_fy_plus_ytd_diff",
                        formula_note=(
                            f"TTM = FY{latest_fy} ({fy_fact.value:,.2f}) "
                            f"+ FY{next_fy}_{ytd_key} ({curr_ytd.value:,.2f}) "
                            f"- FY{latest_fy}_{ytd_key} ({prev_ytd.value:,.2f})"
                        ),
                    )
                    break
            else:
                curr_q1 = slot_map.get((next_fy, "Q1"))
                prev_q1 = slot_map.get((latest_fy, "Q1"))
                if (
                    curr_q1 is not None
                    and prev_q1 is not None
                    and curr_q1.value is not None
                    and prev_q1.value is not None
                ):
                    ttm_val = fy_fact.value + curr_q1.value - prev_q1.value
                    accn, fdate, form = _latest_accn_meta([curr_q1, fy_fact])
                    ttm_fact = NormalizedFact(
                        cik=cik,
                        canonical_metric=spec.name,
                        fiscal_year=next_fy,
                        fiscal_period="TTM",
                        period_start=None,
                        period_end=curr_q1.period_end,
                        value=ttm_val,
                        unit=spec.unit,
                        raw_xbrl_tag=_derive_composite_tag(
                            [fy_fact.raw_xbrl_tag, curr_q1.raw_xbrl_tag, prev_q1.raw_xbrl_tag]
                        ),
                        accession_number=accn,
                        filing_date=fdate,
                        form_type=form,
                        derivation_method="derived_ttm_fy_plus_ytd_diff",
                        formula_note=(
                            f"TTM = FY{latest_fy} ({fy_fact.value:,.2f}) "
                            f"+ FY{next_fy}_Q1 ({curr_q1.value:,.2f}) "
                            f"- FY{latest_fy}_Q1 ({prev_q1.value:,.2f})"
                        ),
                    )
                    break

        if ttm_fact is None:
            ttm_fact = replace(
                fy_fact,
                fiscal_year=latest_fy,
                fiscal_period="TTM",
                derivation_method="ttm_equals_latest_fy",
                formula_note=f"TTM equals latest annual filing FY{latest_fy} (no newer comparable interim YTD available).",
            )

        slot_map[(ttm_fact.fiscal_year, "TTM")] = ttm_fact
