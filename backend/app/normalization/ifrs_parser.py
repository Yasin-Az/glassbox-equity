"""Narrow, audited IFRS (`ifrs-full`) 20-F normalizer for Taiwan semiconductor ADRs.

Translates TWD reporting-currency facts into USD per IAS 21 / ASC 830:
  - Flow items (Income Statement & Cash Flow): fiscal-year-average FX rate (`FRED DEXTAUS`).
  - Instant items (Balance Sheet): period-end spot FX rate (`FRED DEXTAUS`).
  - Share counts (`diluted_shares`): kept in ordinary shares (ADR scaling applied in `market_client.py`).

Does NOT alter or replace the US-GAAP 10-K/10-Q parser (`xbrl_parser.py`).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

from app.ingestion.fx_client import FXRateProvider
from app.normalization.taxonomy_map import CANONICAL_METRICS, METRIC_SPEC_MAP
from app.normalization.xbrl_parser import (
    NormalizedFact,
    _apply_sign,
    _derive_composite_tag,
    _parse_iso_date,
)

ALLOWED_20F_FORMS = {"20-F", "20-F/A"}

# Curated registry of verified Taiwan semiconductor ADR filers (ordinary shares per 1 ADR)
CROSS_BORDER_ADR_CONFIG: dict[str, dict[str, Any]] = {
    "TSM": {
        "country": "TW",
        "accounting_standard": "IFRS",
        "reporting_currency": "TWD",
        "adr_ratio": 5.0,
    },
    "UMC": {
        "country": "TW",
        "accounting_standard": "IFRS",
        "reporting_currency": "TWD",
        "adr_ratio": 5.0,
    },
    "ASX": {
        "country": "TW",
        "accounting_standard": "IFRS",
        "reporting_currency": "TWD",
        "adr_ratio": 2.0,
    },
}

# Prioritized `ifrs-full` tag waterfalls verified live against TSM, UMC, and ASX 20-F filings
IFRS_TAG_WATERFALLS: dict[str, tuple[str, ...]] = {
    # Income Statement (11)
    "revenue": ("Revenue",),
    "cost_of_revenue": ("CostOfSales",),
    "gross_profit": ("GrossProfit",),
    "rd_expense": ("ResearchAndDevelopmentExpense",),
    "sga_expense": (
        "SellingGeneralAndAdministrativeExpense",
        "GeneralAndAdministrativeExpense",
    ),
    "operating_income": ("ProfitLossFromOperatingActivities",),
    "interest_expense": (
        "FinanceCosts",
        "InterestExpenseOnBonds",
        "InterestExpenseOnBorrowings",
    ),
    "pretax_income": ("ProfitLossBeforeTax",),
    "income_tax_expense": ("IncomeTaxExpenseContinuingOperations",),
    "net_income": (
        "ProfitLossAttributableToOwnersOfParent",
        "ProfitLoss",
    ),
    "diluted_shares": (
        "AdjustedWeightedAverageShares",
        "WeightedAverageShares",
    ),
    # Balance Sheet (15)
    "cash_and_equivalents": ("CashAndCashEquivalents",),
    "short_term_investments": ("CurrentFinancialAssetsAtAmortisedCost",),
    "accounts_receivable": (
        "CurrentTradeReceivables",
        "TradeReceivables",
        "TradeAndOtherCurrentReceivables",
    ),
    "inventory": ("Inventories",),
    "current_assets": ("CurrentAssets",),
    "ppe_net": ("PropertyPlantAndEquipment",),
    "total_assets": ("Assets",),
    "accounts_payable": (
        "TradeAndOtherCurrentPayablesToTradeSuppliers",
        "TradeAndOtherCurrentPayables",
        "TradeAndOtherPayables",
        "TradePayables",
    ),
    "short_term_debt": (
        "CurrentPortionOfLongtermBorrowings",
        "ShorttermBorrowings",
    ),
    "current_liabilities": ("CurrentLiabilities",),
    "long_term_debt": (
        "NoncurrentPortionOfNoncurrentBondsIssued",
        "LongtermBorrowings",
        "NoncurrentBorrowings",
    ),
    "operating_lease_liability": ("LeaseLiabilities",),
    "total_liabilities": ("Liabilities",),
    "retained_earnings": ("RetainedEarnings",),
    "stockholders_equity": (
        "EquityAttributableToOwnersOfParent",
        "Equity",
    ),
    # Cash Flow Statement (7)
    "operating_cash_flow": ("CashFlowsFromUsedInOperatingActivities",),
    "depreciation_and_amortization": (
        "DepreciationAndAmortisationExpense",
        "AdjustmentsForDepreciationAndAmortisationExpense",
    ),
    "stock_based_compensation": (
        "AdjustmentsForSharebasedPayments",
        "SharebasedPaymentTransactions",
        "ExpenseFromSharebasedPaymentTransactionsInWhichGoodsOrServicesReceivedDidNotQualifyForRecognitionAsAssets",
    ),
    "capex": (
        "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
        "PurchaseOfPropertyPlantAndEquipment",
    ),
    "acquisitions": (
        "CashFlowsUsedInObtainingControlOfSubsidiariesOrOtherBusinessesClassifiedAsInvestingActivities",
    ),
    "share_repurchases": (
        "PurchaseOfTreasuryShares",
        "PaymentsToAcquireOrRedeemEntitysShares",
    ),
    "dividends_paid": (
        "DividendsPaidClassifiedAsFinancingActivities",
        "DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities",
        "DividendsPaid",
    ),
}

# Mutually exclusive IFRS component tags summed only when combined tag is absent (verified on TSM/UMC/ASX)
_IFRS_COMPOSITE_GROUPS: dict[str, tuple[tuple[str, ...], str, str]] = {
    # metric: (component_tags, nature, sign_convention)
    "sga_expense": (
        ("GeneralAndAdministrativeExpense", "SalesAndMarketingExpense"),
        "flow",
        "positive_magnitude",
    ),
    "depreciation_and_amortization": (
        ("DepreciationExpense", "AmortisationExpense"),
        "flow",
        "positive_magnitude",
    ),
    "short_term_investments": (
        (
            "CurrentFinancialAssetsAtAmortisedCost",
            "CurrentFinancialAssetsAtFairValueThroughOtherComprehensiveIncome",
            "CurrentFinancialAssetsAtFairValueThroughProfitOrLoss",
        ),
        "instant",
        "preserve_sign",
    ),
    # Note: CurrentPortionOfLongtermBorrowings ALREADY subsumes current bonds & current loans
    # on TSM and UMC, so we sum ShorttermBorrowings + CurrentPortionOfLongtermBorrowings only.
    "short_term_debt": (
        ("ShorttermBorrowings", "CurrentPortionOfLongtermBorrowings"),
        "instant",
        "positive_magnitude",
    ),
    "long_term_debt": (
        (
            "NoncurrentPortionOfNoncurrentBondsIssued",
            "LongtermBorrowings",
            "NoncurrentPortionOfNoncurrentLoansReceived",
        ),
        "instant",
        "positive_magnitude",
    ),
    "operating_lease_liability": (
        ("CurrentLeaseLiabilities", "NoncurrentLeaseLiabilities"),
        "instant",
        "positive_magnitude",
    ),
}


def has_ifrs_annual_facts(company_facts_json: dict[str, Any]) -> bool:
    """Return True if companyfacts contains ifrs-full annual 20-F facts and no us-gaap Revenue/Assets."""
    facts = company_facts_json.get("facts", {}) or {}
    ifrs = facts.get("ifrs-full", {}) or {}
    gaap = facts.get("us-gaap", {}) or {}
    if gaap.get("Assets") or gaap.get("Revenues") or gaap.get("RevenueFromContractWithCustomerExcludingAssessedTax"):
        return False
    return bool(ifrs.get("Assets") or ifrs.get("Revenue"))


def _extract_ifrs_annual(
    ifrs: dict[str, Any],
    tag: str,
    unit: str,
    nature: str,
    sign_convention: str,
) -> dict[int, dict[str, Any]]:
    """Extract restatement-resolved annual 20-F/20-F-A candidates keyed by fiscal_year."""
    node = ifrs.get(tag)
    if not node:
        return {}
    raw_items = node.get("units", {}).get(unit, [])
    if not raw_items:
        return {}

    resolved: dict[int, dict[str, Any]] = {}
    for item in raw_items:
        form = str(item.get("form", "")).strip()
        if form not in ALLOWED_20F_FORMS:
            continue
        end = _parse_iso_date(item.get("end"))
        if end is None:
            continue
        start = _parse_iso_date(item.get("start"))

        if nature == "instant":
            if start is not None:
                continue
        else:
            if start is None:
                continue
            days = (end - start).days
            if not (340 <= days <= 385):
                continue

        val_raw = item.get("val")
        if val_raw is None:
            continue
        try:
            val = _apply_sign(float(val_raw), sign_convention)
        except (TypeError, ValueError):
            continue

        fy = end.year
        filed = str(item.get("filed", "")).strip()
        accn = str(item.get("accn", "")).strip()
        existing = resolved.get(fy)
        if existing is None or (filed, accn, end) > (
            existing["filed"],
            existing["accn"],
            existing["end"],
        ):
            resolved[fy] = {
                "tag": f"ifrs-full:{tag}",
                "value": val,
                "start": start,
                "end": end,
                "filed": filed,
                "form": form,
                "accn": accn,
            }
    return resolved


def _fmt_local(val: float, currency: str) -> str:
    abs_v = abs(val)
    sign = "-" if val < 0 else ""
    if abs_v >= 1e9:
        return f"{sign}{currency} {abs_v / 1e9:,.1f}B"
    if abs_v >= 1e6:
        return f"{sign}{currency} {abs_v / 1e6:,.1f}M"
    return f"{sign}{currency} {abs_v:,.0f}"


def parse_ifrs_company_facts(
    company_facts_json: dict[str, Any],
    cik: str,
    fx_provider: FXRateProvider,
    reporting_currency: str = "TWD",
    fiscal_year_end_mmdd: str | None = "1231",
) -> tuple[list[NormalizedFact], str]:
    """Parse IFRS (`ifrs-full`) 20-F facts and translate monetary values to USD via IAS 21."""
    cik_padded = str(cik).zfill(10)
    ifrs = company_facts_json.get("facts", {}).get("ifrs-full", {}) or {}
    curr = reporting_currency.upper().strip()
    fye_mmdd = (fiscal_year_end_mmdd or "1231").zfill(4)

    # First collect raw local-currency values per metric & FY
    # metric -> {fy: dict}
    local_by_metric: dict[str, dict[int, dict[str, Any]]] = {}

    for spec in CANONICAL_METRICS:
        tags = IFRS_TAG_WATERFALLS.get(spec.name, ())
        unit = "shares" if spec.unit == "shares" else curr
        winners: dict[int, dict[str, Any]] = {}
        for tag in tags:
            cands = _extract_ifrs_annual(ifrs, tag, unit, spec.nature, spec.sign_convention)
            for fy, cand in cands.items():
                if fy not in winners:
                    winners[fy] = {**cand, "derivation_method": "direct_ifrs_20f", "local_note": None}
        local_by_metric[spec.name] = winners

    # Apply composite IFRS sums (prevents missing half of split SG&A, D&A, STI, or debt)
    for metric_name, (comp_tags, nature, sign_conv) in _IFRS_COMPOSITE_GROUPS.items():
        per_tag = [
            _extract_ifrs_annual(ifrs, t, curr, nature, sign_conv)
            for t in comp_tags
        ]
        all_years = sorted({fy for d in per_tag for fy in d.keys()})
        existing_map = local_by_metric[metric_name]

        for fy in all_years:
            present = [d[fy] for d in per_tag if fy in d]
            if not present:
                continue
            # Only replace direct tag when:
            #  - metric is missing for that FY, OR
            #  - >= 2 mutually exclusive components are reported AND the metric doesn't already use a combined tag
            existing = existing_map.get(fy)
            if metric_name == "sga_expense" and existing and existing["tag"] == "ifrs-full:SellingGeneralAndAdministrativeExpense":
                continue
            if metric_name == "depreciation_and_amortization" and existing and existing["tag"] in (
                "ifrs-full:DepreciationAndAmortisationExpense",
                "ifrs-full:AdjustmentsForDepreciationAndAmortisationExpense",
            ):
                continue
            if metric_name == "operating_lease_liability" and existing and existing["tag"] == "ifrs-full:LeaseLiabilities":
                continue
            if len(present) >= 2 or existing is None:
                total_local = sum(p["value"] for p in present)
                latest = max(present, key=lambda p: (p["filed"], p["accn"], p["end"]))
                comp_desc = " + ".join(f"{p['tag']} ({_fmt_local(p['value'], curr)})" for p in present)
                existing_map[fy] = {
                    "tag": _derive_composite_tag([p["tag"] for p in present]),
                    "value": total_local,
                    "start": latest["start"],
                    "end": latest["end"],
                    "filed": latest["filed"],
                    "form": latest["form"],
                    "accn": latest["accn"],
                    "derivation_method": "derived_ifrs_sum_components",
                    "local_note": f"{metric_name} = {comp_desc}",
                }

    # Derived GAAP/IFRS identities (gross_profit / cost_of_revenue / total_liabilities)
    rev_map = local_by_metric["revenue"]
    cogs_map = local_by_metric["cost_of_revenue"]
    gp_map = local_by_metric["gross_profit"]
    for fy in sorted(set(rev_map.keys()) | set(cogs_map.keys())):
        if fy not in gp_map and fy in rev_map and fy in cogs_map:
            r, c = rev_map[fy], cogs_map[fy]
            gp_map[fy] = {
                **r,
                "tag": _derive_composite_tag([r["tag"], c["tag"]]),
                "value": r["value"] - c["value"],
                "derivation_method": "derived_gross_profit",
                "local_note": f"gross_profit = revenue - cost_of_revenue",
            }
        elif fy not in cogs_map and fy in rev_map and fy in gp_map:
            r, g = rev_map[fy], gp_map[fy]
            cogs_map[fy] = {
                **r,
                "tag": _derive_composite_tag([r["tag"], g["tag"]]),
                "value": abs(r["value"] - g["value"]),
                "derivation_method": "derived_cost_of_revenue",
                "local_note": f"cost_of_revenue = abs(revenue - gross_profit)",
            }

    # Translate monetary metrics to USD under IAS 21 / ASC 830
    all_facts: list[NormalizedFact] = []
    anchor_years: list[int] = []
    for anchor in ("revenue", "net_income", "total_assets", "operating_cash_flow"):
        anchor_years.extend(local_by_metric.get(anchor, {}).keys())
    latest_company_fy = max(anchor_years) if anchor_years else None

    for spec in CANONICAL_METRICS:
        year_map = local_by_metric.get(spec.name, {})
        if not year_map:
            continue

        fy_facts: list[NormalizedFact] = []
        for fy in sorted(year_map.keys()):
            item = year_map[fy]
            local_val = float(item["value"])
            end_iso = item["end"].isoformat()
            start_iso = item["start"].isoformat() if item["start"] else None

            if spec.unit == "shares":
                usd_val = local_val
                fx_note = "Reported ordinary shares (no FX translation; ADR ratio applied in market_cap)."
                out_unit = "shares"
            elif spec.nature == "instant":
                fx_rate, fx_desc = fx_provider.get_period_end_fx(end_iso)
                usd_val = local_val / fx_rate
                fx_note = f"IAS 21 FX translation: {_fmt_local(local_val, curr)} / {fx_rate:.2f} {curr}/USD ({fx_desc})"
                out_unit = "USD"
            else:
                fx_rate, fx_desc = fx_provider.get_fy_avg_fx(fy)
                usd_val = local_val / fx_rate
                fx_note = f"IAS 21 FX translation: {_fmt_local(local_val, curr)} / {fx_rate:.2f} {curr}/USD ({fx_desc})"
                out_unit = "USD"

            combined_note = (
                f"{item['local_note']}; {fx_note}" if item.get("local_note") else fx_note
            )
            fact = NormalizedFact(
                cik=cik_padded,
                canonical_metric=spec.name,
                fiscal_year=fy,
                fiscal_period="FY",
                period_start=start_iso,
                period_end=end_iso,
                value=usd_val,
                unit=out_unit,
                raw_xbrl_tag=item["tag"],
                accession_number=item["accn"] or None,
                filing_date=item["filed"] or None,
                form_type=item["form"] or None,
                derivation_method=item["derivation_method"],
                formula_note=combined_note,
            )
            fy_facts.append(fact)
            all_facts.append(fact)

        # TTM = Latest FY for 20-F IFRS filers (no XBRL 10-Q filings)
        if fy_facts:
            latest_fact = fy_facts[-1]
            if latest_company_fy is not None and latest_fact.fiscal_year < latest_company_fy:
                continue
            ttm_method = (
                "latest_weighted_avg_shares"
                if spec.nature == "weighted_avg_shares"
                else ("latest_snapshot" if spec.nature == "instant" else "ttm_equals_latest_fy")
            )
            ttm_prefix = (
                f"20-F filer (no XBRL 10-Q): TTM equals latest FY{latest_fact.fiscal_year}"
                if ttm_method == "ttm_equals_latest_fy"
                else f"Latest 20-F snapshot from FY{latest_fact.fiscal_year}"
            )
            ttm_note = f"{ttm_prefix}; {latest_fact.formula_note}" if latest_fact.formula_note else ttm_prefix
            all_facts.append(
                replace(
                    latest_fact,
                    fiscal_period="TTM",
                    derivation_method=ttm_method,
                    formula_note=ttm_note,
                )
            )

    return all_facts, fye_mmdd
