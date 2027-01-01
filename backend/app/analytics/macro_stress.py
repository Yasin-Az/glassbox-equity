"""Macro Stress Overlay: aligns 5Y Operating Margin & Interest Coverage with FRED FEDFUNDS and CPI YoY."""

from __future__ import annotations

from typing import Any

from app.analytics._helpers import row_to_input_provenance, safe_div, val_of
from app.db.repository import FinancialRepository
from app.schemas.analytics import AuditedMetric, MacroStressPoint, MacroStressResponse


def _avg_for_year(observations: list[dict[str, Any]], year: int) -> float | None:
    vals = [
        float(o["value"])
        for o in observations
        if o.get("value") is not None and str(o.get("observation_date", "")).startswith(f"{year}-")
    ]
    return (sum(vals) / len(vals)) if vals else None


def compute_macro_stress(
    company: dict[str, Any],
    fy_index: dict[int, dict[str, dict[str, Any]]],
    sorted_years: list[int],
    repo: FinancialRepository,
) -> MacroStressResponse:
    """Align company 5Y operating margin and interest coverage with FRED rate/inflation series."""
    cik = company["cik"]
    fedfunds_obs = repo.get_macro_series("FEDFUNDS")
    cpi_yoy_obs = repo.get_macro_series("CPI_YOY")
    dgs10_obs = repo.get_macro_series("DGS10")

    points: list[MacroStressPoint] = []
    margins: list[float] = []
    coverages: list[float] = []

    for fy in sorted_years[-5:]:
        yf = fy_index[fy]
        ebit_r = yf.get("operating_income")
        rev_r = yf.get("revenue")
        int_r = yf.get("interest_expense")

        ebit = val_of(ebit_r)
        rev = val_of(rev_r)
        int_exp = val_of(int_r)

        op_margin = safe_div(ebit, rev)
        coverage = safe_div(ebit, int_exp) if (int_exp is not None and int_exp > 0) else None

        if op_margin is not None:
            margins.append(op_margin)
        if coverage is not None:
            coverages.append(coverage)

        period_end = (rev_r or ebit_r or {}).get("period_end")
        # Align with fiscal year calendar year
        macro_year = int(str(period_end)[:4]) if period_end else fy

        points.append(
            MacroStressPoint(
                fiscal_year=fy,
                period_end=str(period_end) if period_end else None,
                operating_margin=AuditedMetric(
                    name="operating_margin",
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
                interest_coverage=AuditedMetric(
                    name="interest_coverage",
                    label="Interest Coverage",
                    value=coverage,
                    unit="multiple",
                    format_hint="decimal_2",
                    formula="Operating Income / Interest Expense",
                    inputs=[
                        row_to_input_provenance("operating_income", ebit_r, cik),
                        row_to_input_provenance("interest_expense", int_r, cik),
                    ],
                    status="OK" if coverage is not None else "UNAVAILABLE",
                ),
                fedfunds_avg_pct=_avg_for_year(fedfunds_obs, macro_year),
                cpi_yoy_avg_pct=_avg_for_year(cpi_yoy_obs, macro_year),
                dgs10_avg_pct=_avg_for_year(dgs10_obs, macro_year),
            )
        )

    if margins:
        m_range_bps = (max(margins) - min(margins)) * 10_000.0
        summary = (
            f"5Y Operating Margin range: {min(margins) * 100:.1f}% to {max(margins) * 100:.1f}% "
            f"({m_range_bps:.0f} bps spread)."
        )
        if coverages:
            summary += f" Minimum Interest Coverage: {min(coverages):.1f}x."
    else:
        summary = "Operating margin unavailable for this sector/company (e.g., financial institution)."

    return MacroStressResponse(
        ticker=company["ticker"],
        cik=cik,
        sector_category=company["sector_category"],
        sic=company.get("sic"),
        points=points,
        resilience_summary=summary,
    )
