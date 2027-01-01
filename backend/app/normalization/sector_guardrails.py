"""SIC-based sector classification and analytical model eligibility guardrails."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

SectorCategory = Literal[
    "BANK_FINANCIAL",
    "INSURANCE",
    "REIT",
    "UTILITY",
    "GENERAL_CORPORATE",
]


@dataclass(frozen=True)
class ModelEligibility:
    enabled: bool
    reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {"enabled": self.enabled, "reason": self.reason}


def _parse_sic(sic: str | int | None) -> int | None:
    if sic is None:
        return None
    digits = "".join(ch for ch in str(sic) if ch.isdigit())
    if not digits:
        return None
    return int(digits)


def classify_sic(sic: str | int | None) -> SectorCategory:
    """Classify an SEC SIC code into GlassBox Equity's sector categories.

    Ranges per PROJECT_SPEC.md Section 3.4:
      - BANK_FINANCIAL: 6000-6299, 6700-6797
      - INSURANCE: 6300-6499
      - REIT: 6798, 6500-6553
      - UTILITY: 4900-4999
      - GENERAL_CORPORATE: All others
    """
    code = _parse_sic(sic)
    if code is None:
        return "GENERAL_CORPORATE"
    if (6000 <= code <= 6299) or (6700 <= code <= 6797):
        return "BANK_FINANCIAL"
    if 6300 <= code <= 6499:
        return "INSURANCE"
    if code == 6798 or (6500 <= code <= 6553):
        return "REIT"
    if 4900 <= code <= 4999:
        return "UTILITY"
    return "GENERAL_CORPORATE"


def evaluate_model_eligibility(
    sector_category: SectorCategory,
    sic: str | int | None = None,
) -> dict[str, ModelEligibility]:
    """Return model_eligibility flags and accounting rationale for a sector."""
    sic_note = f" (SIC {sic})" if sic else ""

    if sector_category in ("BANK_FINANCIAL", "INSURANCE"):
        label = "banks and financial institutions" if sector_category == "BANK_FINANCIAL" else "insurance companies"
        return {
            "altman_z_score": ModelEligibility(
                enabled=False,
                reason=(
                    f"Altman Z-Score is disabled for {label}{sic_note}. "
                    "Working capital and asset-turnover ratios are undefined or distorted "
                    "because financial firms do not classify current vs. non-current balance sheets."
                ),
            ),
            "beneish_m_score": ModelEligibility(
                enabled=False,
                reason=(
                    f"Beneish M-Score is disabled for {label}{sic_note}. "
                    "DSRI, GMI, AQI, and TATA assume non-financial revenue/COGS/receivables structures "
                    "that do not apply to depository, lending, or underwriting balance sheets."
                ),
            ),
            "standard_roic_wacc": ModelEligibility(
                enabled=False,
                reason=(
                    f"Standard ROIC/WACC is disabled for {label}{sic_note}. "
                    "Debt and deposits are raw operating material rather than solely financing capital; "
                    "evaluate via ROE, Net Interest Margin, CET1/solvency, and Excess Return models instead."
                ),
            ),
            "reverse_dcf_fcff": ModelEligibility(
                enabled=False,
                reason=(
                    f"FCFF Reverse DCF is disabled for {label}{sic_note}. "
                    "Free Cash Flow to the Firm and working capital reinvestment cannot be separated cleanly "
                    "from financing flows; use Dividend Discount (DDM) or Residual Income valuation instead."
                ),
            ),
            "cash_conversion_bridge": ModelEligibility(
                enabled=True,
                reason=(
                    f"Contextual note for {label}{sic_note}: operating cash flow includes loan/deposit, "
                    "trading, and policyholder reserve movements. Interpret OCF-to-Net Income alongside "
                    "regulatory capital metrics rather than industrial FCF conversion."
                ),
            ),
        }

    if sector_category == "REIT":
        return {
            "altman_z_score": ModelEligibility(
                enabled=False,
                reason=(
                    f"Altman Z-Score is disabled for REITs/real estate operators{sic_note}. "
                    "Unclassified balance sheets and high property-backed leverage distort working-capital "
                    "and retained-earnings weights (REITs distribute >=90% of taxable income)."
                ),
            ),
            "beneish_m_score": ModelEligibility(
                enabled=True,
                reason=(
                    "Enabled with caution for REITs: verify property depreciation and non-cash impairments "
                    "alongside FFO/AFFO adjustments."
                ),
            ),
            "standard_roic_wacc": ModelEligibility(
                enabled=True,
                reason=(
                    "Enabled with caution for REITs: GAAP depreciation overstates economic asset decay; "
                    "supplement with FFO/AFFO yield and Net Asset Value (NAV)."
                ),
            ),
            "reverse_dcf_fcff": ModelEligibility(
                enabled=True,
                reason=(
                    "Enabled with caution for REITs: consider AFFO/dividend-based valuation alongside FCFF "
                    "due to mandatory distributions and growth CapEx timing."
                ),
            ),
            "cash_conversion_bridge": ModelEligibility(
                enabled=True,
                reason="Enabled: useful for reconciling GAAP Net Income to OCF via real estate depreciation.",
            ),
        }

    if sector_category == "UTILITY":
        return {
            "altman_z_score": ModelEligibility(
                enabled=False,
                reason=(
                    f"Altman Z-Score is disabled for regulated utilities{sic_note}. "
                    "Capital-intensive rate-base assets and structurally high leverage trigger "
                    "false distress signals under industrial manufacturing cutoffs."
                ),
            ),
            "beneish_m_score": ModelEligibility(enabled=True, reason=None),
            "standard_roic_wacc": ModelEligibility(enabled=True, reason=None),
            "reverse_dcf_fcff": ModelEligibility(enabled=True, reason=None),
            "cash_conversion_bridge": ModelEligibility(enabled=True, reason=None),
        }

    return {
        "altman_z_score": ModelEligibility(enabled=True, reason=None),
        "beneish_m_score": ModelEligibility(enabled=True, reason=None),
        "standard_roic_wacc": ModelEligibility(enabled=True, reason=None),
        "reverse_dcf_fcff": ModelEligibility(enabled=True, reason=None),
        "cash_conversion_bridge": ModelEligibility(enabled=True, reason=None),
    }


def get_guardrail_summary(sic: str | int | None) -> dict[str, object]:
    """Return sector category and serialized model eligibility dict."""
    category = classify_sic(sic)
    eligibility = evaluate_model_eligibility(category, sic=sic)
    return {
        "sector_category": category,
        "model_eligibility": {k: v.to_dict() for k, v in eligibility.items()},
    }
