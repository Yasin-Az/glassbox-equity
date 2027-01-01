"use client";

import React, { useState } from "react";
import type { AuditPayload, AuditedValue, FinancialsResponse } from "@/lib/types";
import { fmtStatementLabel } from "@/lib/formatters";
import { AuditedNumber } from "@/components/audit/AuditedNumber";

interface StatementsTabProps {
  annual: FinancialsResponse;
  ttm: FinancialsResponse | null;
  accountingStandard?: string;
  reportingCurrency?: string;
  country?: string;
  onAudit: (payload: AuditPayload) => void;
}

type StatementKey = "income_statement" | "balance_sheet" | "cash_flow";

const SECTION_LABELS: Record<StatementKey, string> = {
  income_statement: "Income Statement (11)",
  balance_sheet: "Balance Sheet (15)",
  cash_flow: "Cash Flow Statement (7)",
};

export function StatementsTab({
  annual,
  ttm,
  accountingStandard = "US-GAAP",
  reportingCurrency = "USD",
  country = "US",
  onAudit,
}: StatementsTabProps) {
  const [section, setSection] = useState<StatementKey>("income_statement");
  const isIfrs = accountingStandard === "IFRS";

  // Oldest -> newest + TTM
  const fyCols = [...annual.periods].reverse();
  const ttmCol = ttm?.periods?.[0] ?? null;
  const cols = ttmCol ? [...fyCols, ttmCol] : fyCols;

  const metricKeys = cols[0] ? Object.keys(cols[0][section] ?? {}) : [];

  return (
    <div className="gb-card overflow-hidden">
      <div className="px-5 py-3.5 border-b border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Audited Canonical Financial Statements (5Y FY + TTM)
          </h2>
          <p className="text-xs text-[var(--text-muted)] mt-0.5">
            {isIfrs
              ? `Click any cell to inspect its exact SEC ifrs-full 20-F tag, original ${reportingCurrency} amount, FX rate, and archive link.`
              : "Click any cell to inspect its exact raw SEC US-GAAP XBRL tag, filing date, and archive link."}
          </p>
        </div>

        <div className="flex items-center gap-1 bg-[var(--bg-canvas)] p-1 rounded-md border border-[var(--border-subtle)]">
          {(Object.keys(SECTION_LABELS) as StatementKey[]).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setSection(key)}
              className={`px-3 py-1 rounded text-xs font-medium transition-colors cursor-pointer ${
                section === key
                  ? "bg-[var(--accent-blue)] text-white"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {SECTION_LABELS[key]}
            </button>
          ))}
        </div>
      </div>

      {isIfrs && (
        <div className="px-5 py-2 border-b border-cyan-500/25 bg-cyan-500/8 text-[11px] text-cyan-800 dark:text-cyan-200">
          <span className="font-semibold">IAS 21 Cross-Border Translation ({country} · 20-F):</span>{" "}
          Figures are translated from <span className="font-mono">{reportingCurrency} → USD</span>{" "}
          using fiscal-year-average FX for Income Statement &amp; Cash Flow items and period-end spot FX
          for Balance Sheet items (<span className="font-mono">FRED DEXTAUS</span>). Click any cell to
          inspect the original {reportingCurrency} amount and exact FX rate.
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-xs font-mono tabular-nums">
          <thead className="bg-[var(--bg-elevated)]/60 border-b border-[var(--border-subtle)]">
            <tr className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
              <th className="py-2.5 px-4 text-left font-sans font-semibold sticky left-0 bg-[var(--bg-elevated)]">
                Line Item
              </th>
              {cols.map((col) => (
                <th
                  key={`${col.fiscal_year}-${col.fiscal_period}`}
                  className={`py-2.5 px-4 text-right font-semibold whitespace-nowrap ${
                    col.fiscal_period === "TTM" ? "text-[var(--accent-blue)]" : ""
                  }`}
                >
                  {col.fiscal_period === "TTM" ? "TTM" : `FY${col.fiscal_year}`}
                </th>
              ))}
              <th className="py-2.5 px-4 text-left font-sans font-semibold whitespace-nowrap">
                {isIfrs ? "Latest FY IFRS Tag" : "Latest FY XBRL Tag"}
              </th>
            </tr>
          </thead>
          <tbody>
            {metricKeys.map((mKey) => {
              const latestFyFact: AuditedValue | undefined = fyCols[fyCols.length - 1]?.[section]?.[mKey];
              return (
                <tr
                  key={mKey}
                  className="border-b border-[var(--border-subtle)]/60 hover:bg-[var(--bg-elevated)]/35 transition-colors"
                >
                  <td className="py-2 px-4 font-sans font-medium text-[var(--text-primary)] sticky left-0 bg-[var(--bg-surface)] whitespace-nowrap">
                    {fmtStatementLabel(mKey)}
                  </td>
                  {cols.map((col) => {
                    const fact = col[section]?.[mKey] ?? null;
                    return (
                      <td
                        key={`${mKey}-${col.fiscal_year}-${col.fiscal_period}`}
                        className={`py-2 px-4 text-right whitespace-nowrap ${
                          col.fiscal_period === "TTM" ? "bg-[var(--accent-blue)]/5" : ""
                        }`}
                      >
                        <AuditedNumber fact={fact} onAudit={onAudit} />
                      </td>
                    );
                  })}
                  <td className="py-2 px-4 text-[11px] text-[var(--text-muted)] max-w-[300px] truncate">
                    {latestFyFact?.provenance.raw_xbrl_tag ?? (
                      <span className="italic opacity-70">unavailable</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
