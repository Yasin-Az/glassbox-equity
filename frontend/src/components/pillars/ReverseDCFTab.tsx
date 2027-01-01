"use client";

import React, { useMemo, useState } from "react";
import { Lock, RotateCcw, AlertTriangle, Loader2, Sparkles } from "lucide-react";
import type { EChartsOption } from "echarts";
import type { AuditPayload, ReverseDCFRequest, ReverseDCFResponse } from "@/lib/types";
import { fmtCurrencyCompact, fmtDecimal, fmtPercent } from "@/lib/formatters";
import { EChartBox } from "@/components/charts/EChartBox";
import { AuditedNumber } from "@/components/audit/AuditedNumber";
import { getChartPalette, useTheme } from "@/components/layout/ThemeProvider";

interface ReverseDCFTabProps {
  data: ReverseDCFResponse;
  overrides: ReverseDCFRequest;
  loading: boolean;
  onChangeOverrides: (next: ReverseDCFRequest) => void;
  onResetOverrides: () => void;
  onAudit: (payload: AuditPayload) => void;
}

export function ReverseDCFTab({
  data,
  overrides,
  loading,
  onChangeOverrides,
  onResetOverrides,
  onAudit,
}: ReverseDCFTabProps) {
  const { theme } = useTheme();
  const pal = getChartPalette(theme);
  const [heatmapMode, setHeatmapMode] = useState<"cagr" | "vs_mc">("cagr");

  const isDisabled = data.status === "DISABLED_BY_GUARDRAIL";
  const forecastYears = overrides.forecast_years ?? data.forecast_years ?? 5;

  const currentMargin =
    overrides.target_margin ?? data.assumptions.target_margin?.value ?? 0.2;
  const currentStc =
    overrides.sales_to_capital ?? data.assumptions.sales_to_capital?.value ?? 2.0;
  const currentErp = overrides.erp ?? data.wacc_buildup?.erp.value ?? 0.046;
  const currentTg =
    overrides.terminal_growth ?? data.assumptions.terminal_growth?.value ?? 0.025;

  // 5x5 Sensitivity Heatmap Option
  const heatmapOption = useMemo<EChartsOption>(() => {
    const hm = data.sensitivity_heatmap;
    if (!hm || hm.cells.length === 0) return {};

    const xLabels = hm.wacc_axis.map((w) => `${(w * 100).toFixed(2)}%`);
    const yLabels = hm.margin_axis.map((m) => `${(m * 100).toFixed(1)}%`);

    const heatData: [number, number, number | string][] = [];
    let minV = Infinity;
    let maxV = -Infinity;

    for (const cell of hm.cells) {
      const xi = hm.wacc_axis.indexOf(cell.wacc);
      const yi = hm.margin_axis.indexOf(cell.margin);
      if (xi < 0 || yi < 0) continue;
      const raw = heatmapMode === "cagr" ? cell.implied_cagr : cell.vs_market_cap_pct;
      if (raw === null || raw === undefined) {
        heatData.push([xi, yi, "-"]);
      } else {
        const pct = Number((raw * 100).toFixed(1));
        heatData.push([xi, yi, pct]);
        minV = Math.min(minV, pct);
        maxV = Math.max(maxV, pct);
      }
    }

    if (!Number.isFinite(minV)) {
      minV = -50;
      maxV = 50;
    }

    return {
      backgroundColor: "transparent",
      tooltip: {
        position: "top",
        backgroundColor: pal.tooltipBg,
        borderColor: pal.tooltipBorder,
        textStyle: { color: pal.textStrong, fontSize: 11 },
        formatter: (params: unknown) => {
          const p = params as { data: [number, number, number | string] };
          const [xi, yi, val] = p.data;
          const cell = hm.cells.find(
            (c) => c.wacc === hm.wacc_axis[xi] && c.margin === hm.margin_axis[yi]
          );
          if (!cell) return "";
          return `
            <div style="font-family:var(--font-jetbrains-mono);font-size:11px;line-height:1.5;">
              <div>Margin: <b>${(cell.margin * 100).toFixed(1)}%</b> | WACC: <b>${(cell.wacc * 100).toFixed(2)}%</b></div>
              <div>Implied ${forecastYears}Y CAGR: <b>${cell.implied_cagr !== null ? `${(cell.implied_cagr * 100).toFixed(1)}%` : "N/M"}</b></div>
              <div>Implied Eq vs Mkt Cap: <b>${cell.vs_market_cap_pct !== null ? `${(cell.vs_market_cap_pct * 100).toFixed(1)}%` : "N/M"}</b></div>
              <div>Implied EV: <b>${fmtCurrencyCompact(cell.implied_ev)}</b></div>
              <div style="color:${pal.text};margin-top:2px;">${typeof val === "number" ? "" : "No root in [-45%, +175%]"}</div>
            </div>`;
        },
      },
      grid: { left: 68, right: 24, top: 20, bottom: 56 },
      xAxis: {
        type: "category",
        name: "WACC",
        nameLocation: "middle",
        nameGap: 32,
        nameTextStyle: { color: pal.text, fontSize: 11 },
        data: xLabels,
        axisLabel: { color: pal.text, fontSize: 10 },
        splitArea: { show: false },
      },
      yAxis: {
        type: "category",
        name: "Op Margin",
        nameLocation: "middle",
        nameGap: 50,
        nameTextStyle: { color: pal.text, fontSize: 11 },
        data: yLabels,
        axisLabel: { color: pal.text, fontSize: 10 },
        splitArea: { show: false },
      },
      visualMap: {
        min: heatmapMode === "vs_mc" ? -60 : Math.min(minV, 0),
        max: heatmapMode === "vs_mc" ? 60 : Math.max(maxV, 30),
        calculable: false,
        show: false,
        inRange:
          heatmapMode === "vs_mc"
            ? { color: [pal.crimson, pal.isDark ? "#1e293b" : "#e2e8f0", pal.emerald] }
            : { color: [pal.emerald, pal.amber, pal.crimson] },
      },
      series: [
        {
          name: "Sensitivity",
          type: "heatmap",
          data: heatData,
          label: {
            show: true,
            color: pal.isDark ? "#f8fafc" : "#0f172a",
            fontSize: 11,
            fontFamily: "var(--font-jetbrains-mono)",
            formatter: (params: unknown) => {
              const p = params as { data: [number, number, number | string] };
              const v = p.data[2];
              if (typeof v !== "number") return "N/M";
              return `${heatmapMode === "vs_mc" && v > 0 ? "+" : ""}${v.toFixed(1)}%`;
            },
          },
          itemStyle: {
            borderColor: pal.surface,
            borderWidth: 2,
            borderRadius: 4,
          },
        },
      ],
    };
  }, [data.sensitivity_heatmap, heatmapMode, forecastYears, pal]);

  if (isDisabled) {
    return (
      <div className="gb-card p-10 flex flex-col items-center justify-center text-center gap-3">
        <Lock className="w-8 h-8 text-amber-500" />
        <h2 className="text-base font-semibold text-[var(--text-primary)]">
          FCFF Reverse DCF Disabled by Sector Guardrail ({data.sector_category.replace(/_/g, " ")})
        </h2>
        <p className="max-w-xl text-xs text-[var(--text-secondary)] leading-relaxed">
          {data.diagnostic_note}
        </p>
      </div>
    );
  }

  const vd = data.value_decomposition;
  const pvgoPct = vd?.pvgo_pct_of_ev.value ?? null;
  const clampedPvgo = pvgoPct !== null ? Math.max(0, Math.min(100, pvgoPct * 100)) : 0;
  const steadyPct = pvgoPct !== null ? Math.max(0, 100 - clampedPvgo) : 0;

  return (
    <div className="space-y-5">
      {/* SBC note + Horizon toggle */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 px-4 py-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="text-xs text-[var(--text-secondary)] leading-relaxed">
          {data.sbc_note.includes(":") ? (
            <>
              <span className="font-semibold text-[var(--text-primary)]">
                {data.sbc_note.slice(0, data.sbc_note.indexOf(":") + 1)}
              </span>
              {data.sbc_note.slice(data.sbc_note.indexOf(":") + 1)}
            </>
          ) : (
            data.sbc_note
          )}
        </div>
        <div className="flex items-center gap-1 shrink-0 bg-[var(--bg-canvas)] p-1 rounded-md border border-[var(--border-subtle)]">
          {([5, 10] as const).map((yr) => (
            <button
              key={yr}
              type="button"
              onClick={() => onChangeOverrides({ ...overrides, forecast_years: yr })}
              className={`px-3 py-1 rounded text-xs font-mono font-semibold transition-colors cursor-pointer ${
                forecastYears === yr
                  ? "bg-[var(--accent-blue)] text-white"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {yr}Y
            </button>
          ))}
        </div>
      </div>

      {/* Implied vs Historical Callout Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
        <div
          className={`gb-card p-4 space-y-1.5 ${
            !data.deduct_sbc ? "ring-1 ring-amber-500/40" : ""
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
              Implied {forecastYears}Y CAGR
            </span>
            {loading && <Loader2 className="w-3.5 h-3.5 animate-spin text-[var(--accent-blue)]" />}
          </div>
          <div className="text-3xl font-semibold text-[var(--accent-blue)]">
            <AuditedNumber
              metric={data.implied_5y_revenue_cagr}
              highlight={!data.deduct_sbc}
              onAudit={onAudit}
            />
          </div>
          <div className="text-[11px] text-[var(--text-muted)]">
            Required to justify current EV
          </div>
        </div>

        <div className="gb-card p-4 space-y-1.5">
          <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
            Historical Revenue CAGR
          </div>
          <div className="text-3xl font-semibold text-[var(--text-primary)]">
            <AuditedNumber metric={data.historical_5y_revenue_cagr} onAudit={onAudit} />
          </div>
          <div className="text-[11px] text-[var(--text-muted)]">
            Actual SEC EDGAR pace
          </div>
        </div>

        <div className="gb-card p-4 space-y-1.5">
          <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
            Expectations Gap
          </div>
          <div className="text-3xl font-semibold text-[var(--text-primary)]">
            <AuditedNumber metric={data.implied_vs_historical_spread} onAudit={onAudit} />
          </div>
          <div className="text-[11px] text-[var(--text-muted)] truncate">
            {data.implied_vs_historical_spread.interpretation ?? "Implied − Historical"}
          </div>
        </div>

        <div className="gb-card p-4 space-y-1.5">
          <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
            PVGO % of EV
          </div>
          <div className="text-3xl font-semibold text-[var(--text-primary)]">
            <AuditedNumber metric={vd?.pvgo_pct_of_ev} onAudit={onAudit} />
          </div>
          <div className="text-[11px] text-[var(--text-muted)]">
            Term Reinv:{" "}
            <span className="font-mono">
              {data.terminal_reinvestment_rate !== null
                ? fmtPercent(data.terminal_reinvestment_rate, 1)
                : "N/A"}
            </span>
          </div>
        </div>
      </div>

      {/* Actionable Diagnostic Banner when non-convergent */}
      {data.status === "NOT_MEANINGFUL" && data.diagnostic_note && (
        <div className="rounded-lg border border-amber-500/35 bg-amber-500/10 px-4 py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-start gap-2.5 text-xs text-amber-800 dark:text-amber-200 leading-relaxed">
            <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold">Solver Non-Convergent: </span>
              {data.diagnostic_note}
            </div>
          </div>
          <button
            type="button"
            onClick={() =>
              onChangeOverrides({
                ...overrides,
                target_margin: Math.max(0.15, Number((currentMargin + 0.1).toFixed(2))),
              })
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium bg-amber-500/20 border border-amber-500/40 text-amber-700 dark:text-amber-200 hover:bg-amber-500/30 shrink-0 cursor-pointer"
          >
            <Sparkles className="w-3.5 h-3.5" />
            Test higher margin ({((Math.max(0.15, currentMargin + 0.1)) * 100).toFixed(0)}%)
          </button>
        </div>
      )}

      {/* Value Split Bar */}
      {vd && (
        <div className="gb-card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Enterprise Value Decomposition: Steady-State vs. PVGO
              </h2>
              <p className="text-xs text-[var(--text-muted)] mt-0.5">
                Current earnings power (NOPAT / WACC) vs. implied present value of future growth
              </p>
            </div>
            <div className="flex items-center gap-4 text-xs font-mono">
              <span>
                EV: <AuditedNumber metric={vd.enterprise_value} onAudit={onAudit} />
              </span>
              <span>
                NOPAT TTM: <AuditedNumber metric={vd.nopat_ttm} onAudit={onAudit} />
              </span>
            </div>
          </div>

          <div className="w-full h-8 rounded-md overflow-hidden flex border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
            <div
              className="h-full bg-emerald-500/75 flex items-center justify-center text-[11px] font-mono font-semibold text-white transition-all duration-300"
              style={{ width: `${steadyPct}%` }}
            >
              {steadyPct >= 14 ? `Steady-State ${steadyPct.toFixed(1)}%` : ""}
            </div>
            <div
              className="h-full bg-blue-500/80 flex items-center justify-center text-[11px] font-mono font-semibold text-white transition-all duration-300"
              style={{ width: `${clampedPvgo}%` }}
            >
              {clampedPvgo >= 14 ? `PVGO ${clampedPvgo.toFixed(1)}%` : ""}
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs pt-1">
            <div>
              <span className="text-[var(--text-muted)] block text-[10px] uppercase">Steady-State EV</span>
              <AuditedNumber metric={vd.steady_state_ev} onAudit={onAudit} className="font-semibold" />
            </div>
            <div>
              <span className="text-[var(--text-muted)] block text-[10px] uppercase">PVGO</span>
              <AuditedNumber metric={vd.pvgo} onAudit={onAudit} className="font-semibold" />
            </div>
            <div>
              <span className="text-[var(--text-muted)] block text-[10px] uppercase">WACC</span>
              <AuditedNumber metric={data.wacc_buildup?.wacc} onAudit={onAudit} className="font-semibold" />
            </div>
            <div>
              <span className="text-[var(--text-muted)] block text-[10px] uppercase">Effective Tax Rate</span>
              <AuditedNumber metric={data.assumptions.effective_tax_rate} onAudit={onAudit} className="font-semibold" />
            </div>
          </div>
        </div>
      )}

      {/* Interactive Sliders + 5x5 Sensitivity Heatmap */}
      <div className="grid grid-cols-1 xl:grid-cols-5 gap-4">
        {/* Sliders */}
        <div className="gb-card p-5 xl:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Interactive Economic Levers
            </h2>
            <button
              type="button"
              onClick={onResetOverrides}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <RotateCcw className="w-3 h-3" />
              Reset Defaults
            </button>
          </div>

          {/* Target Operating Margin */}
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="text-[var(--text-secondary)]">Target Operating Margin</span>
              <span className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {(currentMargin * 100).toFixed(1)}%
              </span>
            </div>
            <input
              type="range"
              min={-0.1}
              max={0.8}
              step={0.005}
              value={currentMargin}
              onChange={(e) =>
                onChangeOverrides({ ...overrides, target_margin: Number(e.target.value) })
              }
              className="gb-slider w-full"
            />
            <div className="flex justify-between text-[10px] font-mono text-[var(--text-muted)]">
              <span>-10%</span>
              <span>80%</span>
            </div>
          </div>

          {/* Sales to Capital */}
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="text-[var(--text-secondary)]">Sales-to-Capital Ratio</span>
              <span className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {fmtDecimal(currentStc, 2)}x
              </span>
            </div>
            <input
              type="range"
              min={0.3}
              max={10.0}
              step={0.1}
              value={currentStc}
              onChange={(e) =>
                onChangeOverrides({ ...overrides, sales_to_capital: Number(e.target.value) })
              }
              className="gb-slider w-full"
            />
            <div className="flex justify-between text-[10px] font-mono text-[var(--text-muted)]">
              <span>0.30x (capital heavy)</span>
              <span>10.00x (asset light)</span>
            </div>
          </div>

          {/* ERP */}
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="text-[var(--text-secondary)]">Equity Risk Premium (ERP)</span>
              <span className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {(currentErp * 100).toFixed(2)}%
              </span>
            </div>
            <input
              type="range"
              min={0.025}
              max={0.08}
              step={0.001}
              value={currentErp}
              onChange={(e) => onChangeOverrides({ ...overrides, erp: Number(e.target.value) })}
              className="gb-slider w-full"
            />
            <div className="flex justify-between text-[10px] font-mono text-[var(--text-muted)]">
              <span>2.50%</span>
              <span>8.00%</span>
            </div>
          </div>

          {/* Terminal Growth */}
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="text-[var(--text-secondary)]">Terminal Growth Rate</span>
              <span className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {(currentTg * 100).toFixed(2)}%
              </span>
            </div>
            <input
              type="range"
              min={0.0}
              max={0.035}
              step={0.001}
              value={currentTg}
              onChange={(e) =>
                onChangeOverrides({ ...overrides, terminal_growth: Number(e.target.value) })
              }
              className="gb-slider w-full"
            />
            <div className="flex justify-between text-[10px] font-mono text-[var(--text-muted)]">
              <span>0.00%</span>
              <span>3.50% cap</span>
            </div>
          </div>

          <p className="text-[11px] text-[var(--text-muted)] pt-2 border-t border-[var(--border-subtle)] leading-relaxed">
            Terminal Value uses Damodaran&apos;s steady-state Year N+1 reinvestment rule (
            <span className="font-mono">g_term</span>), capped at 90% of NOPAT<sub>N+1</sub>.
          </p>
        </div>

        {/* Heatmap */}
        <div className="gb-card p-5 xl:col-span-3 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                5×5 Sensitivity Heatmap (Margin ±400 bps × WACC ±150 bps)
              </h2>
              <p className="text-xs text-[var(--text-muted)] mt-0.5">
                {heatmapMode === "cagr"
                  ? `Market-implied ${forecastYears}Y revenue CAGR required at each cell`
                  : "Implied equity value vs. current market cap at baseline growth"}
              </p>
            </div>
            <div className="flex items-center gap-1 bg-[var(--bg-canvas)] p-1 rounded-md border border-[var(--border-subtle)]">
              <button
                type="button"
                onClick={() => setHeatmapMode("cagr")}
                className={`px-2.5 py-1 rounded text-[11px] font-medium cursor-pointer ${
                  heatmapMode === "cagr"
                    ? "bg-[var(--accent-blue)] text-white"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                Implied g
              </button>
              <button
                type="button"
                onClick={() => setHeatmapMode("vs_mc")}
                className={`px-2.5 py-1 rounded text-[11px] font-medium cursor-pointer ${
                  heatmapMode === "vs_mc"
                    ? "bg-[var(--accent-blue)] text-white"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                vs Mkt Cap
              </button>
            </div>
          </div>

          {data.sensitivity_heatmap ? (
            <EChartBox option={heatmapOption} height={310} />
          ) : (
            <div className="h-[310px] flex items-center justify-center text-xs text-[var(--text-muted)]">
              Heatmap unavailable for current assumptions.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
