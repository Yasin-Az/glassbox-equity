"""Pillar 3 — Reverse DCF, PVGO Value Decomposition & 2D Sensitivity Heatmap."""

from __future__ import annotations

from typing import Any

from scipy.optimize import brentq

from app.analytics._helpers import (
    DEFAULT_ERP,
    build_guardrail_statuses,
    clamp,
    compute_effective_tax_rate,
    compute_excess_cash,
    compute_total_debt,
    get_country_risk,
    row_to_input_provenance,
    safe_div,
    val_of,
)
from app.analytics.capital_alloc import compute_wacc_buildup
from app.schemas.analytics import (
    AuditedMetric,
    InputProvenance,
    ReverseDCFRequest,
    ReverseDCFResponse,
    SensitivityCell,
    SensitivityHeatmap,
    ValueDecomposition,
)


def _compute_dcf_ev(
    rev_0: float,
    g: float,
    target_margin: float,
    tax_rate: float,
    sales_to_capital: float,
    wacc: float,
    g_term: float,
    forecast_years: int = 5,
) -> float | None:
    """Explicit N-year FCFF valuation discounted at WACC plus Damodaran Year N+1 steady-state TV.

    Year N+1 Terminal Value uses steady-state terminal growth `g_term` (NOT high-growth `g`):
      Rev_{N+1} = Rev_N * (1 + g_term)
      NOPAT_{N+1} = Rev_{N+1} * target_margin * (1 - tax_rate)
      Terminal_Reinvestment = (Rev_{N+1} - Rev_N) / sales_to_capital
          (capped at 90% of positive NOPAT_{N+1} so extreme low sales_to_capital stays sane)
      FCFF_{N+1} = NOPAT_{N+1} - Terminal_Reinvestment
      TV = FCFF_{N+1} / (WACC - g_term)
    """
    if wacc <= g_term + 0.002 or sales_to_capital <= 0 or forecast_years < 1:
        return None
    rev_prev = rev_0
    pv_fcff = 0.0
    for t in range(1, forecast_years + 1):
        rev_t = rev_prev * (1.0 + g)
        nopat_t = rev_t * target_margin * (1.0 - tax_rate)
        reinv_t = (rev_t - rev_prev) / sales_to_capital
        fcff_t = nopat_t - reinv_t
        pv_fcff += fcff_t / ((1.0 + wacc) ** t)
        rev_prev = rev_t

    rev_next = rev_prev * (1.0 + g_term)
    nopat_next = rev_next * target_margin * (1.0 - tax_rate)
    term_reinv = (rev_next - rev_prev) / sales_to_capital
    if nopat_next > 0:
        term_reinv = min(term_reinv, 0.90 * nopat_next)
    fcff_next = nopat_next - term_reinv
    tv = fcff_next / (wacc - g_term)
    pv_tv = tv / ((1.0 + wacc) ** forecast_years)
    return pv_fcff + pv_tv


def _solve_implied_cagr(
    target_ev: float,
    rev_0: float,
    target_margin: float,
    tax_rate: float,
    sales_to_capital: float,
    wacc: float,
    g_term: float,
    forecast_years: int = 5,
) -> tuple[float | None, str | None]:
    """Solve for N-year revenue CAGR g such that _compute_dcf_ev(g) == target_ev using brentq."""
    if target_ev <= 0 or rev_0 <= 0:
        return None, "Enterprise value or base revenue must be positive to solve implied growth."
    if wacc <= g_term + 0.002:
        return None, f"WACC ({wacc * 100:.2f}%) must exceed terminal growth ({g_term * 100:.2f}%) by at least 20 bps."

    def f(g: float) -> float:
        ev = _compute_dcf_ev(rev_0, g, target_margin, tax_rate, sales_to_capital, wacc, g_term, forecast_years)
        if ev is None:
            return float("nan")
        return ev - target_ev

    # Scan ordered grid for a valid sign change bracket (handles non-monotonic low sales-to-capital cases)
    grid = [-0.45, -0.30, -0.20, -0.10, -0.05, 0.0, 0.03, 0.06, 0.10, 0.15, 0.20, 0.30, 0.45, 0.65, 0.90, 1.25, 1.75]
    prev_g = grid[0]
    prev_f = f(prev_g)
    if abs(prev_f) < 1e-3:
        return prev_g, None
    for curr_g in grid[1:]:
        curr_f = f(curr_g)
        if prev_f * curr_f <= 0:
            try:
                root = float(brentq(f, prev_g, curr_g, xtol=1e-6, maxiter=100))
                return root, None
            except ValueError as exc:
                return None, f"brentq failed to converge: {exc}"
        prev_g, prev_f = curr_g, curr_f

    if target_margin <= 0:
        return None, (
            f"Target operating margin ({target_margin * 100:.2f}%) is non-positive; "
            "no revenue growth rate reconciles to positive EV without margin expansion."
        )
    return None, (
        f"No root found in [-45%, +175%] {forecast_years}Y CAGR range under current margin, "
        "sales-to-capital, and WACC assumptions."
    )


def compute_reverse_dcf(
    company: dict[str, Any],
    fy_index: dict[int, dict[str, dict[str, Any]]],
    ttm_index: dict[str, dict[str, Any]],
    sorted_years: list[int],
    dgs10_pct: float | None,
    dgs10_date: str | None,
    market_cap: float | None,
    raw_beta: float | None,
    request: ReverseDCFRequest | None = None,
) -> ReverseDCFResponse:
    """Compute Pillar 3 Reverse DCF, PVGO split, and 5x5 sensitivity heatmap."""
    req = request or ReverseDCFRequest()
    cik = company["cik"]
    sic = company.get("sic")
    sector = company["sector_category"]
    guardrails = build_guardrail_statuses(sector, sic)
    dcf_guard = guardrails["reverse_dcf_fcff"]

    sbc_note = (
        "Economic GAAP view (deduct_sbc=true): GAAP Operating Margin and NOPAT already deduct SBC as a real expense. "
        "SBC is NEVER subtracted a second time."
        if req.deduct_sbc
        else (
            "Non-GAAP optimistic view (deduct_sbc=false): SBC (% of revenue) is added back to Operating Margin/NOPAT "
            "to show how ignoring dilution lowers the market-implied growth hurdle."
        )
    )

    if not dcf_guard.enabled:
        def _dis(name: str, label: str, unit: str = "pct", fmt: str = "percent") -> AuditedMetric:
            return AuditedMetric(
                name=name,
                label=label,
                value=None,
                unit=unit,
                format_hint=fmt,
                formula="Disabled by sector guardrail",
                status="DISABLED_BY_GUARDRAIL",
                rationale=dcf_guard.reason,
                not_meaningful_reason=dcf_guard.reason,
            )

        return ReverseDCFResponse(
            ticker=company["ticker"],
            cik=cik,
            sector_category=sector,
            sic=sic,
            status="DISABLED_BY_GUARDRAIL",
            guardrails=guardrails,
            deduct_sbc=req.deduct_sbc,
            forecast_years=req.forecast_years,
            sbc_note=sbc_note,
            implied_5y_revenue_cagr=_dis("implied_5y_revenue_cagr", f"Market-Implied {req.forecast_years}Y Revenue CAGR"),
            historical_5y_revenue_cagr=_dis("historical_5y_revenue_cagr", "Historical 5Y Revenue CAGR"),
            implied_vs_historical_spread=_dis("implied_vs_historical_spread", "Implied - Historical CAGR"),
            diagnostic_note=dcf_guard.reason,
        )

    country = str(company.get("country") or "US")
    stat_tax = float(get_country_risk(country)["statutory_tax_rate"])

    wacc_buildup = compute_wacc_buildup(
        cik=cik,
        fy_index=fy_index,
        ttm_index=ttm_index,
        sorted_years=sorted_years,
        dgs10_pct=dgs10_pct,
        dgs10_date=dgs10_date,
        market_cap=market_cap,
        raw_beta=raw_beta,
        erp=req.erp,
        guardrail_enabled=True,
        country=country,
    )

    latest_fy = sorted_years[-1] if sorted_years else None
    latest_facts = {**(fy_index.get(latest_fy, {}) if latest_fy is not None else {}), **ttm_index}

    rev_r = ttm_index.get("revenue") or (fy_index[latest_fy].get("revenue") if latest_fy else None)
    ebit_r = ttm_index.get("operating_income") or (fy_index[latest_fy].get("operating_income") if latest_fy else None)
    sbc_r = ttm_index.get("stock_based_compensation") or (fy_index[latest_fy].get("stock_based_compensation") if latest_fy else None)
    tax_r = ttm_index.get("income_tax_expense") or (fy_index[latest_fy].get("income_tax_expense") if latest_fy else None)
    ebt_r = ttm_index.get("pretax_income") or (fy_index[latest_fy].get("pretax_income") if latest_fy else None)

    rev_0 = val_of(rev_r)
    ebit_0 = val_of(ebit_r)
    sbc_0 = val_of(sbc_r)
    tax_rate, tax_note = compute_effective_tax_rate(tax_r, ebt_r, statutory_fallback=stat_tax)

    total_debt, debt_rows = compute_total_debt(latest_facts)
    excess_cash, total_cash, cash_rows = compute_excess_cash(latest_facts)

    # Enterprise Value = Market Cap + Total Debt - (Cash + Short-Term Investments)
    ev = (
        market_cap + (total_debt or 0.0) - (total_cash or 0.0)
        if market_cap is not None
        else None
    )

    # Historical 5Y Revenue CAGR (uses earliest and latest in up to 5-year window)
    hist_cagr: float | None = None
    hist_inputs: list[InputProvenance] = []
    hist_formula = "(Rev_latest / Rev_earliest)^(1/n) - 1"
    rev_years = [y for y in sorted_years if (val_of(fy_index[y].get("revenue")) or 0) > 0]
    if len(rev_years) >= 2:
        end_y = rev_years[-1]
        # Prefer 4-year span across 5 FYs, or 5-year span if 6 FYs exist
        start_y = rev_years[-5] if len(rev_years) >= 5 else rev_years[0]
        if end_y > start_y:
            r_end_row = fy_index[end_y]["revenue"]
            r_start_row = fy_index[start_y]["revenue"]
            r_end = val_of(r_end_row)
            r_start = val_of(r_start_row)
            n_years = end_y - start_y
            if r_end and r_start and r_start > 0:
                hist_cagr = (r_end / r_start) ** (1.0 / n_years) - 1.0
                hist_formula = f"(FY{end_y} Rev / FY{start_y} Rev)^(1/{n_years}) - 1"
                hist_inputs = [
                    row_to_input_provenance(f"revenue (FY{end_y})", r_end_row, cik),
                    row_to_input_provenance(f"revenue (FY{start_y})", r_start_row, cik),
                ]

    # Default Target Operating Margin (3-year average GAAP margin or TTM fallback)
    # Explicit user slider override is used directly without adding SBC on top.
    sbc_pct_rev = (sbc_0 / rev_0) if (sbc_0 is not None and rev_0 and rev_0 > 0) else 0.0
    if req.target_margin is not None:
        target_margin: float | None = req.target_margin
        margin_note = "User override target operating margin (applied directly without SBC adjustment)."
    else:
        recent_margins: list[float] = []
        for y in sorted_years[-3:]:
            y_rev = val_of(fy_index[y].get("revenue"))
            y_ebit = val_of(fy_index[y].get("operating_income"))
            if y_rev and y_rev > 0 and y_ebit is not None:
                recent_margins.append(y_ebit / y_rev)
        if recent_margins:
            base_margin: float | None = sum(recent_margins) / len(recent_margins)
            margin_note = f"3-year average GAAP operating margin ({len(recent_margins)} FYs)."
        elif rev_0 and rev_0 > 0 and ebit_0 is not None:
            base_margin = ebit_0 / rev_0
            margin_note = "TTM GAAP operating margin (fallback)."
        else:
            base_margin = None
            margin_note = "Operating margin unavailable."

        if base_margin is not None:
            target_margin = base_margin if req.deduct_sbc else (base_margin + sbc_pct_rev)
            if not req.deduct_sbc:
                margin_note += f" Added back SBC/Rev (+{sbc_pct_rev * 100:.2f}%) for Non-GAAP view."
        else:
            target_margin = None

    # Default Sales-to-Capital Ratio = Revenue / Invested Capital (fallback 2.0)
    if req.sales_to_capital is not None:
        stc = req.sales_to_capital
        stc_note = "User override Sales-to-Capital ratio."
    else:
        eq_val = val_of(latest_facts.get("stockholders_equity"))
        ic = (
            (total_debt or 0.0) + eq_val - (excess_cash or 0.0)
            if eq_val is not None
            else None
        )
        if rev_0 and ic is not None and ic > 0:
            raw_stc = rev_0 / ic
            stc = clamp(raw_stc, 0.5, 10.0)
            stc_note = (
                f"Historical Rev/IC = {raw_stc:.2f}x"
                + (f" (clamped to {stc:.2f}x)." if stc != raw_stc else ".")
            )
        else:
            stc = 2.0
            stc_note = "Fallback Sales-to-Capital = 2.00x (Invested Capital <= 0 or unavailable)."

    # Terminal growth capped at min(DGS10, 3.5%)
    rf = wacc_buildup.risk_free_rate.value
    tg_cap = min(rf, 0.035) if rf is not None else 0.035
    if req.terminal_growth is not None:
        g_term = min(req.terminal_growth, tg_cap)
        tg_note = (
            f"User input {req.terminal_growth * 100:.2f}% capped at min(DGS10, 3.5%) = {tg_cap * 100:.2f}%."
            if g_term < req.terminal_growth
            else f"User terminal growth = {g_term * 100:.2f}%."
        )
    else:
        g_term = min(0.025, tg_cap)
        tg_note = f"Default 2.50% capped at min(DGS10, 3.5%) = {tg_cap * 100:.2f}%."

    wacc_val = wacc_buildup.wacc.value
    if wacc_val is not None and g_term >= wacc_val - 0.005:
        g_term = max(0.0, wacc_val - 0.01)
        tg_note += f" Adjusted below WACC to {g_term * 100:.2f}%."

    # Value Decomposition (Steady-State vs PVGO)
    adj_ebit_ttm = (
        (ebit_0 + (sbc_0 or 0.0)) if (ebit_0 is not None and not req.deduct_sbc) else ebit_0
    )
    nopat_ttm = (adj_ebit_ttm * (1.0 - tax_rate)) if adj_ebit_ttm is not None else None
    steady_state_ev = (
        (nopat_ttm / wacc_val)
        if (nopat_ttm is not None and wacc_val is not None and wacc_val > 0)
        else None
    )
    pvgo = (ev - steady_state_ev) if (ev is not None and steady_state_ev is not None) else None
    pvgo_pct = safe_div(pvgo, ev) if (ev is not None and ev > 0) else None

    val_decomp = ValueDecomposition(
        status="OK" if pvgo is not None else "INCOMPLETE",
        enterprise_value=AuditedMetric(
            name="enterprise_value",
            label="Enterprise Value (EV)",
            value=ev,
            unit="USD",
            format_hint="currency_billions",
            formula="Market Cap + Total Debt (incl. leases) - (Cash + ST Investments)",
            inputs=(
                [InputProvenance(label="market_cap", value=market_cap, unit="USD", source="MARKET_SNAPSHOT")]
                + [row_to_input_provenance(r["canonical_metric"], r, cik) for r in debt_rows]
                + [row_to_input_provenance(r["canonical_metric"], r, cik) for r in cash_rows]
            ),
            status="OK" if ev is not None else "UNAVAILABLE",
        ),
        steady_state_ev=AuditedMetric(
            name="steady_state_ev",
            label="Steady-State EV (Zero Growth)",
            value=steady_state_ev,
            unit="USD",
            format_hint="currency_billions",
            formula="NOPAT_TTM / WACC",
            status="OK" if steady_state_ev is not None else "UNAVAILABLE",
            rationale="Value of current earnings power assuming zero future growth.",
        ),
        pvgo=AuditedMetric(
            name="pvgo",
            label="PVGO (Implied Value of Growth)",
            value=pvgo,
            unit="USD",
            format_hint="currency_billions",
            formula="Enterprise Value - Steady-State EV",
            status="OK" if pvgo is not None else "UNAVAILABLE",
        ),
        pvgo_pct_of_ev=AuditedMetric(
            name="pvgo_pct_of_ev",
            label="PVGO % of EV",
            value=pvgo_pct,
            unit="pct",
            format_hint="percent",
            formula="(EV - Steady-State EV) / EV",
            status="OK" if pvgo_pct is not None else "UNAVAILABLE",
            interpretation=(
                "High growth expectations (>60% of EV from future growth)"
                if (pvgo_pct is not None and pvgo_pct > 0.60)
                else ("Value priced mostly on current earnings" if (pvgo_pct is not None and pvgo_pct < 0.25) else "Balanced")
            )
            if pvgo_pct is not None
            else None,
        ),
        nopat_ttm=AuditedMetric(
            name="nopat_ttm",
            label="NOPAT (TTM)",
            value=nopat_ttm,
            unit="USD",
            format_hint="currency_billions",
            formula="EBIT_TTM * (1 - ETR)" if req.deduct_sbc else "(EBIT_TTM + SBC_TTM) * (1 - ETR)",
            inputs=[row_to_input_provenance("operating_income", ebit_r, cik)],
            status="OK" if nopat_ttm is not None else "UNAVAILABLE",
            rationale=tax_note,
        ),
    )

    # Solve implied N-Year Revenue CAGR (5Y or 10Y)
    n_years_fc = req.forecast_years
    implied_g: float | None = None
    solve_diag: str | None = None
    term_reinv_rate: float | None = None
    if target_margin is not None and target_margin > 0 and stc > 0:
        nopat_margin = target_margin * (1.0 - tax_rate)
        if nopat_margin > 0:
            raw_trr = (g_term / (1.0 + g_term)) / (stc * nopat_margin)
            term_reinv_rate = round(min(raw_trr, 0.90), 4)

    if None not in (ev, rev_0, target_margin, wacc_val):
        implied_g, solve_diag = _solve_implied_cagr(
            target_ev=ev,  # type: ignore[arg-type]
            rev_0=rev_0,  # type: ignore[arg-type]
            target_margin=target_margin,  # type: ignore[arg-type]
            tax_rate=tax_rate,
            sales_to_capital=stc,
            wacc=wacc_val,  # type: ignore[arg-type]
            g_term=g_term,
            forecast_years=n_years_fc,
        )
    else:
        solve_diag = "Missing required inputs (EV, revenue, operating margin, or WACC) for Reverse DCF."

    spread = (implied_g - hist_cagr) if (implied_g is not None and hist_cagr is not None) else None

    # 5x5 Sensitivity Heatmap (Margin +/- 400 bps, WACC +/- 150 bps)
    heatmap: SensitivityHeatmap | None = None
    if None not in (target_margin, wacc_val, rev_0, ev, market_cap):
        margin_offsets = (-0.04, -0.02, 0.0, 0.02, 0.04)
        wacc_offsets = (-0.015, -0.0075, 0.0, 0.0075, 0.015)
        margin_axis = [round(clamp(target_margin + dm, 0.005, 0.85), 4) for dm in margin_offsets]  # type: ignore[operator]
        wacc_axis = [round(max(g_term + 0.005, wacc_val + dw), 4) for dw in wacc_offsets]  # type: ignore[operator]

        net_debt = (total_debt or 0.0) - (total_cash or 0.0)
        cells: list[SensitivityCell] = []
        base_g = implied_g if implied_g is not None else (hist_cagr or 0.05)

        for m in margin_axis:
            for w in wacc_axis:
                cell_ev = _compute_dcf_ev(rev_0, base_g, m, tax_rate, stc, w, g_term, n_years_fc)  # type: ignore[arg-type]
                cell_eq = (cell_ev - net_debt) if cell_ev is not None else None
                vs_mc = ((cell_eq / market_cap) - 1.0) if (cell_eq is not None and market_cap > 0) else None  # type: ignore[operator]
                cell_g, _ = _solve_implied_cagr(ev, rev_0, m, tax_rate, stc, w, g_term, n_years_fc)  # type: ignore[arg-type]
                cells.append(
                    SensitivityCell(
                        margin=m,
                        wacc=w,
                        implied_ev=cell_ev,
                        implied_equity_value=cell_eq,
                        vs_market_cap_pct=vs_mc,
                        implied_cagr=cell_g,
                    )
                )
        heatmap = SensitivityHeatmap(margin_axis=margin_axis, wacc_axis=wacc_axis, cells=cells)

    overall_status = "OK" if implied_g is not None else "NOT_MEANINGFUL"

    assumptions = {
        "target_margin": AuditedMetric(
            name="target_margin",
            label="Target Operating Margin",
            value=target_margin,
            unit="pct",
            format_hint="percent",
            formula="3Y avg GAAP EBIT/Rev (+ SBC/Rev if deduct_sbc=false) or override",
            status="OK" if target_margin is not None else "UNAVAILABLE",
            rationale=margin_note,
        ),
        "sales_to_capital": AuditedMetric(
            name="sales_to_capital",
            label="Sales-to-Capital Ratio",
            value=stc,
            unit="multiple",
            format_hint="decimal_2",
            formula="clamp(Revenue / Invested Capital, 0.5, 10.0) or override",
            status="OK",
            rationale=stc_note,
        ),
        "terminal_growth": AuditedMetric(
            name="terminal_growth",
            label="Terminal Growth Rate",
            value=g_term,
            unit="pct",
            format_hint="percent",
            formula="min(input, DGS10, 3.5%)",
            status="OK",
            rationale=tg_note,
        ),
        "effective_tax_rate": AuditedMetric(
            name="effective_tax_rate",
            label="Effective Tax Rate",
            value=tax_rate,
            unit="pct",
            format_hint="percent",
            formula=f"clamp(Tax / EBT, 0%, 35%) else {stat_tax * 100:.0f}%",
            status="OK",
            rationale=tax_note,
        ),
    }

    return ReverseDCFResponse(
        ticker=company["ticker"],
        cik=cik,
        sector_category=sector,
        sic=sic,
        status=overall_status,  # type: ignore[arg-type]
        guardrails=guardrails,
        deduct_sbc=req.deduct_sbc,
        forecast_years=n_years_fc,
        sbc_note=sbc_note,
        assumptions=assumptions,
        wacc_buildup=wacc_buildup,
        value_decomposition=val_decomp,
        terminal_reinvestment_rate=term_reinv_rate,
        implied_5y_revenue_cagr=AuditedMetric(
            name="implied_5y_revenue_cagr",
            label=f"Market-Implied {n_years_fc}Y Revenue CAGR",
            value=implied_g,
            unit="pct",
            format_hint="percent",
            formula=f"Solved g via scipy.optimize.brentq: PV({n_years_fc}Y FCFF) + PV(Terminal Value) = Current EV",
            status="OK" if implied_g is not None else "NOT_MEANINGFUL",
            not_meaningful_reason=solve_diag,
            rationale=sbc_note,
        ),
        historical_5y_revenue_cagr=AuditedMetric(
            name="historical_5y_revenue_cagr",
            label="Actual Historical Revenue CAGR",
            value=hist_cagr,
            unit="pct",
            format_hint="percent",
            formula=hist_formula,
            inputs=hist_inputs,
            status="OK" if hist_cagr is not None else "UNAVAILABLE",
        ),
        implied_vs_historical_spread=AuditedMetric(
            name="implied_vs_historical_spread",
            label="Implied - Historical Growth Spread",
            value=spread,
            unit="pct",
            format_hint="percent",
            formula=f"Implied {n_years_fc}Y CAGR - Historical 5Y CAGR",
            status="OK" if spread is not None else "UNAVAILABLE",
            interpretation=(
                "Market prices acceleration above historical pace"
                if (spread is not None and spread > 0.03)
                else ("Market prices moderation vs. historical pace" if (spread is not None and spread < -0.03) else "Broadly in line with history")
            )
            if spread is not None
            else None,
        ),
        sensitivity_heatmap=heatmap,
        diagnostic_note=solve_diag,
    )
