"""Pillar 1 — Earnings Quality & Forensic Accounting engine (pure, deterministic)."""

from __future__ import annotations

from typing import Any

from app.analytics._helpers import (
    build_guardrail_statuses,
    row_to_input_provenance,
    safe_div,
    val_of,
)
from app.schemas.analytics import (
    AltmanZResult,
    AuditedMetric,
    BeneishComponent,
    BeneishYearResult,
    CashConversionBridgeResult,
    DuPontYearResult,
    ForensicsResponse,
    InputProvenance,
    ModelGuardrailStatus,
    PiotroskiResult,
    PiotroskiSignal,
    WaterfallStep,
)


def _avg_two(curr: float | None, prev: float | None) -> float | None:
    if curr is not None and prev is not None:
        return (curr + prev) / 2.0
    return curr


def _build_cash_conversion_bridge(
    cik: str,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
    deduct_sbc: bool,
    guardrail: ModelGuardrailStatus,
) -> CashConversionBridgeResult | None:
    if not sorted_years:
        return None
    fy = sorted_years[-1]
    yf = fy_index[fy]

    rev_r = yf.get("revenue")
    ni_r = yf.get("net_income")
    da_r = yf.get("depreciation_and_amortization")
    sbc_r = yf.get("stock_based_compensation")
    ocf_r = yf.get("operating_cash_flow")
    capex_r = yf.get("capex")

    rev = val_of(rev_r)
    ni = val_of(ni_r)
    da = val_of(da_r)
    sbc = val_of(sbc_r)
    ocf = val_of(ocf_r)
    capex = val_of(capex_r)

    other_wc: float | None = None
    other_note = "OCF - Net Income - D&A - SBC"
    if ocf is not None and ni is not None:
        other_wc = ocf - ni - (da or 0.0) - (sbc or 0.0)
        missing_parts = [name for name, val in (("D&A", da), ("SBC", sbc)) if val is None]
        if missing_parts:
            other_note += f" (excludes missing: {', '.join(missing_parts)})"

    std_fcf = (ocf - capex) if (ocf is not None and capex is not None) else None
    fcf_ex_sbc = (std_fcf - sbc) if (std_fcf is not None and sbc is not None) else None
    fcf_margin = safe_div(std_fcf, rev)
    fcf_margin_ex_sbc = safe_div(fcf_ex_sbc, rev)
    fcf_conv = safe_div(std_fcf, ni) if (ni is not None and ni > 0) else None
    fcf_conv_ex_sbc = safe_div(fcf_ex_sbc, ni) if (ni is not None and ni > 0) else None
    sbc_pct_ocf = safe_div(sbc, ocf) if (ocf is not None and ocf > 0) else None

    steps: list[WaterfallStep] = [
        WaterfallStep(
            key="net_income",
            label="Net Income",
            value=ni,
            step_type="base",
            formula="GAAP Net Income",
            inputs=[row_to_input_provenance("net_income", ni_r, cik)],
        ),
        WaterfallStep(
            key="da",
            label="D&A",
            value=da,
            step_type="add",
            formula="+ Depreciation & Amortization (non-cash)",
            inputs=[row_to_input_provenance("depreciation_and_amortization", da_r, cik)],
        ),
        WaterfallStep(
            key="sbc",
            label="Stock-Based Comp",
            value=sbc,
            step_type="add",
            formula="+ Stock-Based Compensation (non-cash addback in OCF)",
            inputs=[row_to_input_provenance("stock_based_compensation", sbc_r, cik)],
        ),
        WaterfallStep(
            key="other_wc",
            label="Other Non-Cash & WC",
            value=other_wc,
            step_type="add",
            formula=other_note,
            inputs=[
                row_to_input_provenance("operating_cash_flow", ocf_r, cik),
                row_to_input_provenance("net_income", ni_r, cik),
                row_to_input_provenance("depreciation_and_amortization", da_r, cik),
                row_to_input_provenance("stock_based_compensation", sbc_r, cik),
            ],
        ),
        WaterfallStep(
            key="ocf",
            label="Operating Cash Flow",
            value=ocf,
            step_type="subtotal",
            formula="Net Cash Provided by Operating Activities",
            inputs=[row_to_input_provenance("operating_cash_flow", ocf_r, cik)],
        ),
        WaterfallStep(
            key="capex",
            label="CapEx",
            value=(-capex if capex is not None else None),
            step_type="subtract",
            formula="- Capital Expenditures",
            inputs=[row_to_input_provenance("capex", capex_r, cik)],
        ),
        WaterfallStep(
            key="standard_fcf",
            label="Standard FCF",
            value=std_fcf,
            step_type="subtotal" if deduct_sbc else "total",
            formula="OCF - CapEx",
            inputs=[
                row_to_input_provenance("operating_cash_flow", ocf_r, cik),
                row_to_input_provenance("capex", capex_r, cik),
            ],
        ),
    ]

    if deduct_sbc:
        steps.extend(
            [
                WaterfallStep(
                    key="sbc_deduction",
                    label="Less: SBC (Dilution Cost)",
                    value=(-sbc if sbc is not None else None),
                    step_type="subtract",
                    formula="- Stock-Based Compensation (economic expense adjustment)",
                    inputs=[row_to_input_provenance("stock_based_compensation", sbc_r, cik)],
                ),
                WaterfallStep(
                    key="fcf_ex_sbc",
                    label="FCF ex-SBC",
                    value=fcf_ex_sbc,
                    step_type="total",
                    formula="Standard FCF - Stock-Based Compensation",
                    inputs=[
                        row_to_input_provenance("operating_cash_flow", ocf_r, cik),
                        row_to_input_provenance("capex", capex_r, cik),
                        row_to_input_provenance("stock_based_compensation", sbc_r, cik),
                    ],
                ),
            ]
        )

    fcf_inputs = [
        row_to_input_provenance("operating_cash_flow", ocf_r, cik),
        row_to_input_provenance("capex", capex_r, cik),
    ]
    sbc_inputs = fcf_inputs + [row_to_input_provenance("stock_based_compensation", sbc_r, cik)]

    return CashConversionBridgeResult(
        status="OK" if std_fcf is not None else "INCOMPLETE",
        guardrail_note=guardrail.reason,
        fiscal_year=fy,
        fiscal_period="FY",
        deduct_sbc=deduct_sbc,
        steps=steps,
        standard_fcf=AuditedMetric(
            name="standard_fcf",
            label="Standard Free Cash Flow",
            value=std_fcf,
            unit="USD",
            format_hint="currency_billions",
            formula="OCF - CapEx",
            inputs=fcf_inputs,
            status="OK" if std_fcf is not None else "UNAVAILABLE",
            rationale="Standard GAAP-derived Free Cash Flow before adjusting for non-cash SBC dilution.",
        ),
        fcf_ex_sbc=AuditedMetric(
            name="fcf_ex_sbc",
            label="FCF ex-SBC",
            value=fcf_ex_sbc,
            unit="USD",
            format_hint="currency_billions",
            formula="OCF - CapEx - Stock-Based Compensation",
            inputs=sbc_inputs,
            status="OK" if fcf_ex_sbc is not None else "UNAVAILABLE",
            rationale=(
                "Economic Free Cash Flow treating Stock-Based Compensation as a real shareholder dilution expense. "
                "Note: GAAP EBIT/NOPAT already deducts SBC, so SBC is NEVER subtracted a second time from NOPAT."
            ),
        ),
        fcf_margin=AuditedMetric(
            name="fcf_margin",
            label="Standard FCF Margin",
            value=fcf_margin,
            unit="pct",
            format_hint="percent",
            formula="(OCF - CapEx) / Revenue",
            inputs=fcf_inputs + [row_to_input_provenance("revenue", rev_r, cik)],
            status="OK" if fcf_margin is not None else "UNAVAILABLE",
        ),
        fcf_margin_ex_sbc=AuditedMetric(
            name="fcf_margin_ex_sbc",
            label="FCF Margin ex-SBC",
            value=fcf_margin_ex_sbc,
            unit="pct",
            format_hint="percent",
            formula="(OCF - CapEx - SBC) / Revenue",
            inputs=sbc_inputs + [row_to_input_provenance("revenue", rev_r, cik)],
            status="OK" if fcf_margin_ex_sbc is not None else "UNAVAILABLE",
        ),
        fcf_conversion_pct=AuditedMetric(
            name="fcf_conversion_pct",
            label="FCF / Net Income",
            value=fcf_conv,
            unit="pct",
            format_hint="percent",
            formula="(OCF - CapEx) / Net Income (when NI > 0)",
            inputs=fcf_inputs + [row_to_input_provenance("net_income", ni_r, cik)],
            status="OK" if fcf_conv is not None else "NOT_MEANINGFUL",
            not_meaningful_reason="Net Income <= 0 or FCF unavailable." if fcf_conv is None else None,
        ),
        fcf_conversion_ex_sbc_pct=AuditedMetric(
            name="fcf_conversion_ex_sbc_pct",
            label="FCF ex-SBC / Net Income",
            value=fcf_conv_ex_sbc,
            unit="pct",
            format_hint="percent",
            formula="(OCF - CapEx - Stock-Based Compensation) / Net Income (when NI > 0)",
            inputs=sbc_inputs + [row_to_input_provenance("net_income", ni_r, cik)],
            status="OK" if fcf_conv_ex_sbc is not None else "NOT_MEANINGFUL",
            not_meaningful_reason="Net Income <= 0 or FCF ex-SBC unavailable." if fcf_conv_ex_sbc is None else None,
            rationale="Economic cash conversion after treating Stock-Based Compensation as a real dilution expense.",
        ),
        sbc_pct_of_ocf=AuditedMetric(
            name="sbc_pct_of_ocf",
            label="SBC % of OCF",
            value=sbc_pct_ocf,
            unit="pct",
            format_hint="percent",
            formula="Stock-Based Compensation / Operating Cash Flow (when OCF > 0)",
            inputs=[
                row_to_input_provenance("stock_based_compensation", sbc_r, cik),
                row_to_input_provenance("operating_cash_flow", ocf_r, cik),
            ],
            status="OK" if sbc_pct_ocf is not None else "NOT_MEANINGFUL",
            interpretation=(
                "High SBC reliance (>20% of OCF)" if (sbc_pct_ocf is not None and sbc_pct_ocf > 0.20) else "Normal"
            )
            if sbc_pct_ocf is not None
            else None,
        ),
    )


def _build_sloan_accruals(
    cik: str,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
) -> AuditedMetric:
    if not sorted_years:
        return AuditedMetric(
            name="sloan_accruals",
            label="Sloan Accruals Ratio",
            value=None,
            unit="ratio",
            format_hint="percent",
            formula="(Net Income - OCF) / Average Total Assets",
            status="UNAVAILABLE",
            rationale="Insufficient SEC data.",
        )
    fy = sorted_years[-1]
    curr = fy_index[fy]
    prev = fy_index.get(fy - 1, {})

    ni_r = curr.get("net_income")
    ocf_r = curr.get("operating_cash_flow")
    ta_r = curr.get("total_assets")
    ta_prev_r = prev.get("total_assets")

    ni = val_of(ni_r)
    ocf = val_of(ocf_r)
    avg_ta = _avg_two(val_of(ta_r), val_of(ta_prev_r))
    ratio = safe_div((ni - ocf) if (ni is not None and ocf is not None) else None, avg_ta)

    status = "UNAVAILABLE"
    interp = None
    if ratio is not None:
        if ratio > 0.10:
            status = "CAUTION"
            interp = "Elevated accruals (>10%): earnings rely heavily on non-cash items."
        elif ratio < -0.10:
            status = "STRONG"
            interp = "Strong cash backing: cash flow substantially exceeds reported earnings."
        else:
            status = "OK"
            interp = "Normal accrual band (-10% to +10%)."

    return AuditedMetric(
        name="sloan_accruals",
        label="Sloan Accruals Ratio",
        value=ratio,
        unit="ratio",
        format_hint="percent",
        formula="(Net Income - OCF) / Average Total Assets",
        inputs=[
            row_to_input_provenance("net_income", ni_r, cik),
            row_to_input_provenance("operating_cash_flow", ocf_r, cik),
            row_to_input_provenance("total_assets (t)", ta_r, cik),
            row_to_input_provenance("total_assets (t-1)", ta_prev_r, cik),
        ],
        status=status,  # type: ignore[arg-type]
        interpretation=interp,
        rationale="Lower/negative accruals indicate higher cash-backed earnings quality; >10% flags caution.",
    )


def _compute_beneish_year(
    cik: str,
    curr_year: int,
    curr: dict[str, dict[str, Any]],
    prev: dict[str, dict[str, Any]],
) -> BeneishYearResult:
    def _v(d: dict[str, dict[str, Any]], k: str) -> float | None:
        return val_of(d.get(k))

    def _r(d: dict[str, dict[str, Any]], k: str) -> dict[str, Any] | None:
        return d.get(k)

    rev_t, rev_p = _v(curr, "revenue"), _v(prev, "revenue")
    ar_t, ar_p = _v(curr, "accounts_receivable"), _v(prev, "accounts_receivable")
    gp_t, gp_p = _v(curr, "gross_profit"), _v(prev, "gross_profit")
    ca_t, ca_p = _v(curr, "current_assets"), _v(prev, "current_assets")
    ppe_t, ppe_p = _v(curr, "ppe_net"), _v(prev, "ppe_net")
    ta_t, ta_p = _v(curr, "total_assets"), _v(prev, "total_assets")
    da_t, da_p = _v(curr, "depreciation_and_amortization"), _v(prev, "depreciation_and_amortization")
    sga_t, sga_p = _v(curr, "sga_expense"), _v(prev, "sga_expense")
    ltd_t, ltd_p = _v(curr, "long_term_debt"), _v(prev, "long_term_debt")
    cl_t, cl_p = _v(curr, "current_liabilities"), _v(prev, "current_liabilities")
    ebit_t = _v(curr, "operating_income")
    ni_t = _v(curr, "net_income")
    ocf_t = _v(curr, "operating_cash_flow")

    dsri = safe_div(safe_div(ar_t, rev_t), safe_div(ar_p, rev_p))
    gmi = safe_div(safe_div(gp_p, rev_p), safe_div(gp_t, rev_t))

    aq_t = (1.0 - (ca_t + ppe_t) / ta_t) if None not in (ca_t, ppe_t, ta_t) and ta_t != 0 else None
    aq_p = (1.0 - (ca_p + ppe_p) / ta_p) if None not in (ca_p, ppe_p, ta_p) and ta_p != 0 else None
    aqi = safe_div(aq_t, aq_p)

    sgi = safe_div(rev_t, rev_p)

    dep_rate_t = safe_div(da_t, (da_t + ppe_t) if None not in (da_t, ppe_t) else None)
    dep_rate_p = safe_div(da_p, (da_p + ppe_p) if None not in (da_p, ppe_p) else None)
    depi = safe_div(dep_rate_p, dep_rate_t)

    sgai = safe_div(safe_div(sga_t, rev_t), safe_div(sga_p, rev_p))

    lev_t = safe_div((ltd_t + cl_t) if None not in (ltd_t, cl_t) else None, ta_t)
    lev_p = safe_div((ltd_p + cl_p) if None not in (ltd_p, cl_p) else None, ta_p)
    lvgi = safe_div(lev_t, lev_p)

    tata = safe_div((ni_t - ocf_t) if None not in (ni_t, ocf_t) else None, ta_t)

    components = [
        BeneishComponent(
            key="DSRI",
            label="Days Sales in Receivables Index",
            value=dsri,
            formula="(AR_t / Rev_t) / (AR_{t-1} / Rev_{t-1})",
            inputs=[
                row_to_input_provenance("AR (t)", _r(curr, "accounts_receivable"), cik),
                row_to_input_provenance("Rev (t)", _r(curr, "revenue"), cik),
                row_to_input_provenance("AR (t-1)", _r(prev, "accounts_receivable"), cik),
                row_to_input_provenance("Rev (t-1)", _r(prev, "revenue"), cik),
            ],
        ),
        BeneishComponent(
            key="GMI",
            label="Gross Margin Index",
            value=gmi,
            formula="(GP_{t-1} / Rev_{t-1}) / (GP_t / Rev_t)",
            inputs=[
                row_to_input_provenance("GP (t)", _r(curr, "gross_profit"), cik),
                row_to_input_provenance("GP (t-1)", _r(prev, "gross_profit"), cik),
                row_to_input_provenance("Rev (t)", _r(curr, "revenue"), cik),
                row_to_input_provenance("Rev (t-1)", _r(prev, "revenue"), cik),
            ],
        ),
        BeneishComponent(
            key="AQI",
            label="Asset Quality Index",
            value=aqi,
            formula="[1 - (CA_t + PPE_t) / TA_t] / [1 - (CA_{t-1} + PPE_{t-1}) / TA_{t-1}]",
            inputs=[
                row_to_input_provenance("CA (t)", _r(curr, "current_assets"), cik),
                row_to_input_provenance("PPE (t)", _r(curr, "ppe_net"), cik),
                row_to_input_provenance("TA (t)", _r(curr, "total_assets"), cik),
                row_to_input_provenance("CA (t-1)", _r(prev, "current_assets"), cik),
                row_to_input_provenance("PPE (t-1)", _r(prev, "ppe_net"), cik),
                row_to_input_provenance("TA (t-1)", _r(prev, "total_assets"), cik),
            ],
        ),
        BeneishComponent(
            key="SGI",
            label="Sales Growth Index",
            value=sgi,
            formula="Rev_t / Rev_{t-1}",
            inputs=[
                row_to_input_provenance("Rev (t)", _r(curr, "revenue"), cik),
                row_to_input_provenance("Rev (t-1)", _r(prev, "revenue"), cik),
            ],
        ),
        BeneishComponent(
            key="DEPI",
            label="Depreciation Index",
            value=depi,
            formula="[Dep_{t-1} / (Dep_{t-1} + PPE_{t-1})] / [Dep_t / (Dep_t + PPE_t)]",
            inputs=[
                row_to_input_provenance("D&A (t)", _r(curr, "depreciation_and_amortization"), cik),
                row_to_input_provenance("PPE (t)", _r(curr, "ppe_net"), cik),
                row_to_input_provenance("D&A (t-1)", _r(prev, "depreciation_and_amortization"), cik),
                row_to_input_provenance("PPE (t-1)", _r(prev, "ppe_net"), cik),
            ],
        ),
        BeneishComponent(
            key="SGAI",
            label="SG&A Index",
            value=sgai,
            formula="(SGA_t / Rev_t) / (SGA_{t-1} / Rev_{t-1})",
            inputs=[
                row_to_input_provenance("SGA (t)", _r(curr, "sga_expense"), cik),
                row_to_input_provenance("SGA (t-1)", _r(prev, "sga_expense"), cik),
                row_to_input_provenance("Rev (t)", _r(curr, "revenue"), cik),
                row_to_input_provenance("Rev (t-1)", _r(prev, "revenue"), cik),
            ],
        ),
        BeneishComponent(
            key="LVGI",
            label="Leverage Index",
            value=lvgi,
            formula="[(LTD_t + CL_t) / TA_t] / [(LTD_{t-1} + CL_{t-1}) / TA_{t-1}]",
            inputs=[
                row_to_input_provenance("LTD (t)", _r(curr, "long_term_debt"), cik),
                row_to_input_provenance("CL (t)", _r(curr, "current_liabilities"), cik),
                row_to_input_provenance("TA (t)", _r(curr, "total_assets"), cik),
                row_to_input_provenance("LTD (t-1)", _r(prev, "long_term_debt"), cik),
                row_to_input_provenance("CL (t-1)", _r(prev, "current_liabilities"), cik),
                row_to_input_provenance("TA (t-1)", _r(prev, "total_assets"), cik),
            ],
        ),
        BeneishComponent(
            key="TATA",
            label="Total Accruals to Total Assets",
            value=tata,
            formula="(Net Income_t - OCF_t) / TA_t",
            inputs=[
                row_to_input_provenance("NI (t)", _r(curr, "net_income"), cik),
                row_to_input_provenance("OCF (t)", _r(curr, "operating_cash_flow"), cik),
                row_to_input_provenance("TA (t)", _r(curr, "total_assets"), cik),
            ],
        ),
    ]

    missing = [c.key for c in components if c.value is None]
    formula = (
        "-4.84 + 0.92*DSRI + 0.528*GMI + 0.404*AQI + 0.892*SGI "
        "+ 0.115*DEPI - 0.172*SGAI + 4.679*TATA - 0.327*LVGI"
    )
    if missing:
        return BeneishYearResult(
            fiscal_year=curr_year,
            status="INCOMPLETE",
            m_score=AuditedMetric(
                name="beneish_m_score",
                label="Beneish M-Score",
                value=None,
                unit="score",
                format_hint="decimal_2",
                formula=formula,
                status="INCOMPLETE",
                interpretation=f"Incomplete: missing {', '.join(missing)}.",
                rationale="All 8 variables are required; missing components are never silently defaulted to 0.",
                not_meaningful_reason=f"Missing Beneish components: {', '.join(missing)}.",
            ),
            components=components,
            missing_components=missing,
        )

    assert None not in (dsri, gmi, aqi, sgi, depi, sgai, lvgi, tata)
    m = (
        -4.84
        + 0.92 * dsri  # type: ignore[operator]
        + 0.528 * gmi  # type: ignore[operator]
        + 0.404 * aqi  # type: ignore[operator]
        + 0.892 * sgi  # type: ignore[operator]
        + 0.115 * depi  # type: ignore[operator]
        - 0.172 * sgai  # type: ignore[operator]
        + 4.679 * tata  # type: ignore[operator]
        - 0.327 * lvgi  # type: ignore[operator]
    )
    if m > -1.78:
        status = "ELEVATED_RISK"
        interp = "Above -1.78 threshold: elevated earnings manipulation risk flag."
    else:
        status = "SAFE"
        interp = "At or below -1.78 threshold: unlikely manipulator profile."

    return BeneishYearResult(
        fiscal_year=curr_year,
        status=status,  # type: ignore[arg-type]
        m_score=AuditedMetric(
            name="beneish_m_score",
            label="Beneish M-Score",
            value=m,
            unit="score",
            format_hint="decimal_2",
            formula=formula,
            inputs=[
                InputProvenance(label=c.key, value=c.value, source="DERIVED", formula_note=c.formula)
                for c in components
            ],
            status=status,  # type: ignore[arg-type]
            interpretation=interp,
            rationale="8-variable probabilistic earnings-quality screen (threshold: > -1.78 = elevated risk).",
        ),
        components=components,
        missing_components=[],
    )


def _compute_piotroski(
    cik: str,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
) -> PiotroskiResult:
    if not sorted_years:
        return PiotroskiResult(
            fiscal_year=None,
            status="UNAVAILABLE",
            score=AuditedMetric(
                name="piotroski_f_score",
                label="Piotroski F-Score",
                value=None,
                unit="score",
                format_hint="integer",
                formula="Sum of 9 binary fundamental signals (0-9)",
                status="UNAVAILABLE",
            ),
            max_possible_score=9,
            evaluated_signals=0,
            signals=[],
        )

    fy = sorted_years[-1]
    curr = fy_index[fy]
    prev = fy_index.get(fy - 1, {})
    prev2 = fy_index.get(fy - 2, {})

    def _v(d: dict[str, dict[str, Any]], k: str) -> float | None:
        return val_of(d.get(k))

    def _r(d: dict[str, dict[str, Any]], k: str) -> dict[str, Any] | None:
        return d.get(k)

    ni_t, ni_p = _v(curr, "net_income"), _v(prev, "net_income")
    ocf_t = _v(curr, "operating_cash_flow")
    ta_t, ta_p, ta_p2 = _v(curr, "total_assets"), _v(prev, "total_assets"), _v(prev2, "total_assets")
    ltd_t, ltd_p = _v(curr, "long_term_debt"), _v(prev, "long_term_debt")
    ca_t, ca_p = _v(curr, "current_assets"), _v(prev, "current_assets")
    cl_t, cl_p = _v(curr, "current_liabilities"), _v(prev, "current_liabilities")
    sh_t, sh_p = _v(curr, "diluted_shares"), _v(prev, "diluted_shares")
    sh_t_r, sh_p_r = _r(curr, "diluted_shares"), _r(prev, "diluted_shares")
    gp_t, gp_p = _v(curr, "gross_profit"), _v(prev, "gross_profit")
    rev_t, rev_p = _v(curr, "revenue"), _v(prev, "revenue")

    avg_ta_t = _avg_two(ta_t, ta_p)
    avg_ta_p = _avg_two(ta_p, ta_p2)
    roa_t = safe_div(ni_t, avg_ta_t)
    roa_p = safe_div(ni_p, avg_ta_p)

    ltd_ratio_t = safe_div(ltd_t, ta_t)
    ltd_ratio_p = safe_div(ltd_p, ta_p)
    cr_t = safe_div(ca_t, cl_t)
    cr_p = safe_div(ca_p, cl_p)
    gm_t = safe_div(gp_t, rev_t)
    gm_p = safe_div(gp_p, rev_p)
    at_t = safe_div(rev_t, avg_ta_t)
    at_p = safe_div(rev_p, avg_ta_p)

    def _sig(
        key: str,
        category: str,
        label: str,
        passed: bool | None,
        curr_val: float | None,
        prev_val: float | None,
        formula: str,
        inputs: list[InputProvenance],
        note: str | None = None,
    ) -> PiotroskiSignal:
        st = "MISSING_DATA" if passed is None else ("PASS" if passed else "FAIL")
        return PiotroskiSignal(
            key=key,
            category=category,  # type: ignore[arg-type]
            label=label,
            passed=passed,
            status=st,  # type: ignore[arg-type]
            current_value=curr_val,
            prior_value=prev_val,
            formula=formula,
            note=note,
            inputs=inputs,
        )

    # Split-adjustment warning guard on diluted_shares
    split_note_t = str((sh_t_r or {}).get("formula_note") or "")
    split_note_p = str((sh_p_r or {}).get("formula_note") or "")
    has_split_warning = ("split_adjustment_warning" in split_note_t) or ("split_adjustment_warning" in split_note_p)

    if has_split_warning:
        dilution_signal = PiotroskiSignal(
            key="no_dilution",
            category="LEVERAGE_LIQUIDITY",
            label="No Share Dilution",
            passed=None,
            status="WARNING_SPLIT_UNADJUSTED",
            current_value=sh_t,
            prior_value=sh_p,
            formula="Diluted Shares_t <= Diluted Shares_{t-1}",
            note=(
                "Flagged transparently due to split_adjustment_warning on diluted_shares; "
                "avoided false negative from pre-split historical share counts."
            ),
            inputs=[
                row_to_input_provenance("diluted_shares (t)", sh_t_r, cik),
                row_to_input_provenance("diluted_shares (t-1)", sh_p_r, cik),
            ],
        )
    else:
        dilution_signal = _sig(
            "no_dilution",
            "LEVERAGE_LIQUIDITY",
            "No Share Dilution",
            (sh_t <= sh_p) if (sh_t is not None and sh_p is not None) else None,
            sh_t,
            sh_p,
            "Diluted Shares_t <= Diluted Shares_{t-1}",
            [
                row_to_input_provenance("diluted_shares (t)", sh_t_r, cik),
                row_to_input_provenance("diluted_shares (t-1)", sh_p_r, cik),
            ],
        )

    signals = [
        _sig(
            "positive_ni",
            "PROFITABILITY",
            "Positive Net Income",
            (ni_t > 0) if ni_t is not None else None,
            ni_t,
            None,
            "Net Income_t > 0",
            [row_to_input_provenance("net_income", _r(curr, "net_income"), cik)],
        ),
        _sig(
            "positive_ocf",
            "PROFITABILITY",
            "Positive Operating Cash Flow",
            (ocf_t > 0) if ocf_t is not None else None,
            ocf_t,
            None,
            "OCF_t > 0",
            [row_to_input_provenance("operating_cash_flow", _r(curr, "operating_cash_flow"), cik)],
        ),
        _sig(
            "delta_roa",
            "PROFITABILITY",
            "Improving ROA",
            (roa_t > roa_p) if (roa_t is not None and roa_p is not None) else None,
            roa_t,
            roa_p,
            "ROA_t > ROA_{t-1} where ROA = NI / Avg Total Assets",
            [
                row_to_input_provenance("net_income (t)", _r(curr, "net_income"), cik),
                row_to_input_provenance("total_assets (t)", _r(curr, "total_assets"), cik),
                row_to_input_provenance("net_income (t-1)", _r(prev, "net_income"), cik),
                row_to_input_provenance("total_assets (t-1)", _r(prev, "total_assets"), cik),
            ],
        ),
        _sig(
            "accruals_quality",
            "PROFITABILITY",
            "Cash Flow Exceeds Net Income",
            (ocf_t > ni_t) if (ocf_t is not None and ni_t is not None) else None,
            ocf_t,
            ni_t,
            "OCF_t > Net Income_t",
            [
                row_to_input_provenance("operating_cash_flow", _r(curr, "operating_cash_flow"), cik),
                row_to_input_provenance("net_income", _r(curr, "net_income"), cik),
            ],
        ),
        _sig(
            "lower_leverage",
            "LEVERAGE_LIQUIDITY",
            "Decreasing Long-Term Debt / Assets",
            (ltd_ratio_t < ltd_ratio_p)
            if (ltd_ratio_t is not None and ltd_ratio_p is not None)
            else None,
            ltd_ratio_t,
            ltd_ratio_p,
            "(LTD_t / TA_t) < (LTD_{t-1} / TA_{t-1})",
            [
                row_to_input_provenance("long_term_debt (t)", _r(curr, "long_term_debt"), cik),
                row_to_input_provenance("total_assets (t)", _r(curr, "total_assets"), cik),
                row_to_input_provenance("long_term_debt (t-1)", _r(prev, "long_term_debt"), cik),
                row_to_input_provenance("total_assets (t-1)", _r(prev, "total_assets"), cik),
            ],
        ),
        _sig(
            "higher_liquidity",
            "LEVERAGE_LIQUIDITY",
            "Improving Current Ratio",
            (cr_t > cr_p) if (cr_t is not None and cr_p is not None) else None,
            cr_t,
            cr_p,
            "(CA_t / CL_t) > (CA_{t-1} / CL_{t-1})",
            [
                row_to_input_provenance("current_assets (t)", _r(curr, "current_assets"), cik),
                row_to_input_provenance("current_liabilities (t)", _r(curr, "current_liabilities"), cik),
                row_to_input_provenance("current_assets (t-1)", _r(prev, "current_assets"), cik),
                row_to_input_provenance("current_liabilities (t-1)", _r(prev, "current_liabilities"), cik),
            ],
        ),
        dilution_signal,
        _sig(
            "higher_gross_margin",
            "EFFICIENCY",
            "Expanding Gross Margin",
            (gm_t > gm_p) if (gm_t is not None and gm_p is not None) else None,
            gm_t,
            gm_p,
            "(GP_t / Rev_t) > (GP_{t-1} / Rev_{t-1})",
            [
                row_to_input_provenance("gross_profit (t)", _r(curr, "gross_profit"), cik),
                row_to_input_provenance("revenue (t)", _r(curr, "revenue"), cik),
                row_to_input_provenance("gross_profit (t-1)", _r(prev, "gross_profit"), cik),
                row_to_input_provenance("revenue (t-1)", _r(prev, "revenue"), cik),
            ],
        ),
        _sig(
            "higher_asset_turnover",
            "EFFICIENCY",
            "Improving Asset Turnover",
            (at_t > at_p) if (at_t is not None and at_p is not None) else None,
            at_t,
            at_p,
            "(Rev_t / Avg TA_t) > (Rev_{t-1} / Avg TA_{t-1})",
            [
                row_to_input_provenance("revenue (t)", _r(curr, "revenue"), cik),
                row_to_input_provenance("total_assets (t)", _r(curr, "total_assets"), cik),
                row_to_input_provenance("revenue (t-1)", _r(prev, "revenue"), cik),
                row_to_input_provenance("total_assets (t-1)", _r(prev, "total_assets"), cik),
            ],
        ),
    ]

    evaluated = [s for s in signals if s.passed is not None]
    passed_count = sum(1 for s in evaluated if s.passed)

    if not evaluated:
        status = "UNAVAILABLE"
        interp = "No Piotroski signals could be evaluated."
    elif len(evaluated) < 9:
        status = "INCOMPLETE"
        interp = f"{passed_count}/{len(evaluated)} evaluated signals passed (9 total)."
    elif passed_count >= 7:
        status = "STRONG"
        interp = f"Strong fundamental trend ({passed_count}/9)."
    elif passed_count >= 4:
        status = "MODERATE"
        interp = f"Mixed/moderate fundamental trend ({passed_count}/9)."
    else:
        status = "WEAK"
        interp = f"Weak fundamental trend ({passed_count}/9)."

    return PiotroskiResult(
        fiscal_year=fy,
        status=status,  # type: ignore[arg-type]
        score=AuditedMetric(
            name="piotroski_f_score",
            label="Piotroski F-Score",
            value=float(passed_count) if evaluated else None,
            unit="score",
            format_hint="integer",
            formula="Sum of 9 binary fundamental strength checks (profitability, leverage/liquidity, efficiency)",
            status=status,  # type: ignore[arg-type]
            interpretation=interp,
            rationale="7-9 = Strong, 4-6 = Moderate, 0-3 = Weak. Split-unadjusted share warnings are skipped transparently.",
        ),
        max_possible_score=len(evaluated) if len(evaluated) < 9 else 9,
        evaluated_signals=len(evaluated),
        signals=signals,
    )


def _is_manufacturing_sic(sic: str | None) -> bool:
    """Original Altman Z-Score (1968) applies to public manufacturing firms (SIC 2000-3999)."""
    if not sic:
        return True
    digits = "".join(ch for ch in str(sic) if ch.isdigit())
    if not digits:
        return True
    code = int(digits)
    return 2000 <= code <= 3999


def _compute_altman_z(
    cik: str,
    sic: str | None,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
    market_cap: float | None,
    guardrail: ModelGuardrailStatus,
) -> AltmanZResult:
    fy = sorted_years[-1] if sorted_years else None
    is_mfg = _is_manufacturing_sic(sic)
    model_label = (
        "Altman Z-Score (Manufacturing)"
        if is_mfg
        else "Altman Z''-Score (Non-Manufacturing)"
    )
    model_formula = (
        "1.2*(WC/TA) + 1.4*(RE/TA) + 3.3*(EBIT/TA) + 0.6*(MarketCap/TotalLiab) + 1.0*(Rev/TA)"
        if is_mfg
        else "6.56*(WC/TA) + 3.26*(RE/TA) + 6.72*(EBIT/TA) + 1.05*(BookEquity/TotalLiab)"
    )
    if not guardrail.enabled:
        return AltmanZResult(
            fiscal_year=fy,
            status="DISABLED_BY_GUARDRAIL",
            z_score=AuditedMetric(
                name="altman_z_score",
                label=model_label,
                value=None,
                unit="score",
                format_hint="decimal_2",
                formula=model_formula,
                status="DISABLED_BY_GUARDRAIL",
                rationale=guardrail.reason,
                not_meaningful_reason=guardrail.reason,
            ),
        )
    if fy is None:
        return AltmanZResult(
            fiscal_year=None,
            status="UNAVAILABLE",
            z_score=AuditedMetric(
                name="altman_z_score",
                label=model_label,
                value=None,
                unit="score",
                format_hint="decimal_2",
                formula=model_formula,
                status="UNAVAILABLE",
            ),
        )

    yf = fy_index[fy]
    ca_r, cl_r = yf.get("current_assets"), yf.get("current_liabilities")
    ta_r, re_r = yf.get("total_assets"), yf.get("retained_earnings")
    ebit_r, tl_r = yf.get("operating_income"), yf.get("total_liabilities")
    rev_r, eq_r = yf.get("revenue"), yf.get("stockholders_equity")

    ca, cl = val_of(ca_r), val_of(cl_r)
    ta, re = val_of(ta_r), val_of(re_r)
    ebit, tl = val_of(ebit_r), val_of(tl_r)
    rev, eq = val_of(rev_r), val_of(eq_r)

    wc = (ca - cl) if (ca is not None and cl is not None) else None
    x1 = safe_div(wc, ta)
    x2 = safe_div(re, ta)
    x3 = safe_div(ebit, ta)

    if is_mfg:
        x4 = safe_div(market_cap, tl)
        x5 = safe_div(rev, ta)
        comps = [
            AuditedMetric(
                name="z_x1_wc_ta",
                label="X1: WC / TA (weight 1.2)",
                value=x1,
                unit="ratio",
                format_hint="decimal_2",
                formula="(Current Assets - Current Liabilities) / Total Assets",
                inputs=[
                    row_to_input_provenance("current_assets", ca_r, cik),
                    row_to_input_provenance("current_liabilities", cl_r, cik),
                    row_to_input_provenance("total_assets", ta_r, cik),
                ],
                status="OK" if x1 is not None else "UNAVAILABLE",
            ),
            AuditedMetric(
                name="z_x2_re_ta",
                label="X2: RE / TA (weight 1.4)",
                value=x2,
                unit="ratio",
                format_hint="decimal_2",
                formula="Retained Earnings / Total Assets",
                inputs=[
                    row_to_input_provenance("retained_earnings", re_r, cik),
                    row_to_input_provenance("total_assets", ta_r, cik),
                ],
                status="OK" if x2 is not None else "UNAVAILABLE",
            ),
            AuditedMetric(
                name="z_x3_ebit_ta",
                label="X3: EBIT / TA (weight 3.3)",
                value=x3,
                unit="ratio",
                format_hint="decimal_2",
                formula="Operating Income / Total Assets",
                inputs=[
                    row_to_input_provenance("operating_income", ebit_r, cik),
                    row_to_input_provenance("total_assets", ta_r, cik),
                ],
                status="OK" if x3 is not None else "UNAVAILABLE",
            ),
            AuditedMetric(
                name="z_x4_mc_tl",
                label="X4: Market Cap / Total Liabilities (weight 0.6)",
                value=x4,
                unit="ratio",
                format_hint="decimal_2",
                formula="Market Cap / Total Liabilities",
                inputs=[
                    InputProvenance(
                        label="market_cap",
                        value=market_cap,
                        unit="USD",
                        source="MARKET_SNAPSHOT",
                        missing_reason="Market cap unavailable from yfinance." if market_cap is None else None,
                    ),
                    row_to_input_provenance("total_liabilities", tl_r, cik),
                ],
                status="OK" if x4 is not None else "UNAVAILABLE",
            ),
            AuditedMetric(
                name="z_x5_rev_ta",
                label="X5: Revenue / TA (weight 1.0)",
                value=x5,
                unit="ratio",
                format_hint="decimal_2",
                formula="Revenue / Total Assets",
                inputs=[
                    row_to_input_provenance("revenue", rev_r, cik),
                    row_to_input_provenance("total_assets", ta_r, cik),
                ],
                status="OK" if x5 is not None else "UNAVAILABLE",
            ),
        ]

        if None in (x1, x2, x3, x4, x5):
            return AltmanZResult(
                fiscal_year=fy,
                status="INCOMPLETE",
                z_score=AuditedMetric(
                    name="altman_z_score",
                    label=model_label,
                    value=None,
                    unit="score",
                    format_hint="decimal_2",
                    formula=model_formula,
                    status="INCOMPLETE",
                    not_meaningful_reason="One or more required inputs (including market cap) are unavailable.",
                ),
                components=comps,
            )

        z = 1.2 * x1 + 1.4 * x2 + 3.3 * x3 + 0.6 * x4 + 1.0 * x5  # type: ignore[operator]
        if z > 2.99:
            status, interp = "SAFE", "Safe Zone (> 2.99): low near-term bankruptcy distress risk."
        elif z >= 1.81:
            status, interp = "GREY", "Grey Zone (1.81 - 2.99): monitor balance-sheet leverage and margins."
        else:
            status, interp = "DISTRESSED", "Distress Zone (< 1.81): elevated insolvency risk."
        rationale = (
            f"Original Altman Z-Score (1968) applied to manufacturing SIC {sic or 'N/A'} "
            "(>2.99 Safe, 1.81-2.99 Grey, <1.81 Distress)."
        )
    else:
        x4 = safe_div(eq, tl)
        comps = [
            AuditedMetric(
                name="z_x1_wc_ta",
                label="X1: WC / TA (weight 6.56)",
                value=x1,
                unit="ratio",
                format_hint="decimal_2",
                formula="(Current Assets - Current Liabilities) / Total Assets",
                inputs=[
                    row_to_input_provenance("current_assets", ca_r, cik),
                    row_to_input_provenance("current_liabilities", cl_r, cik),
                    row_to_input_provenance("total_assets", ta_r, cik),
                ],
                status="OK" if x1 is not None else "UNAVAILABLE",
            ),
            AuditedMetric(
                name="z_x2_re_ta",
                label="X2: RE / TA (weight 3.26)",
                value=x2,
                unit="ratio",
                format_hint="decimal_2",
                formula="Retained Earnings / Total Assets",
                inputs=[
                    row_to_input_provenance("retained_earnings", re_r, cik),
                    row_to_input_provenance("total_assets", ta_r, cik),
                ],
                status="OK" if x2 is not None else "UNAVAILABLE",
            ),
            AuditedMetric(
                name="z_x3_ebit_ta",
                label="X3: EBIT / TA (weight 6.72)",
                value=x3,
                unit="ratio",
                format_hint="decimal_2",
                formula="Operating Income / Total Assets",
                inputs=[
                    row_to_input_provenance("operating_income", ebit_r, cik),
                    row_to_input_provenance("total_assets", ta_r, cik),
                ],
                status="OK" if x3 is not None else "UNAVAILABLE",
            ),
            AuditedMetric(
                name="z_x4_eq_tl",
                label="X4: Book Equity / Total Liabilities (weight 1.05)",
                value=x4,
                unit="ratio",
                format_hint="decimal_2",
                formula="Stockholders' Equity / Total Liabilities",
                inputs=[
                    row_to_input_provenance("stockholders_equity", eq_r, cik),
                    row_to_input_provenance("total_liabilities", tl_r, cik),
                ],
                status="OK" if x4 is not None else "UNAVAILABLE",
            ),
        ]

        if None in (x1, x2, x3, x4):
            return AltmanZResult(
                fiscal_year=fy,
                status="INCOMPLETE",
                z_score=AuditedMetric(
                    name="altman_z_score",
                    label=model_label,
                    value=None,
                    unit="score",
                    format_hint="decimal_2",
                    formula=model_formula,
                    status="INCOMPLETE",
                    not_meaningful_reason="One or more required balance-sheet or operating inputs are unavailable.",
                ),
                components=comps,
            )

        z = 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4  # type: ignore[operator]
        if z > 2.60:
            status, interp = "SAFE", "Safe Zone (> 2.60): low near-term bankruptcy distress risk."
        elif z >= 1.10:
            status, interp = "GREY", "Grey Zone (1.10 - 2.60): monitor balance-sheet leverage and margins."
        else:
            status, interp = "DISTRESSED", "Distress Zone (< 1.10): elevated insolvency risk."
        rationale = (
            f"Altman Z''-Score (non-manufacturing, omits Sales/TA) applied to SIC {sic or 'N/A'} "
            "(>2.60 Safe, 1.10-2.60 Grey, <1.10 Distress)."
        )

    return AltmanZResult(
        fiscal_year=fy,
        status=status,  # type: ignore[arg-type]
        z_score=AuditedMetric(
            name="altman_z_score",
            label=model_label,
            value=z,
            unit="score",
            format_hint="decimal_2",
            formula=model_formula,
            inputs=[InputProvenance(label=c.name, value=c.value, source="DERIVED", formula_note=c.formula) for c in comps],
            status=status,  # type: ignore[arg-type]
            interpretation=interp,
            rationale=rationale,
        ),
        components=comps,
    )


def _compute_dupont_5y(
    cik: str,
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
) -> list[DuPontYearResult]:
    results: list[DuPontYearResult] = []
    target_years = sorted_years[-5:]
    neg_eq_msg = "Negative or zero average stockholders' equity; ROE and leverage multiplier are not economically meaningful."

    for fy in target_years:
        curr = fy_index[fy]
        prev = fy_index.get(fy - 1, {})

        ni_r, ebt_r = curr.get("net_income"), curr.get("pretax_income")
        ebit_r, rev_r = curr.get("operating_income"), curr.get("revenue")
        ta_r, ta_p_r = curr.get("total_assets"), prev.get("total_assets")
        eq_r, eq_p_r = curr.get("stockholders_equity"), prev.get("stockholders_equity")

        ni, ebt = val_of(ni_r), val_of(ebt_r)
        ebit, rev = val_of(ebit_r), val_of(rev_r)
        avg_ta = _avg_two(val_of(ta_r), val_of(ta_p_r))
        avg_eq = _avg_two(val_of(eq_r), val_of(eq_p_r))

        tax_burden = safe_div(ni, ebt) if (ebt is not None and ebt != 0) else None
        int_burden = safe_div(ebt, ebit) if (ebit is not None and ebit != 0) else None
        op_margin = safe_div(ebit, rev)
        asset_turn = safe_div(rev, avg_ta)

        neg_equity = avg_eq is not None and avg_eq <= 0
        if neg_equity:
            fin_lev = None
            roe = None
            status = "NOT_MEANINGFUL"
            reason = neg_eq_msg
        else:
            fin_lev = safe_div(avg_ta, avg_eq)
            roe = safe_div(ni, avg_eq)
            status = "OK" if roe is not None else "INCOMPLETE"
            reason = None
            if fin_lev is not None and fin_lev > 50.0:
                status = "CAUTION"
                reason = (
                    f"Thin average stockholders' equity yields extreme leverage ({fin_lev:.1f}x); "
                    "interpret ROE with caution (common during balance-sheet turnaround from negative equity)."
                )

        results.append(
            DuPontYearResult(
                fiscal_year=fy,
                status=status,  # type: ignore[arg-type]
                roe=AuditedMetric(
                    name="dupont_roe",
                    label="ROE",
                    value=roe,
                    unit="pct",
                    format_hint="percent",
                    formula="NI / Avg Equity = Tax Burden * Interest Burden * Operating Margin * Asset Turnover * Leverage",
                    inputs=[
                        row_to_input_provenance("net_income", ni_r, cik),
                        row_to_input_provenance("stockholders_equity (t)", eq_r, cik),
                        row_to_input_provenance("stockholders_equity (t-1)", eq_p_r, cik),
                    ],
                    status=status,  # type: ignore[arg-type]
                    not_meaningful_reason=reason,
                ),
                tax_burden=AuditedMetric(
                    name="dupont_tax_burden",
                    label="Tax Burden",
                    value=tax_burden,
                    unit="ratio",
                    format_hint="decimal_2",
                    formula="Net Income / Pretax Income",
                    inputs=[
                        row_to_input_provenance("net_income", ni_r, cik),
                        row_to_input_provenance("pretax_income", ebt_r, cik),
                    ],
                    status="OK" if tax_burden is not None else "UNAVAILABLE",
                ),
                interest_burden=AuditedMetric(
                    name="dupont_interest_burden",
                    label="Interest Burden",
                    value=int_burden,
                    unit="ratio",
                    format_hint="decimal_2",
                    formula="Pretax Income / Operating Income",
                    inputs=[
                        row_to_input_provenance("pretax_income", ebt_r, cik),
                        row_to_input_provenance("operating_income", ebit_r, cik),
                    ],
                    status="OK" if int_burden is not None else "UNAVAILABLE",
                ),
                operating_margin=AuditedMetric(
                    name="dupont_operating_margin",
                    label="Operating Margin",
                    value=op_margin,
                    unit="pct",
                    format_hint="percent",
                    formula="Operating Income / Revenue",
                    inputs=[
                        row_to_input_provenance("operating_income", ebit_r, cik),
                        row_to_input_provenance("revenue", rev_r, cik),
                    ],
                    status="OK" if op_margin is not None else "UNAVAILABLE",
                ),
                asset_turnover=AuditedMetric(
                    name="dupont_asset_turnover",
                    label="Asset Turnover",
                    value=asset_turn,
                    unit="multiple",
                    format_hint="decimal_2",
                    formula="Revenue / Average Total Assets",
                    inputs=[
                        row_to_input_provenance("revenue", rev_r, cik),
                        row_to_input_provenance("total_assets (t)", ta_r, cik),
                        row_to_input_provenance("total_assets (t-1)", ta_p_r, cik),
                    ],
                    status="OK" if asset_turn is not None else "UNAVAILABLE",
                ),
                financial_leverage=AuditedMetric(
                    name="dupont_financial_leverage",
                    label="Financial Leverage",
                    value=fin_lev,
                    unit="multiple",
                    format_hint="decimal_2",
                    formula="Average Total Assets / Average Stockholders' Equity",
                    inputs=[
                        row_to_input_provenance("total_assets (t)", ta_r, cik),
                        row_to_input_provenance("stockholders_equity (t)", eq_r, cik),
                        row_to_input_provenance("stockholders_equity (t-1)", eq_p_r, cik),
                    ],
                    status="NOT_MEANINGFUL" if neg_equity else ("OK" if fin_lev is not None else "UNAVAILABLE"),
                    not_meaningful_reason=reason,
                ),
                not_meaningful_reason=reason,
            )
        )
    return results


def compute_forensics(
    company: dict[str, Any],
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
    market_cap: float | None = None,
    deduct_sbc: bool = False,
) -> ForensicsResponse:
    """Compute Pillar 1 Earnings Quality & Forensic Accounting metrics."""
    cik = company["cik"]
    sic = company.get("sic")
    sector = company["sector_category"]
    guardrails = build_guardrail_statuses(sector, sic)

    bridge = _build_cash_conversion_bridge(
        cik, fy_index, sorted_years, deduct_sbc, guardrails["cash_conversion_bridge"]
    )
    sloan = _build_sloan_accruals(cik, fy_index, sorted_years)

    # Beneish M-Score (strictly guarded)
    beneish_guard = guardrails["beneish_m_score"]
    beneish_history: list[BeneishYearResult] = []
    if not beneish_guard.enabled:
        latest_fy = sorted_years[-1] if sorted_years else 0
        beneish_latest: BeneishYearResult | None = BeneishYearResult(
            fiscal_year=latest_fy,
            status="DISABLED_BY_GUARDRAIL",
            m_score=AuditedMetric(
                name="beneish_m_score",
                label="Beneish M-Score",
                value=None,
                unit="score",
                format_hint="decimal_2",
                formula="8-variable Beneish earnings manipulation model",
                status="DISABLED_BY_GUARDRAIL",
                rationale=beneish_guard.reason,
                not_meaningful_reason=beneish_guard.reason,
            ),
        )
    else:
        for fy in sorted_years[-5:]:
            if (fy - 1) in fy_index:
                beneish_history.append(_compute_beneish_year(cik, fy, fy_index[fy], fy_index[fy - 1]))
        beneish_latest = beneish_history[-1] if beneish_history else None

    piotroski = _compute_piotroski(cik, fy_index, sorted_years)
    altman_z = _compute_altman_z(cik, sic, fy_index, sorted_years, market_cap, guardrails["altman_z_score"])
    dupont_5y = _compute_dupont_5y(cik, fy_index, sorted_years)

    return ForensicsResponse(
        ticker=company["ticker"],
        cik=cik,
        sector_category=sector,
        sic=sic,
        deduct_sbc=deduct_sbc,
        guardrails=guardrails,
        cash_conversion_bridge=bridge,
        sloan_accruals=sloan,
        beneish=beneish_latest,
        beneish_history=beneish_history,
        piotroski=piotroski,
        altman_z=altman_z,
        dupont_5y=dupont_5y,
    )
