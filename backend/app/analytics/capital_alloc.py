"""Pillar 2 — Capital Allocation, ROIC vs. Damodaran WACC, EVA & Cash Conversion Cycle."""

from __future__ import annotations

from typing import Any

from app.analytics._helpers import (
    DEFAULT_ERP,
    STATUTORY_TAX_RATE,
    build_guardrail_statuses,
    clamp,
    compute_effective_tax_rate,
    compute_excess_cash,
    compute_total_debt,
    get_country_risk,
    lookup_synthetic_rating,
    row_to_input_provenance,
    safe_div,
    val_of,
)
from app.schemas.analytics import (
    AuditedMetric,
    CapitalAllocationResponse,
    CapitalAllocationScorecard,
    CapitalAllocationYear,
    CCCYearResult,
    InputProvenance,
    ROICYearResult,
    WACCBuildUp,
)


def _avg_two(curr: float | None, prev: float | None) -> float | None:
    if curr is not None and prev is not None:
        return (curr + prev) / 2.0
    return curr


def _build_scorecard(
    cik: str,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
) -> CapitalAllocationScorecard:
    target_years = sorted_years[-5:]
    year_rows: list[CapitalAllocationYear] = []

    sums: dict[str, float] = {
        "ocf": 0.0,
        "capex": 0.0,
        "rd_expense": 0.0,
        "acquisitions": 0.0,
        "share_repurchases": 0.0,
        "dividends_paid": 0.0,
    }
    counts: dict[str, int] = {k: 0 for k in sums}

    for fy in target_years:
        yf = fy_index[fy]
        vals = {k: val_of(yf.get(m)) for k, m in (
            ("ocf", "operating_cash_flow"),
            ("capex", "capex"),
            ("rd_expense", "rd_expense"),
            ("acquisitions", "acquisitions"),
            ("share_repurchases", "share_repurchases"),
            ("dividends_paid", "dividends_paid"),
        )}
        missing = [k for k, v in vals.items() if v is None]
        for k, v in vals.items():
            if v is not None:
                sums[k] += v
                counts[k] += 1

        deployed_parts = [vals[k] for k in ("capex", "rd_expense", "acquisitions", "share_repurchases", "dividends_paid") if vals[k] is not None]
        total_deployed = sum(deployed_parts) if deployed_parts else None
        pool_pre_rd = (vals["ocf"] + (vals["rd_expense"] or 0.0)) if vals["ocf"] is not None else None

        year_rows.append(
            CapitalAllocationYear(
                fiscal_year=fy,
                ocf=vals["ocf"],
                capex=vals["capex"],
                rd_expense=vals["rd_expense"],
                acquisitions=vals["acquisitions"],
                share_repurchases=vals["share_repurchases"],
                dividends_paid=vals["dividends_paid"],
                total_deployed=total_deployed,
                total_pool_pre_rd=pool_pre_rd,
                missing_items=missing,
            )
        )

    cum_ocf = sums["ocf"] if counts["ocf"] > 0 else None
    cum_rd = sums["rd_expense"] if counts["rd_expense"] > 0 else None
    cum_capex = sums["capex"] if counts["capex"] > 0 else None
    cum_acq = sums["acquisitions"] if counts["acquisitions"] > 0 else None
    cum_buy = sums["share_repurchases"] if counts["share_repurchases"] > 0 else None
    cum_div = sums["dividends_paid"] if counts["dividends_paid"] > 0 else None
    cum_pool = (cum_ocf + (cum_rd or 0.0)) if cum_ocf is not None else None

    def _cum_metric(name: str, label: str, val: float | None, count_key: str, formula: str) -> AuditedMetric:
        note = None
        if counts[count_key] < len(target_years):
            note = f"Summed across {counts[count_key]}/{len(target_years)} FYs with reported SEC tags; missing years omitted (not zero-filled)."
        return AuditedMetric(
            name=name,
            label=label,
            value=val,
            unit="USD",
            format_hint="currency_billions",
            formula=formula,
            status="OK" if val is not None else "UNAVAILABLE",
            rationale=note,
        )

    pct_shares: dict[str, float | None] = {
        "capex": safe_div(cum_capex, cum_pool) if (cum_pool and cum_pool > 0) else None,
        "rd_expense": safe_div(cum_rd, cum_pool) if (cum_pool and cum_pool > 0) else None,
        "acquisitions": safe_div(cum_acq, cum_pool) if (cum_pool and cum_pool > 0) else None,
        "share_repurchases": safe_div(cum_buy, cum_pool) if (cum_pool and cum_pool > 0) else None,
        "dividends_paid": safe_div(cum_div, cum_pool) if (cum_pool and cum_pool > 0) else None,
    }

    return CapitalAllocationScorecard(
        years=year_rows,
        cumulative_ocf=_cum_metric("cumulative_ocf", "5Y Operating Cash Flow", cum_ocf, "ocf", "Sum of annual OCF"),
        cumulative_pool_pre_rd=_cum_metric(
            "cumulative_pool_pre_rd",
            "5Y Pre-R&D Capital Pool",
            cum_pool,
            "ocf",
            "Cumulative OCF + Cumulative R&D",
        ),
        cumulative_capex=_cum_metric("cumulative_capex", "5Y CapEx", cum_capex, "capex", "Sum of annual CapEx"),
        cumulative_rd=_cum_metric("cumulative_rd", "5Y R&D", cum_rd, "rd_expense", "Sum of annual R&D expense"),
        cumulative_acquisitions=_cum_metric(
            "cumulative_acquisitions", "5Y Acquisitions", cum_acq, "acquisitions", "Sum of annual cash acquisitions"
        ),
        cumulative_buybacks=_cum_metric(
            "cumulative_buybacks", "5Y Share Repurchases", cum_buy, "share_repurchases", "Sum of annual buybacks"
        ),
        cumulative_dividends=_cum_metric(
            "cumulative_dividends", "5Y Dividends Paid", cum_div, "dividends_paid", "Sum of annual cash dividends"
        ),
        pct_shares_of_pool=pct_shares,
    )


def compute_wacc_buildup(
    cik: str,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    ttm_index: dict[str, dict[str, Any]],
    sorted_years: list[int],
    dgs10_pct: float | None,
    dgs10_date: str | None,
    market_cap: float | None,
    raw_beta: float | None,
    erp: float = DEFAULT_ERP,
    guardrail_enabled: bool = True,
    guardrail_reason: str | None = None,
    country: str = "US",
) -> WACCBuildUp:
    """Compute Damodaran-style WACC using FRED DGS10, clamped Beta, CRP, and Synthetic Credit Ratings."""
    if not guardrail_enabled:
        def _disabled(name: str, label: str, unit: str = "pct", fmt: str = "percent") -> AuditedMetric:
            return AuditedMetric(
                name=name,
                label=label,
                value=None,
                unit=unit,
                format_hint=fmt,
                formula="Disabled by sector guardrail",
                status="DISABLED_BY_GUARDRAIL",
                rationale=guardrail_reason,
                not_meaningful_reason=guardrail_reason,
            )

        return WACCBuildUp(
            status="DISABLED_BY_GUARDRAIL",
            risk_free_rate=_disabled("risk_free_rate", "Risk-Free Rate (DGS10)"),
            erp=_disabled("erp", "Equity Risk Premium"),
            country_default_spread=0.0,
            country_risk_premium=_disabled("country_risk_premium", "Country Risk Premium (CRP)"),
            raw_beta=raw_beta,
            beta_used=_disabled("beta_used", "Beta (used)", "multiple", "decimal_2"),
            cost_of_equity=_disabled("cost_of_equity", "Cost of Equity (Ke)"),
            interest_coverage=_disabled("interest_coverage", "Interest Coverage", "multiple", "decimal_2"),
            cost_of_debt_pretax=_disabled("cost_of_debt_pretax", "Pre-Tax Cost of Debt (Kd)"),
            statutory_tax_rate=_disabled("statutory_tax_rate", "Statutory Tax Rate"),
            cost_of_debt_aftertax=_disabled("cost_of_debt_aftertax", "After-Tax Cost of Debt"),
            equity_weight=_disabled("equity_weight", "Equity Weight (E/(E+D))"),
            debt_weight=_disabled("debt_weight", "Debt Weight (D/(E+D))"),
            wacc=_disabled("wacc", "WACC"),
            rating_basis_note=guardrail_reason,
        )

    country_code = (country or "US").upper().strip()
    cr = get_country_risk(country_code)
    cds = float(cr["country_default_spread"])
    crp = float(cr["country_risk_premium"])
    stat_tax = float(cr["statutory_tax_rate"])
    cr_name = str(cr["name"])
    cr_rating = str(cr["moodys_rating"])
    crp_note = (
        f"Damodaran sovereign CRP for {cr_name} (Moody's {cr_rating}): "
        f"default spread {cds * 100:.2f}%, equity-volatility-scaled CRP {crp * 100:.2f}%."
    )

    if dgs10_pct is None:
        rf = None
        rf_note = "FRED DGS10 unavailable."
    else:
        rf = dgs10_pct / 100.0
        rf_note = f"Live FRED DGS10 = {dgs10_pct:.2f}% as of {dgs10_date or 'latest'}."

    # Beta handling (raw displayed transparently, clamped to [0.3, 2.5])
    if raw_beta is None:
        beta_used = 1.0
        beta_note = "yfinance 5Y beta unavailable; defaulted to market beta 1.00."
    else:
        beta_used = clamp(raw_beta, 0.3, 2.5)
        beta_note = (
            f"Raw 5Y beta = {raw_beta:.2f}; clamped to {beta_used:.2f} (bounds [0.30, 2.50])."
            if beta_used != raw_beta
            else f"Raw 5Y beta = {raw_beta:.2f} (within [0.30, 2.50])."
        )

    ke = (rf + beta_used * erp + crp) if rf is not None else None

    # Latest debt / cash / EBIT / interest expense (prefer TTM, fallback to latest FY)
    latest_fy = sorted_years[-1] if sorted_years else None
    latest_facts = {**(fy_index.get(latest_fy, {}) if latest_fy is not None else {}), **ttm_index}

    total_debt, debt_rows = compute_total_debt(latest_facts)
    excess_cash, total_cash, cash_rows = compute_excess_cash(latest_facts)

    ebit_r = ttm_index.get("operating_income") or (fy_index[latest_fy].get("operating_income") if latest_fy else None)
    int_r = ttm_index.get("interest_expense") or (fy_index[latest_fy].get("interest_expense") if latest_fy else None)
    ebit = val_of(ebit_r)
    interest_exp = val_of(int_r)

    # Synthetic credit rating resolution with clean fallback for missing interest_expense (e.g. AAPL FY24-26)
    rating: str
    default_spread: float
    coverage_val: float | None = None
    rating_inputs: list[InputProvenance] = [
        row_to_input_provenance("operating_income", ebit_r, cik),
        row_to_input_provenance("interest_expense", int_r, cik),
    ]

    if interest_exp is not None and interest_exp > 0 and ebit is not None:
        coverage_val = ebit / interest_exp
        rating, default_spread, tbl_label = lookup_synthetic_rating(coverage_val, market_cap)
        rating_note = f"{tbl_label}: EBIT/Interest = {coverage_val:.2f}x -> {rating} (spread +{default_spread * 100:.2f}%)."
    elif total_cash is not None and total_debt is not None and total_cash >= total_debt and (ebit or 0) > 0:
        rating, default_spread = "AAA", 0.0059
        rating_note = (
            "Standalone interest_expense missing/zero and company holds net cash "
            f"(cash ${total_cash / 1e9:.2f}B >= debt ${total_debt / 1e9:.2f}B) with EBIT > 0; mapped to AAA (+0.59%)."
        )
    else:
        # Search most recent prior FY with reported interest_expense > 0
        fallback_found = False
        for py in reversed(sorted_years):
            py_facts = fy_index[py]
            p_int_r = py_facts.get("interest_expense")
            p_ebit_r = py_facts.get("operating_income")
            p_int, p_ebit = val_of(p_int_r), val_of(p_ebit_r)
            if p_int is not None and p_int > 0 and p_ebit is not None:
                coverage_val = p_ebit / p_int
                rating, default_spread, tbl_label = lookup_synthetic_rating(coverage_val, market_cap)
                rating_note = (
                    f"Latest standalone interest_expense unavailable; fell back to FY{py} coverage "
                    f"({p_ebit / 1e9:.2f}B / {p_int / 1e9:.2f}B = {coverage_val:.2f}x) under {tbl_label} -> {rating} (+{default_spread * 100:.2f}%)."
                )
                rating_inputs = [
                    row_to_input_provenance(f"operating_income (FY{py} fallback)", p_ebit_r, cik),
                    row_to_input_provenance(f"interest_expense (FY{py} fallback)", p_int_r, cik),
                ]
                fallback_found = True
                break
        if not fallback_found:
            if ebit is not None and ebit <= 0:
                rating, default_spread = "D", 0.2000
                rating_note = "EBIT <= 0 with no positive historical coverage; mapped to D spread (+20.00%)."
            elif market_cap and total_debt is not None and (total_debt / market_cap) < 0.05:
                rating, default_spread = "AAA", 0.0059
                rating_note = "Low leverage (<5% debt/market cap) and missing standalone interest_expense; mapped to AAA (+0.59%)."
            else:
                rating, default_spread = "A", 0.0107
                rating_note = "Standalone interest_expense unavailable across history; conservative A spread (+1.07%) applied."

    kd_pretax = (rf + cds + default_spread) if rf is not None else None
    kd_aftertax = (kd_pretax * (1.0 - stat_tax)) if kd_pretax is not None else None

    # Capital weights: Market Cap (E) vs Total Debt (D)
    equity_val = market_cap
    equity_source = "MARKET_SNAPSHOT"
    eq_note = "Live yfinance market capitalization."
    if equity_val is None or equity_val <= 0:
        book_eq_r = latest_facts.get("stockholders_equity")
        book_eq = val_of(book_eq_r)
        if book_eq is not None and book_eq > 0:
            equity_val = book_eq
            equity_source = "SEC_EDGAR"
            eq_note = "Market cap unavailable; fell back to positive book equity."
        else:
            equity_val = None
            eq_note = "Market cap unavailable and book equity <= 0."

    debt_val = total_debt if (total_debt is not None and total_debt > 0) else 0.0
    total_cap = (equity_val + debt_val) if equity_val is not None else None
    w_e = safe_div(equity_val, total_cap) if (total_cap and total_cap > 0) else None
    w_d = safe_div(debt_val, total_cap) if (total_cap and total_cap > 0) else None

    wacc = (
        (w_e * ke + w_d * kd_aftertax)
        if None not in (w_e, ke, w_d, kd_aftertax)
        else None
    )

    return WACCBuildUp(
        status="OK" if wacc is not None else "INCOMPLETE",
        risk_free_rate=AuditedMetric(
            name="risk_free_rate",
            label="Risk-Free Rate (DGS10)",
            value=rf,
            unit="pct",
            format_hint="percent",
            formula="FRED DGS10 / 100",
            inputs=[
                InputProvenance(
                    label="DGS10",
                    value=dgs10_pct,
                    unit="%",
                    source="FRED",
                    filing_date=dgs10_date,
                    formula_note=rf_note,
                )
            ],
            status="OK" if rf is not None else "UNAVAILABLE",
            rationale=rf_note,
        ),
        erp=AuditedMetric(
            name="erp",
            label="Equity Risk Premium",
            value=erp,
            unit="pct",
            format_hint="percent",
            formula="User-configurable Damodaran US ERP assumption",
            inputs=[InputProvenance(label="ERP", value=erp, unit="pct", source="ASSUMPTION")],
            status="OK",
        ),
        country_default_spread=cds,
        country_risk_premium=AuditedMetric(
            name="country_risk_premium",
            label="Country Risk Premium (CRP)",
            value=crp,
            unit="pct",
            format_hint="percent",
            formula=f"Damodaran sovereign CRP ({cr_name}, Moody's {cr_rating})",
            inputs=[
                InputProvenance(
                    label=f"CRP ({country_code})",
                    value=crp,
                    unit="pct",
                    source="ASSUMPTION",
                    formula_note=crp_note,
                )
            ],
            status="OK",
            rationale=crp_note,
        ),
        raw_beta=raw_beta,
        beta_used=AuditedMetric(
            name="beta_used",
            label="Beta (used in Ke)",
            value=beta_used,
            unit="multiple",
            format_hint="decimal_2",
            formula="clamp(yfinance 5Y Monthly Beta, 0.30, 2.50)",
            inputs=[InputProvenance(label="raw_beta", value=raw_beta, source="MARKET_SNAPSHOT", formula_note=beta_note)],
            status="OK",
            rationale=beta_note,
        ),
        cost_of_equity=AuditedMetric(
            name="cost_of_equity",
            label="Cost of Equity (Ke)",
            value=ke,
            unit="pct",
            format_hint="percent",
            formula="Rf + Beta_used * ERP" if crp == 0.0 else f"Rf + Beta_used * ERP + CRP ({crp * 100:.2f}%)",
            inputs=[
                InputProvenance(label="Rf", value=rf, source="FRED"),
                InputProvenance(label="Beta_used", value=beta_used, source="DERIVED"),
                InputProvenance(label="ERP", value=erp, source="ASSUMPTION"),
                *(
                    [InputProvenance(label=f"CRP ({country_code})", value=crp, unit="pct", source="ASSUMPTION", formula_note=crp_note)]
                    if crp != 0.0
                    else []
                ),
            ],
            status="OK" if ke is not None else "UNAVAILABLE",
            rationale=crp_note if crp != 0.0 else None,
        ),
        interest_coverage=AuditedMetric(
            name="interest_coverage",
            label="Interest Coverage (EBIT / Interest)",
            value=coverage_val,
            unit="multiple",
            format_hint="decimal_2",
            formula="Operating Income / Interest Expense",
            inputs=rating_inputs,
            status="OK" if coverage_val is not None else "UNAVAILABLE",
            rationale=rating_note,
        ),
        synthetic_credit_rating=rating,
        default_spread=default_spread,
        cost_of_debt_pretax=AuditedMetric(
            name="cost_of_debt_pretax",
            label="Pre-Tax Cost of Debt (Kd)",
            value=kd_pretax,
            unit="pct",
            format_hint="percent",
            formula=(
                f"Rf + Default Spread ({rating}: +{default_spread * 100:.2f}%)"
                if cds == 0.0
                else f"Rf + Country Default Spread ({country_code}: +{cds * 100:.2f}%) + Company Spread ({rating}: +{default_spread * 100:.2f}%)"
            ),
            inputs=[
                InputProvenance(label="Rf", value=rf, source="FRED"),
                *(
                    [InputProvenance(label=f"Sovereign Spread ({country_code})", value=cds, unit="pct", source="ASSUMPTION", formula_note=crp_note)]
                    if cds != 0.0
                    else []
                ),
                InputProvenance(
                    label=f"Damodaran Spread ({rating})",
                    value=default_spread,
                    source="ASSUMPTION",
                    formula_note=rating_note,
                ),
            ],
            status="OK" if kd_pretax is not None else "UNAVAILABLE",
            rationale=f"{rating_note} {crp_note}" if cds != 0.0 else rating_note,
        ),
        statutory_tax_rate=AuditedMetric(
            name="statutory_tax_rate",
            label="US Statutory Tax Rate" if country_code == "US" else f"{cr_name} Statutory Tax Rate",
            value=stat_tax,
            unit="pct",
            format_hint="percent",
            formula=(
                "21% US Federal corporate statutory tax rate"
                if country_code == "US"
                else f"{stat_tax * 100:.0f}% {cr_name} corporate statutory tax rate"
            ),
            status="OK",
        ),
        cost_of_debt_aftertax=AuditedMetric(
            name="cost_of_debt_aftertax",
            label="After-Tax Cost of Debt",
            value=kd_aftertax,
            unit="pct",
            format_hint="percent",
            formula=f"Kd_pretax * (1 - {stat_tax:.2f})",
            status="OK" if kd_aftertax is not None else "UNAVAILABLE",
        ),
        equity_weight=AuditedMetric(
            name="equity_weight",
            label="Equity Weight (E / (E + D))",
            value=w_e,
            unit="pct",
            format_hint="percent",
            formula="Market Cap / (Market Cap + Total Debt)",
            inputs=[
                InputProvenance(label="Equity (E)", value=equity_val, unit="USD", source=equity_source, formula_note=eq_note),
            ],
            status="OK" if w_e is not None else "UNAVAILABLE",
        ),
        debt_weight=AuditedMetric(
            name="debt_weight",
            label="Debt Weight (D / (E + D))",
            value=w_d,
            unit="pct",
            format_hint="percent",
            formula="Total Debt / (Market Cap + Total Debt)",
            inputs=[row_to_input_provenance(r["canonical_metric"], r, cik) for r in debt_rows],
            status="OK" if w_d is not None else "UNAVAILABLE",
        ),
        wacc=AuditedMetric(
            name="wacc",
            label="WACC (Damodaran Synthetic)",
            value=wacc,
            unit="pct",
            format_hint="percent",
            formula=f"(E/(E+D))*Ke + (D/(E+D))*Kd_pretax*(1 - {stat_tax:.2f})",
            inputs=[
                InputProvenance(label="Ke", value=ke, source="DERIVED"),
                InputProvenance(label="Kd_aftertax", value=kd_aftertax, source="DERIVED"),
                InputProvenance(label="Equity Weight", value=w_e, source="DERIVED"),
                InputProvenance(label="Debt Weight", value=w_d, source="DERIVED"),
            ],
            status="OK" if wacc is not None else "UNAVAILABLE",
            rationale=(
                f"Synthetic rating {rating} (+{default_spread * 100:.2f}% spread). {rf_note}"
                if crp == 0.0
                else f"Includes {cr_name} CRP (+{crp * 100:.2f}%) and sovereign default spread (+{cds * 100:.2f}%). Synthetic rating {rating} (+{default_spread * 100:.2f}%). {rf_note}"
            ),
        ),
        rating_basis_note=rating_note,
    )


def _compute_roic_history(
    cik: str,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
    wacc_buildup: WACCBuildUp,
    guardrail_enabled: bool,
    guardrail_reason: str | None,
    statutory_tax_rate: float = STATUTORY_TAX_RATE,
) -> list[ROICYearResult]:
    results: list[ROICYearResult] = []
    target_years = sorted_years[-5:]
    wacc_val = wacc_buildup.wacc.value
    neg_ic_msg = (
        "Negative or zero invested capital (e.g., extreme negative working capital or accumulated deficit); "
        "standard ROIC is undefined."
    )

    for fy in target_years:
        if not guardrail_enabled:
            def _dis(name: str, label: str, unit: str = "pct", fmt: str = "percent") -> AuditedMetric:
                return AuditedMetric(
                    name=name,
                    label=label,
                    value=None,
                    unit=unit,
                    format_hint=fmt,
                    formula="Disabled by sector guardrail",
                    status="DISABLED_BY_GUARDRAIL",
                    rationale=guardrail_reason,
                    not_meaningful_reason=guardrail_reason,
                )

            results.append(
                ROICYearResult(
                    fiscal_year=fy,
                    status="DISABLED_BY_GUARDRAIL",
                    nopat=_dis("nopat", "NOPAT", "USD", "currency_billions"),
                    effective_tax_rate=_dis("effective_tax_rate", "Effective Tax Rate"),
                    total_debt=_dis("total_debt", "Total Debt", "USD", "currency_billions"),
                    excess_cash=_dis("excess_cash", "Excess Cash", "USD", "currency_billions"),
                    invested_capital=_dis("invested_capital", "Invested Capital", "USD", "currency_billions"),
                    avg_invested_capital=_dis("avg_invested_capital", "Avg Invested Capital", "USD", "currency_billions"),
                    roic=_dis("roic", "ROIC"),
                    wacc=_dis("wacc", "WACC"),
                    roic_wacc_spread=_dis("roic_wacc_spread", "ROIC - WACC Spread"),
                    economic_profit=_dis("economic_profit", "Economic Profit (EVA)", "USD", "currency_billions"),
                    not_meaningful_reason=guardrail_reason,
                )
            )
            continue

        curr = fy_index[fy]
        prev = fy_index.get(fy - 1, {})

        ebit_r = curr.get("operating_income")
        tax_r = curr.get("income_tax_expense")
        ebt_r = curr.get("pretax_income")
        eq_r = curr.get("stockholders_equity")

        etr, etr_note = compute_effective_tax_rate(tax_r, ebt_r, statutory_fallback=statutory_tax_rate)
        ebit = val_of(ebit_r)
        nopat = (ebit * (1.0 - etr)) if ebit is not None else None

        debt_t, debt_rows = compute_total_debt(curr)
        excess_t, _, cash_rows = compute_excess_cash(curr)
        eq_t = val_of(eq_r)
        ic_t = (
            ((debt_t or 0.0) + eq_t - (excess_t or 0.0))
            if eq_t is not None
            else None
        )

        # Prior year IC for average invested capital
        ic_p: float | None = None
        if prev:
            debt_p, _ = compute_total_debt(prev)
            excess_p, _, _ = compute_excess_cash(prev)
            eq_p = val_of(prev.get("stockholders_equity"))
            if eq_p is not None:
                ic_p = (debt_p or 0.0) + eq_p - (excess_p or 0.0)

        avg_ic = _avg_two(ic_t, ic_p)

        if avg_ic is None:
            roic, spread, eva, status, reason = None, None, None, "INCOMPLETE", "Invested Capital unavailable."
        elif avg_ic <= 0:
            roic, spread, eva, status, reason = None, None, None, "NOT_MEANINGFUL", neg_ic_msg
        else:
            roic = safe_div(nopat, avg_ic)
            spread = (roic - wacc_val) if (roic is not None and wacc_val is not None) else None
            eva = (spread * avg_ic) if spread is not None else None
            status = "OK" if roic is not None else "INCOMPLETE"
            reason = None

        results.append(
            ROICYearResult(
                fiscal_year=fy,
                status=status,  # type: ignore[arg-type]
                nopat=AuditedMetric(
                    name="nopat",
                    label="NOPAT",
                    value=nopat,
                    unit="USD",
                    format_hint="currency_billions",
                    formula="Operating Income * (1 - Effective Tax Rate) [GAAP EBIT already deducts SBC]",
                    inputs=[
                        row_to_input_provenance("operating_income", ebit_r, cik),
                        row_to_input_provenance("income_tax_expense", tax_r, cik),
                        row_to_input_provenance("pretax_income", ebt_r, cik),
                    ],
                    status="OK" if nopat is not None else "UNAVAILABLE",
                ),
                effective_tax_rate=AuditedMetric(
                    name="effective_tax_rate",
                    label="Effective Tax Rate",
                    value=etr,
                    unit="pct",
                    format_hint="percent",
                    formula=f"clamp(Income Tax / Pretax Income, 0%, 35%) else {statutory_tax_rate * 100:.0f}%",
                    status="OK",
                    rationale=etr_note,
                ),
                total_debt=AuditedMetric(
                    name="total_debt",
                    label="Total Debt (incl. Leases)",
                    value=debt_t,
                    unit="USD",
                    format_hint="currency_billions",
                    formula="Short-Term Debt + Long-Term Debt + Operating Lease Liability",
                    inputs=[row_to_input_provenance(r["canonical_metric"], r, cik) for r in debt_rows],
                    status="OK" if debt_t is not None else "UNAVAILABLE",
                ),
                excess_cash=AuditedMetric(
                    name="excess_cash",
                    label="Excess Cash",
                    value=excess_t,
                    unit="USD",
                    format_hint="currency_billions",
                    formula="max(0, Cash + ST Investments - 2% * Revenue)",
                    inputs=[row_to_input_provenance(r["canonical_metric"], r, cik) for r in cash_rows],
                    status="OK" if excess_t is not None else "UNAVAILABLE",
                ),
                invested_capital=AuditedMetric(
                    name="invested_capital",
                    label="Invested Capital",
                    value=ic_t,
                    unit="USD",
                    format_hint="currency_billions",
                    formula="Total Debt + Stockholders' Equity - Excess Cash",
                    inputs=[row_to_input_provenance("stockholders_equity", eq_r, cik)],
                    status="NOT_MEANINGFUL" if (ic_t is not None and ic_t <= 0) else ("OK" if ic_t is not None else "UNAVAILABLE"),
                    not_meaningful_reason=neg_ic_msg if (ic_t is not None and ic_t <= 0) else None,
                ),
                avg_invested_capital=AuditedMetric(
                    name="avg_invested_capital",
                    label="Average Invested Capital",
                    value=avg_ic,
                    unit="USD",
                    format_hint="currency_billions",
                    formula="(IC_t + IC_{t-1}) / 2",
                    status="NOT_MEANINGFUL" if (avg_ic is not None and avg_ic <= 0) else ("OK" if avg_ic is not None else "UNAVAILABLE"),
                    not_meaningful_reason=neg_ic_msg if (avg_ic is not None and avg_ic <= 0) else None,
                ),
                roic=AuditedMetric(
                    name="roic",
                    label="ROIC",
                    value=roic,
                    unit="pct",
                    format_hint="percent",
                    formula="NOPAT / Average Invested Capital",
                    status=status,  # type: ignore[arg-type]
                    not_meaningful_reason=reason,
                    rationale="GAAP NOPAT already deducts SBC — never double-counted.",
                ),
                wacc=wacc_buildup.wacc,
                roic_wacc_spread=AuditedMetric(
                    name="roic_wacc_spread",
                    label="ROIC - WACC Spread",
                    value=spread,
                    unit="pct",
                    format_hint="percent",
                    formula="ROIC - WACC",
                    status=status if spread is not None else ("NOT_MEANINGFUL" if reason else "UNAVAILABLE"),  # type: ignore[arg-type]
                    not_meaningful_reason=reason,
                ),
                economic_profit=AuditedMetric(
                    name="economic_profit",
                    label="Economic Profit (EVA)",
                    value=eva,
                    unit="USD",
                    format_hint="currency_billions",
                    formula="(ROIC - WACC) * Average Invested Capital",
                    status=status if eva is not None else ("NOT_MEANINGFUL" if reason else "UNAVAILABLE"),  # type: ignore[arg-type]
                    not_meaningful_reason=reason,
                ),
                not_meaningful_reason=reason,
            )
        )
    return results


def _compute_ccc_history(
    cik: str,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
) -> list[CCCYearResult]:
    results: list[CCCYearResult] = []
    for fy in sorted_years[-5:]:
        curr = fy_index[fy]
        prev = fy_index.get(fy - 1, {})

        ar_avg = _avg_two(val_of(curr.get("accounts_receivable")), val_of(prev.get("accounts_receivable")))
        inv_avg = _avg_two(val_of(curr.get("inventory")), val_of(prev.get("inventory")))
        ap_avg = _avg_two(val_of(curr.get("accounts_payable")), val_of(prev.get("accounts_payable")))
        rev = val_of(curr.get("revenue"))
        cogs = val_of(curr.get("cost_of_revenue"))

        dso = (ar_avg / rev * 365.0) if (ar_avg is not None and rev is not None and rev > 0) else None
        dio = (inv_avg / cogs * 365.0) if (inv_avg is not None and cogs is not None and cogs > 0) else None
        dpo = (ap_avg / cogs * 365.0) if (ap_avg is not None and cogs is not None and cogs > 0) else None
        ccc = (dio + dso - dpo) if None not in (dio, dso, dpo) else None

        results.append(
            CCCYearResult(
                fiscal_year=fy,
                status="OK" if ccc is not None else "INCOMPLETE",
                dso=AuditedMetric(
                    name="dso",
                    label="DSO",
                    value=dso,
                    unit="days",
                    format_hint="days",
                    formula="(Avg AR / Revenue) * 365",
                    inputs=[
                        row_to_input_provenance("accounts_receivable (t)", curr.get("accounts_receivable"), cik),
                        row_to_input_provenance("revenue", curr.get("revenue"), cik),
                    ],
                    status="OK" if dso is not None else "UNAVAILABLE",
                ),
                dio=AuditedMetric(
                    name="dio",
                    label="DIO",
                    value=dio,
                    unit="days",
                    format_hint="days",
                    formula="(Avg Inventory / COGS) * 365",
                    inputs=[
                        row_to_input_provenance("inventory (t)", curr.get("inventory"), cik),
                        row_to_input_provenance("cost_of_revenue", curr.get("cost_of_revenue"), cik),
                    ],
                    status="OK" if dio is not None else "UNAVAILABLE",
                ),
                dpo=AuditedMetric(
                    name="dpo",
                    label="DPO",
                    value=dpo,
                    unit="days",
                    format_hint="days",
                    formula="(Avg AP / COGS) * 365",
                    inputs=[
                        row_to_input_provenance("accounts_payable (t)", curr.get("accounts_payable"), cik),
                        row_to_input_provenance("cost_of_revenue", curr.get("cost_of_revenue"), cik),
                    ],
                    status="OK" if dpo is not None else "UNAVAILABLE",
                ),
                ccc=AuditedMetric(
                    name="ccc",
                    label="Cash Conversion Cycle",
                    value=ccc,
                    unit="days",
                    format_hint="days",
                    formula="DIO + DSO - DPO",
                    status="OK" if ccc is not None else "INCOMPLETE",
                ),
            )
        )
    return results


def compute_capital_allocation(
    company: dict[str, Any],
    fy_index: dict[int, dict[str, dict[str, Any]]],
    ttm_index: dict[str, dict[str, Any]],
    sorted_years: list[int],
    dgs10_pct: float | None,
    dgs10_date: str | None,
    market_cap: float | None,
    raw_beta: float | None,
    erp: float = DEFAULT_ERP,
    deduct_sbc: bool = False,
) -> CapitalAllocationResponse:
    """Compute Pillar 2 Capital Allocation, ROIC vs. WACC, EVA, and CCC."""
    cik = company["cik"]
    sic = company.get("sic")
    sector = company["sector_category"]
    guardrails = build_guardrail_statuses(sector, sic)
    roic_guard = guardrails["standard_roic_wacc"]

    country = str(company.get("country") or "US")
    cr = get_country_risk(country)
    stat_tax = float(cr["statutory_tax_rate"])

    scorecard = _build_scorecard(cik, fy_index, sorted_years)
    wacc_buildup = compute_wacc_buildup(
        cik=cik,
        fy_index=fy_index,
        ttm_index=ttm_index,
        sorted_years=sorted_years,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        market_cap=market_cap,
        raw_beta=raw_beta,
        erp=erp,
        guardrail_enabled=roic_guard.enabled,
        guardrail_reason=roic_guard.reason,
        country=country,
    )
    roic_history = _compute_roic_history(
        cik=cik,
        fy_index=fy_index,
        sorted_years=sorted_years,
        wacc_buildup=wacc_buildup,
        guardrail_enabled=roic_guard.enabled,
        guardrail_reason=roic_guard.reason,
        statutory_tax_rate=stat_tax,
    )
    ccc_history = _compute_ccc_history(cik, fy_index, sorted_years)

    sbc_note = (
        "GAAP Operating Income (EBIT) and NOPAT already deduct Stock-Based Compensation as an expense. "
        "ROIC and EVA do NOT subtract SBC a second time (zero double-counting)."
    )

    return CapitalAllocationResponse(
        ticker=company["ticker"],
        cik=cik,
        sector_category=sector,
        sic=sic,
        deduct_sbc=deduct_sbc,
        sbc_accounting_note=sbc_note,
        guardrails=guardrails,
        scorecard=scorecard,
        wacc_buildup=wacc_buildup,
        roic_history=roic_history,
        ccc_history=ccc_history,
    )
