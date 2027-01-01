"use client";

import React from "react";
import { Lock } from "lucide-react";
import type { AuditPayload, AuditedMetric, AuditedValue } from "@/lib/types";
import {
  fmtCurrencyCompact,
  fmtMetricValue,
  fmtShares,
  fmtStatementLabel,
} from "@/lib/formatters";

interface AuditedNumberProps {
  metric?: AuditedMetric | null;
  fact?: AuditedValue | null;
  displayValue?: string;
  className?: string;
  highlight?: boolean;
  onAudit: (payload: AuditPayload) => void;
}

export function AuditedNumber({
  metric,
  fact,
  displayValue,
  className = "",
  highlight = false,
  onAudit,
}: AuditedNumberProps) {
  if (!metric && !fact) {
    return <span className={`tabular-nums text-[var(--text-muted)] ${className}`}>—</span>;
  }

  if (metric) {
    const isLocked = metric.status === "DISABLED_BY_GUARDRAIL";
    const text = displayValue ?? fmtMetricValue(metric);
    const handleClick = () => {
      onAudit({
        title: metric.label,
        formattedValue: text,
        status: metric.status,
        formula: metric.formula,
        interpretation: metric.interpretation,
        rationale: metric.rationale,
        notMeaningfulReason: metric.not_meaningful_reason,
        inputs: metric.inputs ?? [],
      });
    };

    return (
      <button
        type="button"
        onClick={handleClick}
        title="Click to inspect calculation formula and SEC EDGAR provenance"
        className={`group inline-flex items-center gap-1 font-mono tabular-nums cursor-pointer transition-colors rounded px-0.5 -mx-0.5 border-b border-dotted border-slate-500/50 hover:border-blue-400 hover:bg-[var(--accent-blue)]/8 focus:outline-none focus:ring-1 focus:ring-[var(--accent-blue)] ${
          highlight ? "text-[var(--accent-amber)]" : ""
        } ${className}`}
      >
        {isLocked && <Lock className="w-3 h-3 text-amber-500 shrink-0" />}
        <span>{text}</span>
      </button>
    );
  }

  // Raw AuditedValue from Phase 1 financial statements
  const f = fact!;
  const text =
    displayValue ??
    (f.value === null
      ? "—"
      : f.unit === "shares"
        ? fmtShares(f.value)
        : fmtCurrencyCompact(f.value));

  const handleFactClick = () => {
    const prov = f.provenance;
    onAudit({
      title: `${fmtStatementLabel(f.canonical_metric)} (FY${prov.fiscal_year} ${prov.fiscal_period})`,
      formattedValue: text,
      status: f.value === null ? "UNAVAILABLE" : "OK",
      formula:
        prov.formula_note ||
        (prov.derivation_method === "direct_xbrl"
          ? `Direct SEC XBRL fact (${prov.raw_xbrl_tag ?? "us-gaap"})`
          : `Derivation: ${prov.derivation_method}`),
      rationale: prov.missing_reason,
      inputs: [
        {
          label: f.canonical_metric,
          value: f.value,
          unit: f.unit,
          source: "SEC_EDGAR",
          raw_xbrl_tag: prov.raw_xbrl_tag,
          accession_number: prov.accession_number,
          filing_date: prov.filing_date,
          form_type: prov.form_type,
          fiscal_year: prov.fiscal_year,
          fiscal_period: prov.fiscal_period,
          derivation_method: prov.derivation_method,
          formula_note: prov.formula_note,
          sec_archive_url: prov.sec_archive_url,
          missing_reason: prov.missing_reason,
        },
      ],
    });
  };

  return (
    <button
      type="button"
      onClick={handleFactClick}
      title="Click to inspect raw US-GAAP XBRL tag and filing archive"
      className={`inline-flex items-center font-mono tabular-nums cursor-pointer transition-colors rounded px-0.5 -mx-0.5 border-b border-dotted border-slate-500/50 hover:border-blue-400 hover:bg-[var(--accent-blue)]/8 focus:outline-none ${
        f.value === null ? "text-[var(--text-muted)]" : ""
      } ${className}`}
    >
      {text}
    </button>
  );
}
