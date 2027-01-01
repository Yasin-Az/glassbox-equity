"""Prioritized US-GAAP XBRL tag waterfalls for all 33 canonical financial line items."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

StatementType = Literal["income_statement", "balance_sheet", "cash_flow"]
UnitType = Literal["USD", "shares"]
MetricNature = Literal["flow", "instant", "weighted_avg_shares"]
SignConvention = Literal["positive_magnitude", "preserve_sign"]


@dataclass(frozen=True)
class CanonicalMetricSpec:
    name: str
    statement: StatementType
    unit: UnitType
    nature: MetricNature
    sign_convention: SignConvention
    tags: tuple[str, ...]
    description: str


# All 33 required canonical metrics per PROJECT_SPEC.md Section 3.3
CANONICAL_METRICS: tuple[CanonicalMetricSpec, ...] = (
    # ------------------------------------------------------------------
    # Income Statement (11)
    # ------------------------------------------------------------------
    CanonicalMetricSpec(
        name="revenue",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="preserve_sign",
        tags=(
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "Revenues",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
            "SalesRevenueNet",
            "SalesRevenueGoodsNet",
            "SalesRevenueServicesNet",
            "RevenuesNetOfInterestExpense",
            "TotalRevenuesAndOtherIncome",
        ),
        description="Total net revenue / net sales (for banks: total revenue net of interest expense).",
    ),
    CanonicalMetricSpec(
        name="cost_of_revenue",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="positive_magnitude",
        tags=(
            "CostOfGoodsAndServicesSold",
            "CostOfRevenue",
            "CostOfGoodsSold",
            "CostOfServices",
            "CostOfSales",
        ),
        description="Cost of revenue / COGS stored as positive magnitude.",
    ),
    CanonicalMetricSpec(
        name="gross_profit",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="preserve_sign",
        tags=("GrossProfit",),
        description="Gross profit (computed as revenue - cost_of_revenue if tag missing).",
    ),
    CanonicalMetricSpec(
        name="rd_expense",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="positive_magnitude",
        tags=(
            "ResearchAndDevelopmentExpense",
            "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
            "ResearchAndDevelopmentExpenseSoftwareExcludingAcquiredInProcessCost",
        ),
        description="Research and development expense stored as positive magnitude.",
    ),
    CanonicalMetricSpec(
        name="sga_expense",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="positive_magnitude",
        tags=(
            "SellingGeneralAndAdministrativeExpense",
            "GeneralAndAdministrativeExpense",
            "SellingAndMarketingExpense",
        ),
        description="Selling, general, and administrative expense stored as positive magnitude.",
    ),
    CanonicalMetricSpec(
        name="operating_income",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="preserve_sign",
        tags=(
            "OperatingIncomeLoss",
            "IncomeLossFromContinuingOperationsBeforeInterestExpenseInterestIncomeIncomeTaxesExtraordinaryItemsNoncontrollingInterestsNet",
        ),
        description="GAAP operating income (EBIT).",
    ),
    CanonicalMetricSpec(
        name="interest_expense",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="positive_magnitude",
        tags=(
            "InterestExpense",
            "InterestExpenseNonoperating",
            "InterestExpenseNonOperating",
            "InterestExpenseDebt",
            "InterestAndDebtExpense",
            "InterestExpenseBorrowings",
            "InterestExpenseOperating",
        ),
        description="Interest expense stored as positive magnitude.",
    ),
    CanonicalMetricSpec(
        name="pretax_income",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="preserve_sign",
        tags=(
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic",
        ),
        description="Income (loss) before income taxes (EBT).",
    ),
    CanonicalMetricSpec(
        name="income_tax_expense",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="preserve_sign",
        tags=(
            "IncomeTaxExpenseBenefit",
            "CurrentIncomeTaxExpenseBenefit",
        ),
        description="Income tax expense (positive = expense, negative = tax benefit).",
    ),
    CanonicalMetricSpec(
        name="net_income",
        statement="income_statement",
        unit="USD",
        nature="flow",
        sign_convention="preserve_sign",
        tags=(
            "NetIncomeLoss",
            "NetIncomeLossAvailableToCommonStockholdersBasic",
            "ProfitLoss",
        ),
        description="Net income (loss) attributable to parent/common.",
    ),
    CanonicalMetricSpec(
        name="diluted_shares",
        statement="income_statement",
        unit="shares",
        nature="weighted_avg_shares",
        sign_convention="positive_magnitude",
        tags=(
            "WeightedAverageNumberOfDilutedSharesOutstanding",
            "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
            "WeightedAverageNumberOfSharesOutstandingBasic",
        ),
        description="Weighted-average diluted shares outstanding.",
    ),
    # ------------------------------------------------------------------
    # Balance Sheet (15)
    # ------------------------------------------------------------------
    CanonicalMetricSpec(
        name="cash_and_equivalents",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=(
            "CashAndCashEquivalentsAtCarryingValue",
            "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
            "CashAndDueFromBanks",
            "Cash",
        ),
        description="Cash and cash equivalents.",
    ),
    CanonicalMetricSpec(
        name="short_term_investments",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=(
            "MarketableSecuritiesCurrent",
            "ShortTermInvestments",
            "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
            "AvailableForSaleSecuritiesCurrent",
            "OtherShortTermInvestments",
        ),
        description="Short-term marketable securities / investments.",
    ),
    CanonicalMetricSpec(
        name="accounts_receivable",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=(
            "AccountsReceivableNetCurrent",
            "ReceivablesNetCurrent",
            "AccountsNotesAndLoansReceivableNetCurrent",
            "AccountsAndOtherReceivablesNetCurrent",
        ),
        description="Net accounts receivable (current).",
    ),
    CanonicalMetricSpec(
        name="inventory",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=(
            "InventoryNet",
            "InventoryFinishedGoodsAndWorkInProcess",
            "Inventories",
        ),
        description="Net inventories.",
    ),
    CanonicalMetricSpec(
        name="current_assets",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=("AssetsCurrent",),
        description="Total current assets.",
    ),
    CanonicalMetricSpec(
        name="ppe_net",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=(
            "PropertyPlantAndEquipmentNet",
            "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization",
        ),
        description="Property, plant, and equipment, net.",
    ),
    CanonicalMetricSpec(
        name="total_assets",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=("Assets",),
        description="Total assets.",
    ),
    CanonicalMetricSpec(
        name="accounts_payable",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=(
            "AccountsPayableCurrent",
            "AccountsPayableAndAccruedLiabilitiesCurrent",
            "AccountsPayableTradeCurrent",
        ),
        description="Accounts payable (current).",
    ),
    CanonicalMetricSpec(
        name="short_term_debt",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="positive_magnitude",
        tags=(
            "ShortTermBorrowings",
            "DebtCurrent",
            "LongTermDebtCurrent",
            "LongTermDebtAndCapitalLeaseObligationsCurrent",
            "CommercialPaper",
        ),
        description="Short-term debt / current portion of long-term debt.",
    ),
    CanonicalMetricSpec(
        name="current_liabilities",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=("LiabilitiesCurrent",),
        description="Total current liabilities.",
    ),
    CanonicalMetricSpec(
        name="long_term_debt",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="positive_magnitude",
        tags=(
            "LongTermDebtNoncurrent",
            "LongTermDebtAndCapitalLeaseObligations",
            "LongTermDebt",
            "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",
            "LongTermNotesPayable",
        ),
        description="Long-term debt (noncurrent).",
    ),
    CanonicalMetricSpec(
        name="operating_lease_liability",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="positive_magnitude",
        tags=(
            "OperatingLeaseLiability",
            "OperatingLeaseLiabilityNoncurrent",
        ),
        description="Operating lease liability (total; or sum of current + noncurrent if total tag missing).",
    ),
    CanonicalMetricSpec(
        name="total_liabilities",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=("Liabilities",),
        description="Total liabilities (computed as Assets - Total Equity if tag missing).",
    ),
    CanonicalMetricSpec(
        name="retained_earnings",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=("RetainedEarningsAccumulatedDeficit",),
        description="Retained earnings (accumulated deficit).",
    ),
    CanonicalMetricSpec(
        name="stockholders_equity",
        statement="balance_sheet",
        unit="USD",
        nature="instant",
        sign_convention="preserve_sign",
        tags=(
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ),
        description="Total stockholders' equity.",
    ),
    # ------------------------------------------------------------------
    # Cash Flow Statement (7)
    # ------------------------------------------------------------------
    CanonicalMetricSpec(
        name="operating_cash_flow",
        statement="cash_flow",
        unit="USD",
        nature="flow",
        sign_convention="preserve_sign",
        tags=(
            "NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        ),
        description="Net cash provided by (used in) operating activities.",
    ),
    CanonicalMetricSpec(
        name="depreciation_and_amortization",
        statement="cash_flow",
        unit="USD",
        nature="flow",
        sign_convention="positive_magnitude",
        tags=(
            "DepreciationDepletionAndAmortization",
            "DepreciationAndAmortization",
            "DepreciationAmortizationAndAccretionNet",
            "Depreciation",
            "DepreciationNonproduction",
            "AmortizationOfIntangibleAssets",
        ),
        description="Depreciation and amortization (stored as positive magnitude).",
    ),
    CanonicalMetricSpec(
        name="stock_based_compensation",
        statement="cash_flow",
        unit="USD",
        nature="flow",
        sign_convention="preserve_sign",
        tags=(
            "ShareBasedCompensation",
            "AllocatedShareBasedCompensationExpense",
            "StockOptionPlanExpense",
        ),
        description="Stock-based compensation non-cash addback.",
    ),
    CanonicalMetricSpec(
        name="capex",
        statement="cash_flow",
        unit="USD",
        nature="flow",
        sign_convention="positive_magnitude",
        tags=(
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "PaymentsToAcquireProductiveAssets",
            "CapitalExpendituresIncurredButNotYetPaid",
            "PaymentsForCapitalImprovements",
        ),
        description="Capital expenditures stored as positive cash outflow magnitude.",
    ),
    CanonicalMetricSpec(
        name="acquisitions",
        statement="cash_flow",
        unit="USD",
        nature="flow",
        sign_convention="positive_magnitude",
        tags=(
            "PaymentsToAcquireBusinessesNetOfCashAcquired",
            "PaymentsToAcquireBusinessesGross",
            "PaymentsToAcquireBusinessesAndInterestInAffiliates",
            "PaymentsForProceedsFromBusinessesAndInterestInAffiliates",
        ),
        description="Cash paid for acquisitions (net of cash acquired) stored as positive magnitude.",
    ),
    CanonicalMetricSpec(
        name="share_repurchases",
        statement="cash_flow",
        unit="USD",
        nature="flow",
        sign_convention="positive_magnitude",
        tags=(
            "PaymentsForRepurchaseOfCommonStock",
            "PaymentsForRepurchaseOfEquity",
            "StockRepurchasedAndRetiredDuringPeriodValue",
        ),
        description="Cash paid for share repurchases stored as positive magnitude.",
    ),
    CanonicalMetricSpec(
        name="dividends_paid",
        statement="cash_flow",
        unit="USD",
        nature="flow",
        sign_convention="positive_magnitude",
        tags=(
            "PaymentsOfDividendsCommonStock",
            "PaymentsOfDividends",
            "PaymentsOfOrdinaryDividends",
            "DividendsCommonStockCash",
        ),
        description="Cash dividends paid stored as positive magnitude.",
    ),
)

METRIC_SPEC_MAP: dict[str, CanonicalMetricSpec] = {m.name: m for m in CANONICAL_METRICS}

STATEMENT_METRICS: dict[StatementType, list[str]] = {
    "income_statement": [m.name for m in CANONICAL_METRICS if m.statement == "income_statement"],
    "balance_sheet": [m.name for m in CANONICAL_METRICS if m.statement == "balance_sheet"],
    "cash_flow": [m.name for m in CANONICAL_METRICS if m.statement == "cash_flow"],
}

# Auxiliary tags used ONLY for derived composite fallbacks (e.g., operating_lease_liability sum,
# total_liabilities = Assets - EquityIncludingNCI, short_term_debt components).
AUX_TAG_GROUPS: dict[str, tuple[str, ...]] = {
    "lease_current": ("OperatingLeaseLiabilityCurrent",),
    "lease_noncurrent": ("OperatingLeaseLiabilityNoncurrent",),
    "st_debt_primary": ("ShortTermBorrowings", "CommercialPaper"),
    "st_debt_current_portion": ("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"),
    "debt_current_total": ("DebtCurrent",),
    "equity_including_nci": (
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        "StockholdersEquity",
    ),
    "liabilities_and_equity": ("LiabilitiesAndStockholdersEquity",),
    "sga_ga": ("GeneralAndAdministrativeExpense",),
    "sga_sm": ("SellingAndMarketingExpense",),
}
