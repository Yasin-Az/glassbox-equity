"use client";

import React, { useEffect, useMemo, useState } from "react";
import { Loader2, Lock, Plus, X, AlertCircle } from "lucide-react";
import type { EChartsOption } from "echarts";
import { api } from "@/lib/api";
import type { PeerCompareResponse } from "@/lib/types";
import {
  fmtCurrencyCompact,
  fmtDays,
  fmtDecimal,
  fmtPercent,
} from "@/lib/formatters";
import { EChartBox } from "@/components/charts/EChartBox";
import { getChartPalette, useTheme } from "@/components/layout/ThemeProvider";

const PRESETS: { label: string; tickers: string[] }[] = [
  { label: "Global Semis (TW vs US)", tickers: ["TSM", "UMC", "ASX", "NVDA", "INTC"] },
  { label: "Big Tech", tickers: ["AAPL", "MSFT", "GOOGL", "META"] },
  { label: "Retail", tickers: ["WMT", "COST", "AMZN"] },
  { label: "Semis (US)", tickers: ["NVDA", "INTC"] },
  { label: "Financials", tickers: ["JPM", "BAC"] },
  { label: "Industrials & Energy", tickers: ["TSLA", "BA", "CVX"] },
  { label: "Healthcare + Mega", tickers: ["UNH", "AAPL", "MSFT", "CVX"] },
];

interface PeersTabProps {
  activeTicker: string;
  deductSbc: boolean;
  onSelectTicker: (ticker: string) => void;
}

export function PeersTab({ activeTicker, deductSbc, onSelectTicker }: PeersTabProps) {
  const { theme } = useTheme();
  const pal = getChartPalette(theme);

  const [selectedTickers, setSelectedTickers] = useState<string[]>([
    "AAPL",
    "MSFT",
    "GOOGL",
    "META",
  ]);
  const [customInput, setCustomInput] = useState("");
  const [xAxisMode, setXAxisMode] = useState<"pvgo" | "implied10y">("pvgo");
  const [data, setData] = useState<PeerCompareResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (selectedTickers.length === 0) return;
    setLoading(true);
    setError(null);
    api
      .comparePeers(selectedTickers, deductSbc)
      .then((res) => setData(res))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to compare peers."))
      .finally(() => setLoading(false));
  }, [selectedTickers, deductSbc]);

  const addCustom = (e: React.FormEvent) => {
    e.preventDefault();
    const parts = customInput
      .split(/[\s,]+/)
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean);
    if (parts.length === 0) return;
    setSelectedTickers((prev) => Array.from(new Set([...prev, ...parts])));
    setCustomInput("");
  };

  const removeTicker = (t: string) => {
    setSelectedTickers((prev) => prev.filter((item) => item !== t));
  };

  // Quadrant Scatter Option: ROIC-WACC Spread (Y) vs PVGO % or Implied 10Y CAGR (X)
  const scatterOption = useMemo<EChartsOption>(() => {
    const rows = (data?.rows ?? []).filter((r) => {
      const xRaw = xAxisMode === "pvgo" ? r.pvgo_pct : r.implied_10y_cagr;
      return r.roic_wacc_spread !== null && xRaw !== null;
    });

    const points = rows.map((r) => {
      const xVal = Number((((xAxisMode === "pvgo" ? r.pvgo_pct : r.implied_10y_cagr) ?? 0) * 100).toFixed(1));
      const yVal = Number(((r.roic_wacc_spread ?? 0) * 100).toFixed(1));
      const isCurrent = r.ticker === activeTicker;
      const mc = r.market_cap ?? 100e9;
      const symSize = Math.max(18, Math.min(46, Math.sqrt(mc / 1e11) * 8));
      return {
        name: r.ticker,
        value: [xVal, yVal],
        symbolSize: symSize,
        itemStyle: {
          color:
            yVal >= 0
              ? isCurrent
                ? pal.blue
                : "rgba(16, 185, 129, 0.78)"
              : "rgba(239, 68, 68, 0.75)",
          borderColor: isCurrent ? pal.textStrong : pal.surface,
          borderWidth: isCurrent ? 2.5 : 1.5,
        },
        label: {
          show: true,
          formatter: r.ticker,
          position: "top" as const,
          color: pal.textStrong,
          fontSize: 11,
          fontFamily: "var(--font-jetbrains-mono)",
          fontWeight: "bold" as const,
        },
      };
    });

    const xMid = xAxisMode === "pvgo" ? 50 : 12;

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "item",
        backgroundColor: pal.tooltipBg,
        borderColor: pal.tooltipBorder,
        textStyle: { color: pal.textStrong, fontSize: 11 },
        formatter: (params: unknown) => {
          const p = params as { name: string; value: [number, number] };
          const row = data?.rows.find((r) => r.ticker === p.name);
          if (!row) return p.name;
          return `
            <div style="font-family:var(--font-jetbrains-mono);font-size:11px;line-height:1.5;">
              <div style="font-weight:700;margin-bottom:2px;">${row.ticker} — ${row.name ?? ""}</div>
              <div>ROIC − WACC: <b>${fmtPercent(row.roic_wacc_spread)}</b></div>
              <div>PVGO % EV: <b>${fmtPercent(row.pvgo_pct)}</b></div>
              <div>Implied 10Y g: <b>${fmtPercent(row.implied_10y_cagr)}</b></div>
              <div>FCF Margin${deductSbc ? " (ex-SBC)" : ""}: <b>${fmtPercent(row.fcf_margin)}</b></div>
            </div>`;
        },
      },
      grid: { left: 60, right: 32, top: 36, bottom: 52 },
      xAxis: {
        type: "value",
        name: xAxisMode === "pvgo" ? "PVGO (% of Enterprise Value)" : "Implied 10Y Revenue CAGR (%)",
        nameLocation: "middle",
        nameGap: 32,
        nameTextStyle: { color: pal.text, fontSize: 11 },
        axisLabel: { color: pal.text, fontSize: 10, formatter: (v: number) => `${v}%` },
        splitLine: { lineStyle: { color: pal.grid } },
      },
      yAxis: {
        type: "value",
        name: "ROIC − WACC Spread (pp)",
        nameLocation: "middle",
        nameGap: 44,
        nameTextStyle: { color: pal.text, fontSize: 11 },
        axisLabel: { color: pal.text, fontSize: 10, formatter: (v: number) => `${v}%` },
        splitLine: { lineStyle: { color: pal.grid } },
      },
      series: [
        {
          name: "Peers",
          type: "scatter",
          data: points,
          markLine: {
            silent: true,
            symbol: "none",
            lineStyle: { type: "dashed", color: pal.slate, width: 1.2 },
            data: [{ yAxis: 0 }, { xAxis: xMid }],
            label: { show: false },
          },
        },
      ],
    };
  }, [data, xAxisMode, activeTicker, deductSbc, pal]);

  return (
    <div className="space-y-5">
      {/* Preset Bar + Custom Selector */}
      <div className="gb-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-[11px] uppercase tracking-wider text-[var(--text-muted)] mr-1">
              Presets:
            </span>
            {PRESETS.map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => setSelectedTickers(preset.tickers)}
                className="px-2.5 py-1 rounded text-xs font-medium border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[var(--accent-blue)] transition-colors cursor-pointer"
              >
                {preset.label}
              </button>
            ))}
          </div>

          <form onSubmit={addCustom} className="flex items-center gap-2">
            <input
              type="text"
              value={customInput}
              onChange={(e) => setCustomInput(e.target.value)}
              placeholder="Add tickers (e.g. NVDA, COST)"
              className="h-8 px-3 text-xs font-mono uppercase bg-[var(--bg-canvas)] border border-[var(--border-subtle)] rounded-md text-[var(--text-primary)] placeholder:normal-case placeholder:font-sans placeholder:text-[var(--text-muted)] focus:outline-none focus:border-[var(--accent-blue)]"
            />
            <button
              type="submit"
              className="h-8 px-2.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-xs font-medium text-[var(--text-primary)] inline-flex items-center gap-1 hover:border-[var(--accent-blue)] cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              Add
            </button>
          </form>
        </div>

        {/* Active ticker chips */}
        <div className="flex items-center gap-1.5 flex-wrap">
          {selectedTickers.map((t) => (
            <span
              key={t}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[var(--accent-blue)]/12 border border-[var(--accent-blue)]/30 text-[11px] font-mono font-semibold text-[var(--accent-blue)]"
            >
              {t}
              {selectedTickers.length > 1 && (
                <button
                  type="button"
                  onClick={() => removeTicker(t)}
                  className="hover:text-rose-400 cursor-pointer"
                  aria-label={`Remove ${t}`}
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </span>
          ))}
          {loading && (
            <span className="inline-flex items-center gap-1 text-[11px] text-[var(--text-muted)] ml-2">
              <Loader2 className="w-3 h-3 animate-spin" />
              Comparing live SQLite cache...
            </span>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/35 bg-rose-500/10 px-4 py-3 flex items-center gap-2 text-xs text-rose-500">
          <AlertCircle className="w-4 h-4" />
          <span>{error}</span>
        </div>
      )}

      {/* Quadrant Scatter Chart */}
      <div className="gb-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Value Creation vs. Expectations Quadrant
            </h2>
            <p className="text-xs text-[var(--text-muted)] mt-0.5">
              Top-Left: Compounders at reasonable expectations · Top-Right: Great businesses priced for perfection · Bottom-Right: Value destruction with high expectations
            </p>
          </div>
          <div className="flex items-center gap-1 bg-[var(--bg-canvas)] p-1 rounded-md border border-[var(--border-subtle)]">
            <button
              type="button"
              onClick={() => setXAxisMode("pvgo")}
              className={`px-2.5 py-1 rounded text-[11px] font-medium cursor-pointer ${
                xAxisMode === "pvgo"
                  ? "bg-[var(--accent-blue)] text-white"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              PVGO %
            </button>
            <button
              type="button"
              onClick={() => setXAxisMode("implied10y")}
              className={`px-2.5 py-1 rounded text-[11px] font-medium cursor-pointer ${
                xAxisMode === "implied10y"
                  ? "bg-[var(--accent-blue)] text-white"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              Implied 10Y g
            </button>
          </div>
        </div>

        {(data?.rows ?? []).some(
          (r) => r.roic_wacc_spread !== null && (xAxisMode === "pvgo" ? r.pvgo_pct : r.implied_10y_cagr) !== null
        ) ? (
          <EChartBox option={scatterOption} height={330} />
        ) : (
          <div className="h-[240px] flex items-center justify-center text-xs text-[var(--text-muted)]">
            Selected tickers are guardrail-locked or non-convergent for ROIC/DCF quadrant plotting.
          </div>
        )}
      </div>

      {/* Side-by-Side Comparison Table */}
      <div className="gb-card overflow-hidden">
        <div className="px-5 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Institutional Peer Comparison Matrix
          </h2>
          <span className="text-[11px] font-mono text-[var(--text-muted)]">
            SBC Adj: {deductSbc ? "ON (FCF ex-SBC)" : "OFF (Standard FCF)"} · Rf (DGS10):{" "}
            {data?.dgs10_pct ? `${data.dgs10_pct.toFixed(2)}%` : "—"}
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs font-mono tabular-nums">
            <thead className="bg-[var(--bg-elevated)]/60 border-b border-[var(--border-subtle)] text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
              <tr>
                <th className="py-2.5 px-4 text-left font-sans font-semibold">Ticker</th>
                <th className="py-2.5 px-3 text-right">Mkt Cap</th>
                <th className="py-2.5 px-3 text-right">ROIC</th>
                <th className="py-2.5 px-3 text-right">WACC</th>
                <th className="py-2.5 px-3 text-right">Spread</th>
                <th className="py-2.5 px-3 text-right">FCF Mgn</th>
                <th className="py-2.5 px-3 text-right">CCC</th>
                <th className="py-2.5 px-3 text-right">Beneish</th>
                <th className="py-2.5 px-3 text-right">Piotroski</th>
                <th className="py-2.5 px-3 text-right">PVGO %</th>
                <th className="py-2.5 px-3 text-right">Impl 10Y</th>
                <th className="py-2.5 px-4 text-right">Hist g</th>
              </tr>
            </thead>
            <tbody>
              {(data?.rows ?? []).map((row) => {
                const isLockedBank = row.guardrail_locked_models.includes("standard_roic_wacc");
                return (
                  <tr
                    key={row.ticker}
                    className="border-b border-[var(--border-subtle)]/60 hover:bg-[var(--bg-elevated)]/35 transition-colors"
                  >
                    <td className="py-2.5 px-4 font-sans">
                      <button
                        type="button"
                        onClick={() => onSelectTicker(row.ticker)}
                        className="text-left group cursor-pointer"
                      >
                        <div className="flex items-center gap-1.5">
                          <span className="font-mono font-semibold text-[var(--accent-blue)] group-hover:underline">
                            {row.ticker}
                          </span>
                          {(row.accounting_standard === "IFRS" || (row.country && row.country !== "US")) && (
                            <span className="px-1.5 py-px rounded text-[9px] font-mono font-semibold bg-cyan-500/12 border border-cyan-500/30 text-cyan-700 dark:text-cyan-300">
                              {row.accounting_standard}·{row.country}
                            </span>
                          )}
                          {isLockedBank && (
                            <span title="Bank/Financial guardrail active">
                              <Lock className="w-3 h-3 text-amber-500" />
                            </span>
                          )}
                        </div>
                        <div className="text-[10px] text-[var(--text-muted)] truncate max-w-[150px]">
                          {row.name ?? row.status}
                        </div>
                      </button>
                    </td>
                    <td className="py-2.5 px-3 text-right">{fmtCurrencyCompact(row.market_cap)}</td>
                    <td className="py-2.5 px-3 text-right">
                      {isLockedBank ? <span className="text-amber-500 text-[10px]">LOCKED</span> : fmtPercent(row.roic)}
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      {isLockedBank ? <span className="text-amber-500 text-[10px]">LOCKED</span> : fmtPercent(row.wacc)}
                    </td>
                    <td
                      className={`py-2.5 px-3 text-right font-semibold ${
                        row.roic_wacc_spread !== null
                          ? row.roic_wacc_spread >= 0
                            ? "text-emerald-500"
                            : "text-rose-500"
                          : ""
                      }`}
                    >
                      {isLockedBank ? "—" : fmtPercent(row.roic_wacc_spread)}
                    </td>
                    <td className="py-2.5 px-3 text-right">{fmtPercent(row.fcf_margin)}</td>
                    <td className="py-2.5 px-3 text-right">{fmtDays(row.ccc_days)}</td>
                    <td className="py-2.5 px-3 text-right">
                      {row.beneish_status === "DISABLED_BY_GUARDRAIL" ? (
                        <span className="text-amber-500 text-[10px]">LOCKED</span>
                      ) : row.beneish_m_score !== null ? (
                        fmtDecimal(row.beneish_m_score, 2)
                      ) : (
                        "N/M"
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      {row.piotroski_score !== null
                        ? `${row.piotroski_score}/${row.piotroski_max ?? 9}`
                        : "N/M"}
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      {isLockedBank ? "—" : fmtPercent(row.pvgo_pct)}
                    </td>
                    <td className="py-2.5 px-3 text-right text-[var(--accent-blue)] font-semibold">
                      {isLockedBank ? "—" : fmtPercent(row.implied_10y_cagr)}
                    </td>
                    <td className="py-2.5 px-4 text-right">
                      {isLockedBank ? "—" : fmtPercent(row.historical_5y_cagr)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
