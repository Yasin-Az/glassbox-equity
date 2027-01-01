import type { AuditedMetric, MetricStatus } from "./types";

export function fmtCurrencyCompact(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  const abs = Math.abs(val);
  const sign = val < 0 ? "-" : "";
  if (abs >= 1e12) return `${sign}$${(abs / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(1)}B`;
  if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(1)}M`;
  if (abs >= 1e3) return `${sign}$${(abs / 1e3).toFixed(1)}K`;
  return `${sign}$${abs.toFixed(2)}`;
}

export function fmtPrice(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return `$${val.toFixed(2)}`;
}

export function fmtShares(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  const abs = Math.abs(val);
  if (abs >= 1e9) return `${(val / 1e9).toFixed(3)}B`;
  if (abs >= 1e6) return `${(val / 1e6).toFixed(1)}M`;
  return val.toLocaleString("en-US", { maximumFractionDigits: 0 });
}

export function fmtPercent(val: number | null | undefined, decimals = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "N/M";
  return `${(val * 100).toFixed(decimals)}%`;
}

export function fmtDecimal(val: number | null | undefined, decimals = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "N/M";
  return val.toFixed(decimals);
}

export function fmtMultiple(val: number | null | undefined, decimals = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "N/M";
  return `${val.toFixed(decimals)}x`;
}

export function fmtDays(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return `${val.toFixed(1)}d`;
}

export function fmtMetricValue(metric: AuditedMetric | null | undefined): string {
  if (!metric) return "—";
  if (metric.status === "DISABLED_BY_GUARDRAIL") return "LOCKED";
  if (metric.value === null || metric.value === undefined) {
    return metric.status === "INCOMPLETE" ? "INC." : "N/M";
  }
  switch (metric.format_hint) {
    case "currency_billions":
      return fmtCurrencyCompact(metric.value);
    case "percent":
      return fmtPercent(metric.value, 1);
    case "integer":
      return Math.round(metric.value).toString();
    case "days":
      return fmtDays(metric.value);
    case "decimal_2":
    default:
      if (metric.unit === "multiple") return fmtMultiple(metric.value);
      return fmtDecimal(metric.value);
  }
}

export function fmtStatementLabel(key: string): string {
  const labels: Record<string, string> = {
    revenue: "Revenue",
    cost_of_revenue: "Cost of Revenue",
    gross_profit: "Gross Profit",
    rd_expense: "R&D Expense",
    sga_expense: "SG&A Expense",
    operating_income: "Operating Income (EBIT)",
    interest_expense: "Interest Expense",
    pretax_income: "Pretax Income (EBT)",
    income_tax_expense: "Income Tax Expense",
    net_income: "Net Income",
    diluted_shares: "Diluted Shares",
    cash_and_equivalents: "Cash & Equivalents",
    short_term_investments: "Short-Term Investments",
    accounts_receivable: "Accounts Receivable",
    inventory: "Inventory",
    current_assets: "Current Assets",
    ppe_net: "PP&E, Net",
    total_assets: "Total Assets",
    accounts_payable: "Accounts Payable",
    short_term_debt: "Short-Term Debt",
    current_liabilities: "Current Liabilities",
    long_term_debt: "Long-Term Debt",
    operating_lease_liability: "Operating Lease Liability",
    total_liabilities: "Total Liabilities",
    retained_earnings: "Retained Earnings",
    stockholders_equity: "Stockholders' Equity",
    operating_cash_flow: "Operating Cash Flow",
    depreciation_and_amortization: "D&A",
    stock_based_compensation: "Stock-Based Comp",
    capex: "CapEx",
    acquisitions: "Acquisitions",
    share_repurchases: "Share Repurchases",
    dividends_paid: "Dividends Paid",
  };
  return labels[key] || key.replace(/_/g, " ");
}

export function statusBadgeClasses(status?: MetricStatus): string {
  switch (status) {
    case "SAFE":
    case "STRONG":
      return "bg-emerald-500/12 text-emerald-600 dark:text-emerald-400 border border-emerald-500/25";
    case "GREY":
    case "MODERATE":
    case "CAUTION":
    case "INCOMPLETE":
    case "DISABLED_BY_GUARDRAIL":
      return "bg-amber-500/12 text-amber-600 dark:text-amber-400 border border-amber-500/25";
    case "DISTRESSED":
    case "ELEVATED_RISK":
    case "WEAK":
      return "bg-rose-500/12 text-rose-600 dark:text-rose-400 border border-rose-500/25";
    case "NOT_MEANINGFUL":
    case "UNAVAILABLE":
      return "bg-slate-500/12 text-slate-600 dark:text-slate-400 border border-slate-500/25";
    case "OK":
    default:
      return "bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20";
  }
}

export function fmtDateShort(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  return d.toISOString().slice(0, 10);
}
