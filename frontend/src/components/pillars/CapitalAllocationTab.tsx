"use client";

import React, { useMemo } from "react";
import { Lock } from "lucide-react";
import type { EChartsOption } from "echarts";
import type {
  AuditPayload,
  CapitalAllocationResponse,
  MacroStressResponse,
} from "@/lib/types";
import { fmtPercent, statusBadgeClasses } from "@/lib/formatters";
import { EChartBox } from "@/components/charts/EChartBox";
import { AuditedNumber } from "@/components/audit/AuditedNumber";
import { getChartPalette, useTheme } from "@/components/layout/ThemeProvider";

interface CapitalAllocationTabProps {
  data: CapitalAllocationResponse;
  macroStress: MacroStressResponse | null;
  onAudit: (payload: AuditPayload) => void;
}

export function CapitalAllocationTab({
  data,
  macroStress,
  onAudit,
}: CapitalAllocationTabProps) {
  const { theme } = useTheme();
  const pal = getChartPalette(theme);

  const roicDisabled =
    data.wacc_buildup?.status === "DISABLED_BY_GUARDRAIL" ||
    data.guardrails.standard_roic_wacc?.enabled === false;

  // 5-Year Capital Allocation Stacked Bar + OCF Line
  const allocOption = useMemo<EChartsOption>(() => {
    const years = data.scorecard.years.map((y) => `FY${y.fiscal_year}`);
    const toB = (v: number | null) => (v !== null ? Number((v / 1e9).toFixed(2)) : 0);

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: pal.tooltipBg,
        borderColor: pal.tooltipBorder,
        textStyle: { color: pal.textStrong, fontSize: 11 },
      },
      legend: { top: 0, textStyle: { color: pal.text, fontSize: 11 } },
      grid: { left: 54, right: 20, top: 38, bottom: 28 },
      xAxis: {
        type: "category",
        data: years,
        axisLabel: { color: pal.text, fontSize: 11 },
        axisLine: { lineStyle: { color: pal.axisLine } },
      },
      yAxis: {
        type: "value",
        name: "$B",
        nameTextStyle: { color: pal.text, fontSize: 10 },
        axisLabel: { color: pal.text, fontSize: 10, formatter: (v: number) => `$${v}B` },
        splitLine: { lineStyle: { color: pal.grid } },
      },
      series: [
        {
          name: "CapEx",
          type: "bar",
          stack: "alloc",
          barMaxWidth: 44,
          itemStyle: { color: pal.blue },
          data: data.scorecard.years.map((y) => toB(y.capex)),
        },
        {
          name: "R&D",
          type: "bar",
          stack: "alloc",
          itemStyle: { color: pal.indigo },
          data: data.scorecard.years.map((y) => toB(y.rd_expense)),
        },
        {
          name: "Acquisitions",
          type: "bar",
          stack: "alloc",
          itemStyle: { color: pal.amber },
          data: data.scorecard.years.map((y) => toB(y.acquisitions)),
        },
        {
          name: "Buybacks",
          type: "bar",
          stack: "alloc",
          itemStyle: { color: pal.emerald },
          data: data.scorecard.years.map((y) => toB(y.share_repurchases)),
        },
        {
          name: "Dividends",
          type: "bar",
          stack: "alloc",
          itemStyle: { color: pal.cyan },
          data: data.scorecard.years.map((y) => toB(y.dividends_paid)),
        },
        {
          name: "OCF",
          type: "line",
          smooth: true,
          symbolSize: 6,
          lineStyle: { width: 2.5, color: pal.textStrong },
          itemStyle: { color: pal.textStrong },
          data: data.scorecard.years.map((y) => (y.ocf !== null ? Number((y.ocf / 1e9).toFixed(2)) : null)),
        },
      ],
    };
  }, [data.scorecard.years, pal]);

  // ROIC vs WACC Spread Chart
  const roicOption = useMemo<EChartsOption>(() => {
    const years = data.roic_history.map((r) => `FY${r.fiscal_year}`);
    const roicVals = data.roic_history.map((r) =>
      r.roic.value !== null ? Number((r.roic.value * 100).toFixed(2)) : null
    );
    const waccVals = data.roic_history.map((r) =>
      r.wacc.value !== null ? Number((r.wacc.value * 100).toFixed(2)) : null
    );
    const spreadVals = data.roic_history.map((r) =>
      r.roic_wacc_spread.value !== null ? Number((r.roic_wacc_spread.value * 100).toFixed(2)) : null
    );

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: pal.tooltipBg,
        borderColor: pal.tooltipBorder,
        textStyle: { color: pal.textStrong, fontSize: 11 },
      },
      legend: { top: 0, textStyle: { color: pal.text, fontSize: 11 } },
      grid: { left: 52, right: 20, top: 38, bottom: 28 },
      xAxis: {
        type: "category",
        data: years,
        axisLabel: { color: pal.text, fontSize: 11 },
        axisLine: { lineStyle: { color: pal.axisLine } },
      },
      yAxis: {
        type: "value",
        axisLabel: { color: pal.text, fontSize: 10, formatter: (v: number) => `${v}%` },
        splitLine: { lineStyle: { color: pal.grid } },
      },
      series: [
        {
          name: "Spread (pp)",
          type: "bar",
          barMaxWidth: 28,
          data: spreadVals.map((v) =>
            v === null
              ? null
              : {
                  value: v,
                  itemStyle: {
                    color: v >= 0 ? "rgba(16,185,129,0.28)" : "rgba(239,68,68,0.28)",
                    borderColor: v >= 0 ? pal.emerald : pal.crimson,
                    borderWidth: 1,
                  },
                }
          ),
        },
        {
          name: "ROIC (%)",
          type: "line",
          smooth: true,
          symbolSize: 7,
          lineStyle: { width: 2.5, color: pal.emerald },
          itemStyle: { color: pal.emerald },
          data: roicVals,
        },
        {
          name: "WACC (%)",
          type: "line",
          smooth: true,
          symbolSize: 6,
          lineStyle: { width: 2, type: "dashed", color: pal.amber },
          itemStyle: { color: pal.amber },
          data: waccVals,
        },
      ],
    };
  }, [data.roic_history, pal]);

  // CCC Chart
  const cccOption = useMemo<EChartsOption>(() => {
    const years = data.ccc_history.map((c) => `FY${c.fiscal_year}`);
    const num = (v: number | null) => (v !== null ? Number(v.toFixed(1)) : null);
    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: pal.tooltipBg,
        borderColor: pal.tooltipBorder,
        textStyle: { color: pal.textStrong, fontSize: 11 },
      },
      legend: { top: 0, textStyle: { color: pal.text, fontSize: 11 } },
      grid: { left: 50, right: 20, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: years,
        axisLabel: { color: pal.text, fontSize: 11 },
        axisLine: { lineStyle: { color: pal.axisLine } },
      },
      yAxis: {
        type: "value",
        name: "Days",
        nameTextStyle: { color: pal.text, fontSize: 10 },
        axisLabel: { color: pal.text, fontSize: 10 },
        splitLine: { lineStyle: { color: pal.grid } },
      },
      series: [
        {
          name: "DSO",
          type: "line",
          smooth: true,
          itemStyle: { color: pal.blue },
          data: data.ccc_history.map((c) => num(c.dso.value)),
        },
        {
          name: "DIO",
          type: "line",
          smooth: true,
          itemStyle: { color: pal.amber },
          data: data.ccc_history.map((c) => num(c.dio.value)),
        },
        {
          name: "DPO",
          type: "line",
          smooth: true,
          itemStyle: { color: pal.cyan },
          data: data.ccc_history.map((c) => num(c.dpo.value)),
        },
        {
          name: "CCC",
          type: "bar",
          barMaxWidth: 26,
          itemStyle: { color: pal.indigo, opacity: 0.45 },
          data: data.ccc_history.map((c) => num(c.ccc.value)),
        },
      ],
    };
  }, [data.ccc_history, pal]);

  // Macro Stress Dual-Axis Chart
  const macroOption = useMemo<EChartsOption>(() => {
    const pts = macroStress?.points ?? [];
    const years = pts.map((p) => `FY${p.fiscal_year}`);
    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: pal.tooltipBg,
        borderColor: pal.tooltipBorder,
        textStyle: { color: pal.textStrong, fontSize: 11 },
      },
      legend: { top: 0, textStyle: { color: pal.text, fontSize: 11 } },
      grid: { left: 50, right: 50, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: years,
        axisLabel: { color: pal.text, fontSize: 11 },
        axisLine: { lineStyle: { color: pal.axisLine } },
      },
      yAxis: [
        {
          type: "value",
          name: "Op Mgn / Rates %",
          nameTextStyle: { color: pal.text, fontSize: 10 },
          axisLabel: { color: pal.text, fontSize: 10, formatter: (v: number) => `${v}%` },
          splitLine: { lineStyle: { color: pal.grid } },
        },
        {
          type: "value",
          name: "Coverage (x)",
          nameTextStyle: { color: pal.text, fontSize: 10 },
          axisLabel: { color: pal.text, fontSize: 10, formatter: (v: number) => `${v}x` },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: "Operating Margin (%)",
          type: "line",
          smooth: true,
          lineStyle: { width: 2.5, color: pal.emerald },
          itemStyle: { color: pal.emerald },
          data: pts.map((p) =>
            p.operating_margin.value !== null
              ? Number((p.operating_margin.value * 100).toFixed(2))
              : null
          ),
        },
        {
          name: "FEDFUNDS (%)",
          type: "line",
          smooth: true,
          lineStyle: { width: 1.8, type: "dashed", color: pal.amber },
          itemStyle: { color: pal.amber },
          data: pts.map((p) => (p.fedfunds_avg_pct !== null ? Number(p.fedfunds_avg_pct.toFixed(2)) : null)),
        },
        {
          name: "CPI YoY (%)",
          type: "line",
          smooth: true,
          lineStyle: { width: 1.8, type: "dotted", color: pal.crimson },
          itemStyle: { color: pal.crimson },
          data: pts.map((p) => (p.cpi_yoy_avg_pct !== null ? Number(p.cpi_yoy_avg_pct.toFixed(2)) : null)),
        },
        {
          name: "Interest Cov. (x)",
          type: "bar",
          yAxisIndex: 1,
          barMaxWidth: 24,
          itemStyle: { color: pal.blue, opacity: 0.32 },
          data: pts.map((p) =>
            p.interest_coverage.value !== null
              ? Number(p.interest_coverage.value.toFixed(1))
              : null
          ),
        },
      ],
    };
  }, [macroStress, pal]);

  const wb = data.wacc_buildup;
  const sc = data.scorecard;

  return (
    <div className="space-y-5">
      {/* Top SBC note */}
      <div className="px-4 py-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-xs text-[var(--text-secondary)]">
        <span className="font-semibold text-[var(--text-primary)]">SBC Integrity Rule: </span>
        {data.sbc_accounting_note}
      </div>

      {/* Capital Allocation + Cumulative Summary */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="gb-card p-5 xl:col-span-2 space-y-3">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              5-Year Capital Allocation vs. Operating Cash Flow
            </h2>
            <p className="text-xs text-[var(--text-muted)] mt-0.5">
              Stacked deployment across CapEx, R&amp;D, Acquisitions, Buybacks &amp; Dividends
            </p>
          </div>
          <EChartBox option={allocOption} height={300} />
        </div>

        <div className="gb-card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            5Y Cumulative Deployment
          </h2>
          <div className="space-y-2 text-xs">
            {[
              { label: "Operating Cash Flow", metric: sc.cumulative_ocf, share: null },
              { label: "Pre-R&D Pool", metric: sc.cumulative_pool_pre_rd, share: null },
              { label: "CapEx", metric: sc.cumulative_capex, share: sc.pct_shares_of_pool.capex },
              { label: "R&D Expense", metric: sc.cumulative_rd, share: sc.pct_shares_of_pool.rd_expense },
              { label: "Acquisitions", metric: sc.cumulative_acquisitions, share: sc.pct_shares_of_pool.acquisitions },
              { label: "Share Repurchases", metric: sc.cumulative_buybacks, share: sc.pct_shares_of_pool.share_repurchases },
              { label: "Dividends Paid", metric: sc.cumulative_dividends, share: sc.pct_shares_of_pool.dividends_paid },
            ].map((item, idx) => (
              <div
                key={item.label}
                className={`flex items-center justify-between py-1.5 ${
                  idx === 1
                    ? "border-b border-[var(--border-strong)] pb-2 mb-1"
                    : "border-b border-[var(--border-subtle)]/50 last:border-b-0"
                }`}
              >
                <span className="text-[var(--text-secondary)]">{item.label}</span>
                <div className="flex items-center gap-3 font-mono tabular-nums">
                  <AuditedNumber metric={item.metric} onAudit={onAudit} />
                  {item.share !== undefined && item.share !== null && (
                    <span className="w-12 text-right text-[11px] text-[var(--text-muted)]">
                      {fmtPercent(item.share, 0)}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* ROIC vs WACC + WACC Build-up */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="gb-card p-5 xl:col-span-2 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                ROIC vs. WACC &amp; Economic Profit Spread
              </h2>
              <p className="text-xs text-[var(--text-muted)] mt-0.5">
                Green spread = value creation (ROIC &gt; WACC); Red = destruction · Today&apos;s spot WACC benchmark shown across 5Y
              </p>
            </div>
            {roicDisabled && (
              <span className="px-2 py-0.5 text-[10px] font-semibold rounded bg-amber-500/15 text-amber-500 border border-amber-500/30">
                LOCKED
              </span>
            )}
          </div>

          {roicDisabled ? (
            <div className="h-[280px] flex flex-col items-center justify-center text-center px-6 gap-2 text-xs text-amber-600 dark:text-amber-300">
              <Lock className="w-6 h-6" />
              <p className="font-semibold">Standard ROIC / WACC Disabled by Sector Guardrail</p>
              <p className="max-w-md text-[var(--text-secondary)]">
                {data.guardrails.standard_roic_wacc?.reason}
              </p>
            </div>
          ) : (
            <EChartBox option={roicOption} height={280} />
          )}
        </div>

        {/* Damodaran WACC Build-Up */}
        <div className="gb-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Damodaran WACC Build-Up
            </h2>
            {wb?.synthetic_credit_rating && (
              <span className="px-2 py-0.5 text-[11px] font-mono font-semibold rounded bg-[var(--accent-blue)]/12 text-[var(--accent-blue)] border border-[var(--accent-blue)]/25">
                {wb.synthetic_credit_rating}
              </span>
            )}
          </div>

          {wb && !roicDisabled ? (
            <div className="space-y-1.5 text-xs">
              {(() => {
                const crpInputLabel = wb.country_risk_premium?.inputs?.[0]?.label ?? "";
                const countryMatch = crpInputLabel.match(/\(([A-Z]+)\)/);
                const countryCode = countryMatch?.[1] ?? "US";
                const taxPct =
                  wb.statutory_tax_rate.value !== null
                    ? Math.round(wb.statutory_tax_rate.value * 100)
                    : null;
                const rows = [
                  { label: "Risk-Free Rate (DGS10)", metric: wb.risk_free_rate },
                  { label: "Equity Risk Premium", metric: wb.erp },
                  ...(wb.country_risk_premium
                    ? [{ label: "Country Risk Premium (CRP)", metric: wb.country_risk_premium }]
                    : []),
                  { label: `Beta (raw: ${wb.raw_beta?.toFixed(2) ?? "—"})`, metric: wb.beta_used },
                  { label: "Cost of Equity (Ke)", metric: wb.cost_of_equity },
                  { label: "Interest Coverage", metric: wb.interest_coverage },
                  { label: "Pre-Tax Cost of Debt", metric: wb.cost_of_debt_pretax },
                  {
                    label:
                      taxPct !== null
                        ? `Statutory Tax Rate (${countryCode} ${taxPct}%)`
                        : "Statutory Tax Rate",
                    metric: wb.statutory_tax_rate,
                  },
                  { label: "After-Tax Cost of Debt", metric: wb.cost_of_debt_aftertax },
                  { label: "Equity Weight E/(E+D)", metric: wb.equity_weight },
                  { label: "Debt Weight D/(E+D)", metric: wb.debt_weight },
                ];
                return rows.map((row) => (
                  <div
                    key={row.label}
                    className="flex items-center justify-between py-1 border-b border-[var(--border-subtle)]/50"
                  >
                    <span className="text-[var(--text-secondary)]">{row.label}</span>
                    <AuditedNumber metric={row.metric} onAudit={onAudit} />
                  </div>
                ));
              })()}
              <div className="flex items-center justify-between pt-2 font-semibold text-sm">
                <span className="text-[var(--text-primary)]">WACC</span>
                <AuditedNumber metric={wb.wacc} onAudit={onAudit} className="text-[var(--accent-blue)]" />
              </div>
              {wb.rating_basis_note && (
                <p className="text-[10px] text-[var(--text-muted)] pt-2 leading-relaxed">
                  {wb.rating_basis_note}
                </p>
              )}
            </div>
          ) : (
            <div className="py-6 flex items-start gap-2 text-xs text-amber-600 dark:text-amber-400">
              <Lock className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{wb?.rating_basis_note ?? "WACC unavailable for this sector."}</span>
            </div>
          )}
        </div>
      </div>

      {/* CCC + Macro Stress */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="gb-card p-5 space-y-3">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Cash Conversion Cycle (DIO + DSO − DPO)
            </h2>
            <p className="text-xs text-[var(--text-muted)] mt-0.5">
              Working-capital efficiency trend in days
            </p>
          </div>
          {data.ccc_history.some((c) => c.ccc.value !== null) ? (
            <EChartBox option={cccOption} height={260} />
          ) : (
            <div className="h-[260px] flex items-center justify-center text-xs text-[var(--text-muted)]">
              Working-capital components not reported for this sector.
            </div>
          )}
        </div>

        <div className="gb-card p-5 space-y-3">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Macro Stress Overlay (FRED)
              </h2>
              <p className="text-xs text-[var(--text-muted)] mt-0.5">
                {macroStress?.resilience_summary ?? "Operating margin & interest coverage vs. rates/inflation"}
              </p>
            </div>
            <span className={`px-1.5 py-0.5 text-[10px] font-semibold rounded ${statusBadgeClasses("OK")}`}>
              LIVE FRED
            </span>
          </div>
          <EChartBox option={macroOption} height={260} />
        </div>
      </div>
    </div>
  );
}
