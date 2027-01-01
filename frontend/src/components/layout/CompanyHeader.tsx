"use client";

import React from "react";
import { AlertTriangle, Building2, CalendarClock, Landmark } from "lucide-react";
import type { CompanyProfile, MacroSnapshotResponse } from "@/lib/types";
import { fmtCurrencyCompact, fmtDateShort, fmtDecimal, fmtPrice } from "@/lib/formatters";

interface CompanyHeaderProps {
  profile: CompanyProfile;
  enterpriseValue?: number | null;
  macro: MacroSnapshotResponse | null;
}

const MODEL_DISPLAY_NAMES: Record<string, string> = {
  altman_z_score: "Altman Z-Score",
  beneish_m_score: "Beneish M-Score",
  standard_roic_wacc: "Standard ROIC/WACC",
  reverse_dcf_fcff: "Reverse DCF (FCFF)",
  cash_conversion_bridge: "Cash Conversion Bridge",
};

export function CompanyHeader({ profile, enterpriseValue, macro }: CompanyHeaderProps) {
  const disabledModels = Object.entries(profile.model_eligibility)
    .filter(([, el]) => !el.enabled)
    .map(([name]) => MODEL_DISPLAY_NAMES[name] ?? name.replace(/_/g, " "));

  const isGuardrailSector = profile.sector_category !== "GENERAL_CORPORATE";

  return (
    <section className="space-y-3">
      <div className="gb-card px-5 py-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        {/* Left: Identity */}
        <div className="space-y-1.5 min-w-0">
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-xl font-semibold tracking-tight text-[var(--text-primary)]">
              {profile.name}
            </h1>
            <span className="px-2 py-0.5 text-xs font-mono font-semibold rounded bg-[var(--bg-elevated)] border border-[var(--border-strong)] text-[var(--text-primary)]">
              {profile.ticker}
            </span>
            <span
              className={`px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider rounded border ${
                isGuardrailSector
                  ? "bg-amber-500/12 border-amber-500/30 text-amber-600 dark:text-amber-400"
                  : "bg-emerald-500/10 border-emerald-500/25 text-emerald-600 dark:text-emerald-400"
              }`}
            >
              {profile.sector_category.replace(/_/g, " ")}
            </span>
            {profile.accounting_standard === "IFRS" ? (
              <span className="px-2 py-0.5 text-[10px] font-mono font-semibold rounded border bg-cyan-500/10 border-cyan-500/30 text-cyan-700 dark:text-cyan-300">
                IFRS · 20-F · {profile.country} ({profile.reporting_currency}→USD)
              </span>
            ) : (
              <span className="px-2 py-0.5 text-[10px] font-mono font-semibold rounded border bg-[var(--bg-elevated)] border-[var(--border-subtle)] text-[var(--text-secondary)]">
                US-GAAP · 10-K · {profile.country || "US"}
              </span>
            )}
            {profile.adr_ratio && profile.adr_ratio !== 1 && (
              <span className="px-2 py-0.5 text-[10px] font-mono font-medium rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-muted)]">
                1 ADR = {profile.adr_ratio} Ord.
              </span>
            )}
          </div>

          <div className="flex items-center gap-x-4 gap-y-1 flex-wrap text-xs text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-1 font-mono">
              <Building2 className="w-3.5 h-3.5 text-[var(--text-muted)]" />
              CIK {profile.cik}
            </span>
            {profile.sic && (
              <span>
                SIC <span className="font-mono">{profile.sic}</span>
                {profile.sic_description ? ` · ${profile.sic_description}` : ""}
              </span>
            )}
            <span className="inline-flex items-center gap-1 font-mono text-[var(--text-muted)]">
              <CalendarClock className="w-3.5 h-3.5" />
              SEC Sync: {fmtDateShort(profile.last_synced_at)}
            </span>
          </div>
        </div>

        {/* Right: Market & Macro Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 lg:gap-5 shrink-0">
          <div>
            <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
              Share Price
            </div>
            <div className="mt-0.5 text-base font-mono font-semibold tabular-nums text-[var(--text-primary)]">
              {fmtPrice(profile.price)}
            </div>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
              Market Cap
            </div>
            <div className="mt-0.5 text-base font-mono font-semibold tabular-nums text-[var(--text-primary)]">
              {fmtCurrencyCompact(profile.market_cap)}
            </div>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
              Enterprise Value
            </div>
            <div className="mt-0.5 text-base font-mono font-semibold tabular-nums text-[var(--text-primary)]">
              {fmtCurrencyCompact(enterpriseValue)}
            </div>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)] inline-flex items-center gap-1">
              <Landmark className="w-3 h-3" />
              Rf (DGS10)
            </div>
            <div className="mt-0.5 text-base font-mono font-semibold tabular-nums text-[var(--accent-blue)]">
              {macro?.dgs10?.value !== null && macro?.dgs10?.value !== undefined
                ? `${fmtDecimal(macro.dgs10.value, 2)}%`
                : "—"}
            </div>
          </div>
        </div>
      </div>

      {/* Authoritative Sector Guardrail Banner */}
      {isGuardrailSector && disabledModels.length > 0 && (
        <div className="rounded-lg border border-amber-500/35 bg-amber-500/10 px-4 py-3 flex items-start gap-3">
          <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
          <div className="text-xs leading-relaxed text-amber-800 dark:text-amber-200">
            <span className="font-semibold uppercase tracking-wide">
              Sector Guardrail Active ({profile.sector_category.replace(/_/g, " ")}, SIC {profile.sic}):
            </span>{" "}
            Industrial models{" "}
            <span className="font-mono font-medium">[{disabledModels.join(", ")}]</span> are
            automatically locked to prevent misleading outputs.{" "}
            {profile.model_eligibility.standard_roic_wacc?.reason ||
              profile.model_eligibility.altman_z_score?.reason}
          </div>
        </div>
      )}
    </section>
  );
}
