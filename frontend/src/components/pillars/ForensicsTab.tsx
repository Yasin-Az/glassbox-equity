"use client";

import React, { useMemo, useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Lock,
} from "lucide-react";
import type { EChartsOption } from "echarts";
import type { AuditPayload, ForensicsResponse } from "@/lib/types";
import {
  fmtCurrencyCompact,
  fmtDecimal,
  statusBadgeClasses,
} from "@/lib/formatters";
import { EChartBox } from "@/components/charts/EChartBox";
import { AuditedNumber } from "@/components/audit/AuditedNumber";
import { getChartPalette, useTheme } from "@/components/layout/ThemeProvider";

interface ForensicsTabProps {
  data: ForensicsResponse;
  deductSbc: boolean;
  onAudit: (payload: AuditPayload) => void;
}

function cleanFormulaText(raw: string): string {
  return raw
    .replace(/_\{t-1\}/g, "ₜ₋₁")
    .replace(/_t\b/g, "ₜ");
}

export function ForensicsTab({ data, deductSbc, onAudit }: ForensicsTabProps) {
  const { theme } = useTheme();
  const pal = getChartPalette(theme);
  const [beneishOpen, setBeneishOpen] = useState(true);
  const [piotroskiOpen, setPiotroskiOpen] = useState(true);

  const bridge = data.cash_conversion_bridge;

  // Custom [yStart, yEnd] waterfall geometry so negative steps render accurately across/below $0
  const waterfallOption = useMemo<EChartsOption>(() => {
    const steps = bridge?.steps ?? [];
    const labels: string[] = [];
    // Tuple: [index, yStart, yEnd, rawStepValue, kindCode (0=total/sub, 1=inc, 2=dec)]
    const barData: [number, number, number, number | null, number][] = [];

    let running = 0;
    let yMin = 0;
    let yMax = 0;

    steps.forEach((s, idx) => {
      labels.push(s.label);
      if (s.value === null) {
        // Mark missing step with kindCode = -1 so renderItem skips drawing a $0.0B bar
        barData.push([idx, running, running, null, -1]);
        return;
      }
      const valB = s.value / 1e9;
      if (s.step_type === "base" || s.step_type === "subtotal" || s.step_type === "total") {
        const yEnd = valB;
        barData.push([idx, 0, yEnd, s.value, 0]);
        running = yEnd;
        yMin = Math.min(yMin, yEnd);
        yMax = Math.max(yMax, yEnd);
      } else {
        const delta = valB;
        const yStart = running;
        const yEnd = running + delta;
        const kind = delta >= 0 ? 1 : 2;
        barData.push([idx, yStart, yEnd, s.value, kind]);
        running = yEnd;
        yMin = Math.min(yMin, yStart, yEnd);
        yMax = Math.max(yMax, yStart, yEnd);
      }
    });

    const span = Math.max(1, yMax - yMin);
    const padTop = span * 0.14;
    const padBottom = yMin < 0 ? span * 0.14 : 0;

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: pal.tooltipBg,
        borderColor: pal.tooltipBorder,
        textStyle: { color: pal.textStrong, fontSize: 12 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [];
          const idx = arr[0]?.dataIndex ?? 0;
          const step = steps[idx];
          if (!step) return "";
          return `
            <div style="font-family:var(--font-jetbrains-mono);font-size:11px;">
              <div style="font-weight:600;margin-bottom:4px;">${step.label}</div>
              <div>Value: <b>${fmtCurrencyCompact(step.value)}</b></div>
              <div style="color:${pal.text};margin-top:2px;">${step.formula}</div>
            </div>`;
        },
      },
      grid: { left: 58, right: 20, top: 32, bottom: 56 },
      xAxis: {
        type: "category",
        data: labels,
        axisLabel: { color: pal.text, fontSize: 10, interval: 0, rotate: 16 },
        axisLine: { lineStyle: { color: pal.axisLine }, onZero: true },
      },
      yAxis: {
        type: "value",
        name: "$B",
        min: Number((yMin - padBottom).toFixed(1)),
        max: Number((yMax + padTop).toFixed(1)),
        nameTextStyle: { color: pal.text, fontSize: 10 },
        axisLabel: { color: pal.text, fontSize: 10, formatter: (v: number) => `$${v.toFixed(0)}B` },
        splitLine: { lineStyle: { color: pal.grid } },
      },
      series: [
        {
          name: "Cash Bridge",
          type: "custom",
          renderItem: (_params, api) => {
            const idx = Number(api.value(0));
            const yStartVal = Number(api.value(1));
            const yEndVal = Number(api.value(2));
            const rawVal = api.value(3);
            const kind = Number(api.value(4));

            if (
              kind === -1 ||
              rawVal === null ||
              rawVal === undefined ||
              (typeof rawVal === "number" && Number.isNaN(rawVal))
            ) {
              const zeroPt = api.coord([idx, 0]);
              return {
                type: "text",
                style: {
                  text: "N/A",
                  x: zeroPt[0],
                  y: zeroPt[1] - 8,
                  textAlign: "center",
                  textVerticalAlign: "bottom",
                  fill: pal.text,
                  fontSize: 10,
                  fontFamily: "var(--font-jetbrains-mono)",
                  opacity: 0.7,
                },
              };
            }

            const topVal = Math.max(yStartVal, yEndVal);
            const botVal = Math.min(yStartVal, yEndVal);

            const topPt = api.coord([idx, topVal]);
            const botPt = api.coord([idx, botVal]);
            const catWidth = api.size!([1, 0]) as number[];
            const barWidth = Math.min(46, Math.max(18, catWidth[0] * 0.62));
            const rawHeight = botPt[1] - topPt[1];
            const height = Math.max(2, rawHeight);
            const x = topPt[0] - barWidth / 2;
            const y = topPt[1];

            const fillColor =
              kind === 0 ? pal.blue : kind === 1 ? pal.emerald : pal.crimson;
            const deltaB = yEndVal - yStartVal;
            const labelText =
              kind === 0
                ? `${yEndVal < 0 ? "-" : ""}$${Math.abs(yEndVal).toFixed(1)}B`
                : `${deltaB >= 0 ? "+" : "-"}$${Math.abs(deltaB).toFixed(1)}B`;
            const isBelow = (kind === 0 && yEndVal < 0) || (kind === 2 && deltaB < 0);

            return {
              type: "group",
              children: [
                {
                  type: "rect",
                  shape: { x, y, width: barWidth, height, r: 3 },
                  style: { fill: fillColor },
                },
                {
                  type: "text",
                  style: {
                    text: labelText,
                    x: topPt[0],
                    y: isBelow ? y + height + 11 : y - 6,
                    textAlign: "center",
                    textVerticalAlign: isBelow ? "top" : "bottom",
                    fill: kind === 0 ? pal.textStrong : fillColor,
                    fontSize: 10,
                    fontFamily: "var(--font-jetbrains-mono)",
                  },
                },
              ],
            };
          },
          encode: { x: 0, y: [1, 2] },
          data: barData,
        },
      ],
    };
  }, [bridge, pal]);

  // 5-Step DuPont Trend Chart
  const dupontOption = useMemo<EChartsOption>(() => {
    const years = data.dupont_5y.map((d) => `FY${d.fiscal_year}`);
    const roeSeries = data.dupont_5y.map((d) =>
      d.roe.value !== null ? Number((d.roe.value * 100).toFixed(2)) : null
    );
    const marginSeries = data.dupont_5y.map((d) =>
      d.operating_margin.value !== null ? Number((d.operating_margin.value * 100).toFixed(2)) : null
    );
    const turnoverSeries = data.dupont_5y.map((d) =>
      d.asset_turnover.value !== null ? Number(d.asset_turnover.value.toFixed(2)) : null
    );
    const levSeries = data.dupont_5y.map((d) =>
      d.financial_leverage.value !== null ? Number(d.financial_leverage.value.toFixed(2)) : null
    );

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: pal.tooltipBg,
        borderColor: pal.tooltipBorder,
        textStyle: { color: pal.textStrong, fontSize: 11 },
      },
      legend: {
        top: 0,
        textStyle: { color: pal.text, fontSize: 11 },
      },
      grid: { left: 52, right: 52, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: years,
        axisLabel: { color: pal.text, fontSize: 11 },
        axisLine: { lineStyle: { color: pal.axisLine } },
      },
      yAxis: [
        {
          type: "value",
          name: "%",
          nameTextStyle: { color: pal.text, fontSize: 10 },
          axisLabel: { color: pal.text, fontSize: 10, formatter: (v: number) => `${v}%` },
          splitLine: { lineStyle: { color: pal.grid } },
        },
        {
          type: "value",
          name: "x",
          nameTextStyle: { color: pal.text, fontSize: 10 },
          axisLabel: { color: pal.text, fontSize: 10, formatter: (v: number) => `${v}x` },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: "ROE (%)",
          type: "line",
          smooth: true,
          connectNulls: false,
          symbolSize: 6,
          lineStyle: { width: 2.5, color: pal.blue },
          itemStyle: { color: pal.blue },
          data: roeSeries,
        },
        {
          name: "Op Margin (%)",
          type: "line",
          smooth: true,
          symbolSize: 5,
          lineStyle: { width: 2, color: pal.emerald },
          itemStyle: { color: pal.emerald },
          data: marginSeries,
        },
        {
          name: "Asset Turnover (x)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 5,
          lineStyle: { width: 1.75, type: "dashed", color: pal.cyan },
          itemStyle: { color: pal.cyan },
          data: turnoverSeries,
        },
        {
          name: "Leverage (x)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          connectNulls: false,
          symbolSize: 5,
          lineStyle: { width: 1.75, type: "dotted", color: pal.amber },
          itemStyle: { color: pal.amber },
          data: levSeries,
        },
      ],
    };
  }, [data.dupont_5y, pal]);

  const activeFcfMetric = deductSbc ? bridge?.fcf_ex_sbc : bridge?.standard_fcf;
  const activeFcfMargin = deductSbc ? bridge?.fcf_margin_ex_sbc : bridge?.fcf_margin;
  const activeFcfConv = deductSbc
    ? (bridge?.fcf_conversion_ex_sbc_pct ?? bridge?.fcf_conversion_pct)
    : bridge?.fcf_conversion_pct;
  const hasNegOrThinEquity = data.dupont_5y.some(
    (d) => d.status === "NOT_MEANINGFUL" || d.status === "CAUTION"
  );

  return (
    <div className="space-y-5">
      {/* KPI Ribbon */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {/* Beneish */}
        <div className="gb-card p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
              Beneish M-Score
            </span>
            <span
              className={`px-1.5 py-0.5 text-[10px] font-semibold rounded ${statusBadgeClasses(
                data.beneish?.status
              )}`}
            >
              {(data.beneish?.status ?? "N/A").replace(/_/g, " ")}
            </span>
          </div>
          <div className="text-2xl font-semibold text-[var(--text-primary)]">
            <AuditedNumber metric={data.beneish?.m_score} onAudit={onAudit} />
          </div>
          <div className="text-[11px] text-[var(--text-muted)]">
            Threshold: &gt; -1.78 flags risk
          </div>
        </div>

        {/* Piotroski */}
        <div className="gb-card p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
              Piotroski F-Score
            </span>
            <span
              className={`px-1.5 py-0.5 text-[10px] font-semibold rounded ${statusBadgeClasses(
                data.piotroski.status
              )}`}
            >
              {data.piotroski.status.replace(/_/g, " ")}
            </span>
          </div>
          <div className="text-2xl font-semibold text-[var(--text-primary)]">
            <AuditedNumber
              metric={data.piotroski.score}
              displayValue={
                data.piotroski.score.value !== null
                  ? `${Math.round(data.piotroski.score.value)}/${data.piotroski.max_possible_score}`
                  : "N/M"
              }
              onAudit={onAudit}
            />
          </div>
          <div className="text-[11px] text-[var(--text-muted)]">
            7–9 Strong · 4–6 Mod · 0–3 Weak
          </div>
        </div>

        {/* Altman Z */}
        <div className="gb-card p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
              {data.altman_z.z_score.label.includes("Z''") ? "Altman Z''-Score" : "Altman Z-Score"}
            </span>
            <span
              className={`px-1.5 py-0.5 text-[10px] font-semibold rounded ${statusBadgeClasses(
                data.altman_z.status
              )}`}
            >
              {data.altman_z.status.replace(/_/g, " ")}
            </span>
          </div>
          <div className="text-2xl font-semibold text-[var(--text-primary)]">
            <AuditedNumber metric={data.altman_z.z_score} onAudit={onAudit} />
          </div>
          <div className="text-[11px] text-[var(--text-muted)]">
            {data.altman_z.z_score.label.includes("Z''")
              ? ">2.60 Safe · <1.10 Distress (Non-Mfg)"
              : ">2.99 Safe · <1.81 Distress (Mfg)"}
          </div>
        </div>

        {/* Sloan Accruals */}
        <div className="gb-card p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
              Sloan Accruals
            </span>
            <span
              className={`px-1.5 py-0.5 text-[10px] font-semibold rounded ${statusBadgeClasses(
                data.sloan_accruals.status
              )}`}
            >
              {data.sloan_accruals.status.replace(/_/g, " ")}
            </span>
          </div>
          <div className="text-2xl font-semibold text-[var(--text-primary)]">
            <AuditedNumber metric={data.sloan_accruals} onAudit={onAudit} />
          </div>
          <div className="text-[11px] text-[var(--text-muted)]">
            (NI − OCF) / Avg Assets
          </div>
        </div>

        {/* FCF / Margin (SBC aware) */}
        <div
          className={`gb-card p-4 space-y-2 ${
            deductSbc ? "ring-1 ring-amber-500/40" : ""
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
              {deductSbc ? "FCF ex-SBC" : "Standard FCF"}
            </span>
            {deductSbc && (
              <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-amber-500/15 text-amber-500 border border-amber-500/30">
                SBC ADJ
              </span>
            )}
          </div>
          <div className="text-2xl font-semibold text-[var(--text-primary)]">
            <AuditedNumber metric={activeFcfMetric} highlight={deductSbc} onAudit={onAudit} />
          </div>
          <div className="text-[11px] text-[var(--text-muted)] flex items-center justify-between">
            <span>
              Margin: <AuditedNumber metric={activeFcfMargin} highlight={deductSbc} onAudit={onAudit} />
            </span>
            <span>
              Conv: <AuditedNumber metric={activeFcfConv} highlight={deductSbc} onAudit={onAudit} />
            </span>
          </div>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {/* Cash Conversion Bridge */}
        <div className="gb-card p-5 space-y-3">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Cash Conversion Bridge (FY{bridge?.fiscal_year ?? "—"})
              </h2>
              <p className="text-xs text-[var(--text-muted)] mt-0.5">
                Net Income → OCF → Free Cash Flow{deductSbc ? " → FCF ex-SBC" : ""}
              </p>
            </div>
            <div className="text-right text-[11px] text-[var(--text-muted)] font-mono">
              SBC / OCF:{" "}
              <AuditedNumber metric={bridge?.sbc_pct_of_ocf} onAudit={onAudit} />
            </div>
          </div>

          {bridge?.guardrail_note && (
            <div className="px-3 py-2 rounded bg-amber-500/10 border border-amber-500/25 text-[11px] text-amber-700 dark:text-amber-300">
              {bridge.guardrail_note}
            </div>
          )}

          {bridge && bridge.steps.length > 0 ? (
            <EChartBox option={waterfallOption} height={310} />
          ) : (
            <div className="h-[310px] flex items-center justify-center text-xs text-[var(--text-muted)]">
              Insufficient cash flow data.
            </div>
          )}
        </div>

        {/* 5-Step DuPont Trend */}
        <div className="gb-card p-5 space-y-3">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                5-Step DuPont ROE Decomposition (5Y)
              </h2>
              <p className="text-xs text-[var(--text-muted)] mt-0.5">
                Tax Burden × Interest Burden × Operating Margin × Asset Turnover × Leverage
              </p>
            </div>
          </div>

          {hasNegOrThinEquity && (
            <div className="px-3 py-2 rounded bg-amber-500/10 border border-amber-500/25 flex items-start gap-2 text-[11px] text-amber-700 dark:text-amber-300">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
              <span>
                Negative or thin stockholders&apos; equity detected in one or more years — ROE and
                leverage multiplier are suppressed or flagged CAUTION to avoid distortion.
              </span>
            </div>
          )}

          <EChartBox option={dupontOption} height={260} />

          {/* Compact DuPont Table */}
          <div className="overflow-x-auto">
            <table className="w-full text-[11px] font-mono tabular-nums border-t border-[var(--border-subtle)]">
              <thead>
                <tr className="text-[var(--text-muted)] uppercase tracking-wider text-left">
                  <th className="py-1.5 pr-2 font-medium">Year</th>
                  <th className="py-1.5 px-2 text-right font-medium">ROE</th>
                  <th className="py-1.5 px-2 text-right font-medium">Tax B.</th>
                  <th className="py-1.5 px-2 text-right font-medium">Int B.</th>
                  <th className="py-1.5 px-2 text-right font-medium">Op Mgn</th>
                  <th className="py-1.5 px-2 text-right font-medium">Turn</th>
                  <th className="py-1.5 pl-2 text-right font-medium">Lev</th>
                </tr>
              </thead>
              <tbody>
                {data.dupont_5y.map((d) => (
                  <tr
                    key={d.fiscal_year}
                    className="border-t border-[var(--border-subtle)]/60 text-[var(--text-primary)]"
                  >
                    <td className="py-1.5 pr-2 flex items-center gap-1.5">
                      FY{d.fiscal_year}
                      {d.status === "CAUTION" && (
                        <span className="px-1 text-[9px] rounded bg-amber-500/15 text-amber-500">
                          THIN EQ
                        </span>
                      )}
                      {d.status === "NOT_MEANINGFUL" && (
                        <span className="px-1 text-[9px] rounded bg-slate-500/15 text-slate-400">
                          NEG EQ
                        </span>
                      )}
                    </td>
                    <td className="py-1.5 px-2 text-right">
                      <AuditedNumber metric={d.roe} onAudit={onAudit} />
                    </td>
                    <td className="py-1.5 px-2 text-right">
                      <AuditedNumber metric={d.tax_burden} onAudit={onAudit} />
                    </td>
                    <td className="py-1.5 px-2 text-right">
                      <AuditedNumber metric={d.interest_burden} onAudit={onAudit} />
                    </td>
                    <td className="py-1.5 px-2 text-right">
                      <AuditedNumber metric={d.operating_margin} onAudit={onAudit} />
                    </td>
                    <td className="py-1.5 px-2 text-right">
                      <AuditedNumber metric={d.asset_turnover} onAudit={onAudit} />
                    </td>
                    <td className="py-1.5 pl-2 text-right">
                      <AuditedNumber metric={d.financial_leverage} onAudit={onAudit} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Expandable Forensic Scorecards */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {/* Beneish 8-Variable */}
        <div className="gb-card overflow-hidden">
          <button
            type="button"
            onClick={() => setBeneishOpen((v) => !v)}
            className="w-full px-5 py-3.5 flex items-center justify-between hover:bg-[var(--bg-elevated)]/50 transition-colors cursor-pointer"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
              {beneishOpen ? (
                <ChevronDown className="w-4 h-4 text-[var(--text-muted)]" />
              ) : (
                <ChevronRight className="w-4 h-4 text-[var(--text-muted)]" />
              )}
              Beneish 8-Variable M-Score Breakdown
              {data.beneish?.fiscal_year ? (
                <span className="text-xs font-mono text-[var(--text-muted)]">
                  (FY{data.beneish.fiscal_year})
                </span>
              ) : null}
            </div>
            <span
              className={`px-2 py-0.5 text-[10px] font-semibold rounded ${statusBadgeClasses(
                data.beneish?.status
              )}`}
            >
              {(data.beneish?.status ?? "N/A").replace(/_/g, " ")}
            </span>
          </button>

          {beneishOpen && (
            <div className="px-5 pb-4 border-t border-[var(--border-subtle)] pt-3">
              {data.beneish?.status === "DISABLED_BY_GUARDRAIL" ? (
                <div className="flex items-start gap-2.5 text-xs text-amber-600 dark:text-amber-400 py-2">
                  <Lock className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{data.beneish.m_score.rationale}</span>
                </div>
              ) : data.beneish && data.beneish.components.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-[10px] uppercase tracking-wider text-[var(--text-muted)] text-left border-b border-[var(--border-subtle)]">
                        <th className="py-1.5 pr-2 font-medium">Index</th>
                        <th className="py-1.5 px-2 font-medium">Driver</th>
                        <th className="py-1.5 pl-2 text-right font-medium">Value</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.beneish.components.map((c) => (
                        <tr
                          key={c.key}
                          className="border-b border-[var(--border-subtle)]/50 last:border-b-0"
                        >
                          <td className="py-2 pr-2 font-mono font-semibold text-[var(--accent-blue)]">
                            {c.key}
                          </td>
                          <td className="py-2 px-2 text-[var(--text-secondary)]">
                            <div>{c.label}</div>
                            <div className="text-[10px] font-mono text-[var(--text-muted)]">
                              {cleanFormulaText(c.formula)}
                            </div>
                          </td>
                          <td className="py-2 pl-2 text-right font-mono tabular-nums font-medium">
                            <button
                              type="button"
                              onClick={() =>
                                onAudit({
                                  title: `${c.key} — ${c.label}`,
                                  formattedValue: c.value !== null ? fmtDecimal(c.value, 3) : "N/M",
                                  status: c.value !== null ? "OK" : "UNAVAILABLE",
                                  formula: c.formula,
                                  rationale: c.note,
                                  inputs: c.inputs,
                                })
                              }
                              className="border-b border-dotted border-slate-500/50 hover:border-blue-400 cursor-pointer"
                            >
                              {c.value !== null ? fmtDecimal(c.value, 3) : "N/M"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-xs text-[var(--text-muted)] py-2">
                  Insufficient consecutive annual filings for Beneish M-Score.
                </p>
              )}
            </div>
          )}
        </div>

        {/* Piotroski 9-Signal */}
        <div className="gb-card overflow-hidden">
          <button
            type="button"
            onClick={() => setPiotroskiOpen((v) => !v)}
            className="w-full px-5 py-3.5 flex items-center justify-between hover:bg-[var(--bg-elevated)]/50 transition-colors cursor-pointer"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
              {piotroskiOpen ? (
                <ChevronDown className="w-4 h-4 text-[var(--text-muted)]" />
              ) : (
                <ChevronRight className="w-4 h-4 text-[var(--text-muted)]" />
              )}
              Piotroski F-Score Signals
              {data.piotroski.fiscal_year ? (
                <span className="text-xs font-mono text-[var(--text-muted)]">
                  (FY{data.piotroski.fiscal_year})
                </span>
              ) : null}
            </div>
            <span className="text-xs font-mono font-semibold text-[var(--text-primary)]">
              {data.piotroski.score.value !== null
                ? `${Math.round(data.piotroski.score.value)}/${data.piotroski.max_possible_score}`
                : "N/M"}
            </span>
          </button>

          {piotroskiOpen && (
            <div className="px-5 pb-4 border-t border-[var(--border-subtle)] pt-3 space-y-2">
              {data.piotroski.signals.map((sig) => (
                <div
                  key={sig.key}
                  className="flex items-start justify-between gap-3 py-1.5 border-b border-[var(--border-subtle)]/50 last:border-b-0"
                >
                  <div className="flex items-start gap-2 min-w-0">
                    {sig.status === "PASS" && (
                      <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
                    )}
                    {sig.status === "FAIL" && (
                      <XCircle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
                    )}
                    {sig.status === "WARNING_SPLIT_UNADJUSTED" && (
                      <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
                    )}
                    {sig.status === "MISSING_DATA" && (
                      <span className="w-4 h-4 rounded-full border border-[var(--border-strong)] shrink-0 mt-0.5 inline-block" />
                    )}
                    <div className="min-w-0">
                      <button
                        type="button"
                        onClick={() =>
                          onAudit({
                            title: `Piotroski: ${sig.label}`,
                            formattedValue: sig.status.replace(/_/g, " "),
                            status:
                              sig.status === "PASS"
                                ? "STRONG"
                                : sig.status === "FAIL"
                                  ? "WEAK"
                                  : "CAUTION",
                            formula: sig.formula,
                            rationale: sig.note,
                            inputs: sig.inputs,
                          })
                        }
                        className="text-left text-xs font-medium text-[var(--text-primary)] hover:text-[var(--accent-blue)] cursor-pointer"
                      >
                        {sig.label}
                      </button>
                      <div className="text-[10px] text-[var(--text-muted)] font-mono">
                        {sig.category.replace(/_/g, " ")} · {cleanFormulaText(sig.formula)}
                      </div>
                      {sig.note && (
                        <div className="text-[10px] text-amber-600 dark:text-amber-400 mt-0.5">
                          {sig.note}
                        </div>
                      )}
                    </div>
                  </div>
                  <span
                    className={`px-1.5 py-0.5 text-[10px] font-mono font-semibold rounded shrink-0 ${
                      sig.status === "PASS"
                        ? "bg-emerald-500/12 text-emerald-500"
                        : sig.status === "FAIL"
                          ? "bg-rose-500/12 text-rose-500"
                          : "bg-amber-500/12 text-amber-500"
                    }`}
                  >
                    {sig.status === "WARNING_SPLIT_UNADJUSTED"
                      ? "SPLIT?"
                      : sig.status === "MISSING_DATA"
                        ? "N/A"
                        : sig.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

    </div>
  );
}
