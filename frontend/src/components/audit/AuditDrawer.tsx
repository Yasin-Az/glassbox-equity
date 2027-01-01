"use client";

import React, { useEffect } from "react";
import { X, ExternalLink, FileCode2, Calculator, Info, AlertTriangle } from "lucide-react";
import type { AuditPayload, InputProvenance } from "@/lib/types";
import { fmtCurrencyCompact, fmtDecimal, fmtShares, statusBadgeClasses } from "@/lib/formatters";

interface AuditDrawerProps {
  payload: AuditPayload | null;
  onClose: () => void;
}

function fmtInputValue(inp: InputProvenance): string {
  if (inp.value === null || inp.value === undefined) return "null";
  if (inp.unit === "USD") return fmtCurrencyCompact(inp.value);
  if (inp.unit === "shares") return fmtShares(inp.value);
  if (inp.unit === "%") return `${inp.value.toFixed(2)}%`;
  if (inp.unit === "pct") return `${(inp.value * 100).toFixed(2)}%`;
  if (Math.abs(inp.value) >= 1e6) return fmtCurrencyCompact(inp.value);
  return fmtDecimal(inp.value, 4);
}

function sourcePillClass(source: InputProvenance["source"]): string {
  switch (source) {
    case "SEC_EDGAR":
      return "bg-emerald-500/12 text-emerald-600 dark:text-emerald-400 border-emerald-500/25";
    case "FRED":
      return "bg-blue-500/12 text-blue-600 dark:text-blue-400 border-blue-500/25";
    case "MARKET_SNAPSHOT":
      return "bg-violet-500/12 text-violet-600 dark:text-violet-400 border-violet-500/25";
    case "ASSUMPTION":
      return "bg-amber-500/12 text-amber-600 dark:text-amber-400 border-amber-500/25";
    default:
      return "bg-slate-500/12 text-slate-600 dark:text-slate-400 border-slate-500/25";
  }
}

export function AuditDrawer({ payload, onClose }: AuditDrawerProps) {
  useEffect(() => {
    if (!payload) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [payload, onClose]);

  if (!payload) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/50 backdrop-blur-[1px] transition-opacity"
        onClick={onClose}
      />

      {/* Slide-over panel */}
      <aside className="relative z-10 w-full max-w-xl h-full overflow-y-auto bg-[var(--bg-surface)] border-l border-[var(--border-subtle)] shadow-2xl flex flex-col">
        {/* Header */}
        <div className="sticky top-0 z-10 flex items-start justify-between gap-4 px-5 py-4 bg-[var(--bg-surface)] border-b border-[var(--border-subtle)]">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-[11px] uppercase tracking-wider font-semibold text-[var(--text-muted)]">
              <FileCode2 className="w-3.5 h-3.5 text-[var(--accent-blue)]" />
              Glass-Box Audit Trail
            </div>
            <h2 className="mt-1 text-lg font-semibold text-[var(--text-primary)] truncate">
              {payload.title}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-md text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-elevated)] transition-colors cursor-pointer"
            aria-label="Close audit drawer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-5 flex-1">
          {/* Value + Status */}
          <div className="gb-card-elevated p-4 flex items-center justify-between gap-4">
            <div>
              <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                Reported / Computed Value
              </div>
              <div className="mt-1 text-3xl font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {payload.formattedValue}
              </div>
            </div>
            {payload.status && (
              <span
                className={`px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider rounded ${statusBadgeClasses(
                  payload.status
                )}`}
              >
                {payload.status.replace(/_/g, " ")}
              </span>
            )}
          </div>

          {/* Formula */}
          <div className="space-y-1.5">
            <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              <Calculator className="w-3.5 h-3.5" />
              Exact Mathematical Formula
            </div>
            <pre className="p-3 rounded-md bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-xs font-mono text-[var(--text-primary)] whitespace-pre-wrap break-words leading-relaxed">
              {payload.formula}
            </pre>
          </div>

          {/* Not meaningful / warning */}
          {payload.notMeaningfulReason && (
            <div className="p-3 rounded-md bg-amber-500/10 border border-amber-500/25 flex items-start gap-2.5 text-xs text-amber-700 dark:text-amber-300 leading-relaxed">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{payload.notMeaningfulReason}</span>
            </div>
          )}

          {/* Interpretation & Rationale */}
          {(payload.interpretation || payload.rationale) && (
            <div className="p-3.5 rounded-md bg-[var(--bg-elevated)] border border-[var(--border-subtle)] space-y-2 text-xs leading-relaxed">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--text-secondary)] uppercase tracking-wider text-[11px]">
                <Info className="w-3.5 h-3.5" />
                Accounting & Valuation Rationale
              </div>
              {payload.interpretation && (
                <p className="text-[var(--text-primary)] font-medium">{payload.interpretation}</p>
              )}
              {payload.rationale && (
                <p className="text-[var(--text-secondary)]">{payload.rationale}</p>
              )}
            </div>
          )}

          {/* Linked Input Provenance */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Linked Input Provenance ({payload.inputs.length})
              </h3>
            </div>

            {payload.inputs.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)] italic">
                Composite summary metric — click any underlying component card to inspect individual XBRL tags.
              </p>
            ) : (
              <div className="space-y-2.5">
                {payload.inputs.map((inp, idx) => (
                  <div
                    key={`${inp.label}-${idx}`}
                    className="p-3 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] space-y-1.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-semibold text-[var(--text-primary)]">
                            {inp.label}
                          </span>
                          <span
                            className={`px-1.5 py-0.5 text-[10px] font-semibold rounded border ${sourcePillClass(
                              inp.source
                            )}`}
                          >
                            {inp.source}
                          </span>
                        </div>
                        {inp.raw_xbrl_tag && (
                          <div className="mt-1 text-[11px] font-mono text-[var(--accent-blue)] break-all">
                            {inp.raw_xbrl_tag}
                          </div>
                        )}
                      </div>
                      <span className="text-xs font-mono font-semibold tabular-nums text-[var(--text-primary)] shrink-0">
                        {fmtInputValue(inp)}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-[var(--text-muted)] font-mono">
                      {inp.form_type && <span>Form: {inp.form_type}</span>}
                      {inp.fiscal_year && (
                        <span>
                          Period: FY{inp.fiscal_year} {inp.fiscal_period ?? ""}
                        </span>
                      )}
                      {inp.filing_date && <span>Filed: {inp.filing_date}</span>}
                      {inp.derivation_method && <span>Method: {inp.derivation_method}</span>}
                      {inp.accession_number && <span>Accn: {inp.accession_number}</span>}
                    </div>

                    {inp.formula_note && (
                      <div className="text-[11px] text-[var(--text-secondary)] pt-1 border-t border-[var(--border-subtle)]/60">
                        {inp.formula_note}
                      </div>
                    )}

                    {inp.missing_reason && (
                      <div className="text-[11px] text-amber-600 dark:text-amber-400">
                        Missing: {inp.missing_reason}
                      </div>
                    )}

                    {inp.sec_archive_url && (
                      <a
                        href={inp.sec_archive_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 pt-1 text-[11px] font-medium text-[var(--accent-blue)] hover:underline"
                      >
                        Open official SEC EDGAR archive
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </aside>
    </div>
  );
}
