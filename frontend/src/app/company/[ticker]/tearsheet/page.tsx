"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { ArrowLeft, Printer, Loader2, ShieldAlert, ExternalLink } from "lucide-react";
import { api } from "@/lib/api";
import type { TearSheetResponse } from "@/lib/types";
import {
  fmtCurrencyCompact,
  fmtDateShort,
  fmtDecimal,
  fmtPercent,
  fmtPrice,
} from "@/lib/formatters";

const MODEL_DISPLAY_NAMES: Record<string, string> = {
  altman_z_score: "Altman Z-Score",
  beneish_m_score: "Beneish M-Score",
  standard_roic_wacc: "Standard ROIC/WACC",
  reverse_dcf_fcff: "Reverse DCF (FCFF)",
  cash_conversion_bridge: "Cash Conversion Bridge",
};

export default function TearSheetPage() {
  const params = useParams<{ ticker: string }>();
  const searchParams = useSearchParams();
  const ticker = String(params?.ticker ?? "AAPL").toUpperCase();
  const deductSbc = searchParams.get("deduct_sbc") !== "false";

  const [data, setData] = useState<TearSheetResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getTearSheet(ticker, deductSbc)
      .then((res) => setData(res))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load tear sheet."));
  }, [ticker, deductSbc]);

  if (error) {
    return (
      <div className="min-h-screen bg-white text-slate-900 p-10 flex flex-col items-center justify-center gap-4">
        <p className="text-sm text-rose-600 font-medium">{error}</p>
        <Link href="/" className="text-xs text-blue-600 hover:underline">
          ← Back to Terminal
        </Link>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="min-h-screen bg-white text-slate-700 flex items-center justify-center gap-2 text-sm">
        <Loader2 className="w-5 h-5 animate-spin text-blue-600" />
        Generating printable Executive Tear Sheet for {ticker}...
      </div>
    );
  }

  const f = data.forensics;
  const b = f.cash_conversion_bridge;
  const c = data.capital_allocation;
  const wb = c.wacc_buildup;
  const latestRoic = c.roic_history[c.roic_history.length - 1];
  const d5 = data.reverse_dcf_5y;
  const d10 = data.reverse_dcf_10y;
  const vd = d10.value_decomposition;
  const isBank = data.sector_category === "BANK_FINANCIAL" || data.sector_category === "INSURANCE";

  return (
    <div className="min-h-screen bg-slate-100 print:bg-white text-slate-900 py-6 px-4 print:p-0">
      {/* Print Controls (hidden in PDF) */}
      <div className="max-w-[820px] mx-auto mb-4 flex items-center justify-between print:hidden">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700 hover:text-slate-950"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to Terminal
        </Link>
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 cursor-pointer"
        >
          <Printer className="w-3.5 h-3.5" />
          Print / Save as PDF
        </button>
      </div>

      {/* Single-Page Letter/A4 Tear Sheet */}
      <article className="max-w-[820px] mx-auto bg-white border border-slate-300 print:border-0 shadow-sm print:shadow-none p-7 print:p-5 space-y-4 text-[11px] leading-snug">
        {/* Header */}
        <header className="flex items-start justify-between gap-4 border-b-2 border-slate-900 pb-3">
          <div>
            <div className="text-[9px] uppercase tracking-[0.18em] font-bold text-slate-500">
              GlassBox Equity · Executive Fundamental Tear Sheet
            </div>
            <h1 className="text-xl font-bold tracking-tight text-slate-950 mt-0.5">
              {data.name}{" "}
              <span className="font-mono text-base font-semibold text-blue-700">
                ({data.ticker})
              </span>
            </h1>
            <div className="text-[10px] font-mono text-slate-600 mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5">
              <span>
                CIK {data.cik} · SIC {data.sic ?? "—"} ({data.sic_description ?? "—"}) · Sector:{" "}
                {data.sector_category.replace(/_/g, " ")}
              </span>
              {data.accounting_standard === "IFRS" ? (
                <span className="px-1.5 py-px rounded bg-cyan-50 border border-cyan-300 text-cyan-800 text-[9px] font-semibold">
                  IFRS · 20-F · {data.country} ({data.reporting_currency}→USD)
                  {data.adr_ratio && data.adr_ratio !== 1 ? ` · 1 ADR = ${data.adr_ratio} Ord.` : ""}
                </span>
              ) : (
                <span className="px-1.5 py-px rounded bg-slate-100 border border-slate-300 text-slate-700 text-[9px] font-semibold">
                  US-GAAP · 10-K · {data.country || "US"}
                </span>
              )}
            </div>
          </div>

          <div className="grid grid-cols-4 gap-3 text-right font-mono tabular-nums shrink-0">
            <div>
              <div className="text-[9px] font-sans uppercase text-slate-500">Price</div>
              <div className="font-bold text-xs">{fmtPrice(data.price)}</div>
            </div>
            <div>
              <div className="text-[9px] font-sans uppercase text-slate-500">Mkt Cap</div>
              <div className="font-bold text-xs">{fmtCurrencyCompact(data.market_cap)}</div>
            </div>
            <div>
              <div className="text-[9px] font-sans uppercase text-slate-500">EV</div>
              <div className="font-bold text-xs">
                {fmtCurrencyCompact(vd?.enterprise_value.value ?? null)}
              </div>
            </div>
            <div>
              <div className="text-[9px] font-sans uppercase text-slate-500">DGS10</div>
              <div className="font-bold text-xs text-blue-700">
                {data.dgs10_pct !== null ? `${data.dgs10_pct.toFixed(2)}%` : "—"}
              </div>
            </div>
          </div>
        </header>

        {/* Guardrail Notice */}
        {data.sector_category !== "GENERAL_CORPORATE" && (
          <div className="border border-amber-400 bg-amber-50 text-amber-900 px-3 py-2 rounded text-[10px] flex items-start gap-2">
            <ShieldAlert className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-600" />
            <span>
              <strong>Sector Guardrail Active:</strong> Non-applicable industrial metrics (
              {Object.entries(f.guardrails)
                .filter(([, g]) => !g.enabled)
                .map(([k]) => MODEL_DISPLAY_NAMES[k] ?? k.replace(/_/g, " "))
                .join(", ")}
              ) are locked to maintain analytical integrity.
            </span>
          </div>
        )}

        {/* Row 1: Earnings Quality & Cash Conversion */}
        <section className="grid grid-cols-2 gap-4">
          <div className="border border-slate-200 rounded p-3 space-y-2">
            <h2 className="text-[10px] font-bold uppercase tracking-wider text-slate-700 border-b border-slate-200 pb-1">
              1. Earnings Quality &amp; Forensics
            </h2>
            <table className="w-full font-mono tabular-nums text-[10.5px]">
              <tbody>
                <tr className="border-b border-slate-100">
                  <td className="py-1 font-sans text-slate-600">Beneish M-Score</td>
                  <td className="py-1 text-right font-semibold">
                    {f.beneish?.status === "DISABLED_BY_GUARDRAIL"
                      ? "LOCKED"
                      : fmtDecimal(f.beneish?.m_score.value ?? null, 2)}
                  </td>
                  <td className="py-1 pl-2 text-right text-[9px] font-sans text-slate-500">
                    {f.beneish?.status ?? "—"}
                  </td>
                </tr>
                <tr className="border-b border-slate-100">
                  <td className="py-1 font-sans text-slate-600">Piotroski F-Score</td>
                  <td className="py-1 text-right font-semibold">
                    {f.piotroski.score.value !== null
                      ? `${Math.round(f.piotroski.score.value)}/${f.piotroski.max_possible_score}`
                      : "N/M"}
                  </td>
                  <td className="py-1 pl-2 text-right text-[9px] font-sans text-slate-500">
                    {f.piotroski.status}
                  </td>
                </tr>
                <tr className="border-b border-slate-100">
                  <td className="py-1 font-sans text-slate-600">
                    {f.altman_z.z_score.label.includes("Z''") ? "Altman Z''-Score" : "Altman Z-Score"}
                  </td>
                  <td className="py-1 text-right font-semibold">
                    {f.altman_z.status === "DISABLED_BY_GUARDRAIL"
                      ? "LOCKED"
                      : fmtDecimal(f.altman_z.z_score.value, 2)}
                  </td>
                  <td className="py-1 pl-2 text-right text-[9px] font-sans text-slate-500">
                    {f.altman_z.status}
                  </td>
                </tr>
                <tr>
                  <td className="py-1 font-sans text-slate-600">Sloan Accruals Ratio</td>
                  <td className="py-1 text-right font-semibold">
                    {fmtPercent(f.sloan_accruals.value)}
                  </td>
                  <td className="py-1 pl-2 text-right text-[9px] font-sans text-slate-500">
                    {f.sloan_accruals.status}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="border border-slate-200 rounded p-3 space-y-2">
            <h2 className="text-[10px] font-bold uppercase tracking-wider text-slate-700 border-b border-slate-200 pb-1">
              2. Cash Conversion &amp; SBC Impact (FY{b?.fiscal_year ?? "—"})
            </h2>
            <table className="w-full font-mono tabular-nums text-[10.5px]">
              <tbody>
                <tr className="border-b border-slate-100">
                  <td className="py-1 font-sans text-slate-600">Standard FCF (OCF − CapEx)</td>
                  <td className="py-1 text-right font-semibold">
                    {fmtCurrencyCompact(b?.standard_fcf.value)}
                  </td>
                  <td className="py-1 pl-2 text-right text-[9.5px] text-slate-500">
                    {fmtPercent(b?.fcf_margin.value)} Mgn
                  </td>
                </tr>
                <tr className="border-b border-slate-100">
                  <td className="py-1 font-sans text-slate-600">FCF ex-SBC (Economic)</td>
                  <td className="py-1 text-right font-semibold text-amber-700">
                    {fmtCurrencyCompact(b?.fcf_ex_sbc.value)}
                  </td>
                  <td className="py-1 pl-2 text-right text-[9.5px] text-slate-500">
                    {fmtPercent(b?.fcf_margin_ex_sbc.value)} Mgn
                  </td>
                </tr>
                <tr className="border-b border-slate-100">
                  <td className="py-1 font-sans text-slate-600">SBC % of OCF</td>
                  <td className="py-1 text-right font-semibold">
                    {fmtPercent(b?.sbc_pct_of_ocf.value)}
                  </td>
                  <td className="py-1 pl-2 text-right text-[9px] font-sans text-slate-500">
                    {b?.sbc_pct_of_ocf.interpretation ?? ""}
                  </td>
                </tr>
                <tr>
                  <td className="py-1 font-sans text-slate-600">FCF / NI Conversion</td>
                  <td className="py-1 text-right font-semibold">
                    {fmtPercent(b?.fcf_conversion_pct.value)}
                  </td>
                  <td className="py-1 pl-2 text-right text-[9.5px] text-amber-700">
                    {fmtPercent(b?.fcf_conversion_ex_sbc_pct?.value)} ex-SBC
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        {/* Row 2: 5Y Capital Allocation & ROIC vs WACC */}
        <section className="grid grid-cols-2 gap-4">
          <div className="border border-slate-200 rounded p-3 space-y-2">
            <h2 className="text-[10px] font-bold uppercase tracking-wider text-slate-700 border-b border-slate-200 pb-1">
              3. 5-Year Capital Allocation
            </h2>
            <table className="w-full font-mono tabular-nums text-[10.5px]">
              <tbody>
                {[
                  ["Cumulative OCF", c.scorecard.cumulative_ocf.value, null],
                  ["CapEx", c.scorecard.cumulative_capex.value, c.scorecard.pct_shares_of_pool.capex],
                  ["R&D Expense", c.scorecard.cumulative_rd.value, c.scorecard.pct_shares_of_pool.rd_expense],
                  ["Acquisitions", c.scorecard.cumulative_acquisitions.value, c.scorecard.pct_shares_of_pool.acquisitions],
                  ["Share Repurchases", c.scorecard.cumulative_buybacks.value, c.scorecard.pct_shares_of_pool.share_repurchases],
                  ["Dividends Paid", c.scorecard.cumulative_dividends.value, c.scorecard.pct_shares_of_pool.dividends_paid],
                ].map(([label, val, share]) => (
                  <tr key={String(label)} className="border-b border-slate-100 last:border-b-0">
                    <td className="py-0.5 font-sans text-slate-600">{label}</td>
                    <td className="py-0.5 text-right font-semibold">
                      {fmtCurrencyCompact(val as number | null)}
                    </td>
                    <td className="py-0.5 pl-2 text-right text-[9.5px] text-slate-500">
                      {share !== null ? fmtPercent(share as number, 0) : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="border border-slate-200 rounded p-3 space-y-2">
            <h2 className="text-[10px] font-bold uppercase tracking-wider text-slate-700 border-b border-slate-200 pb-1">
              4. ROIC vs. Damodaran WACC (Latest FY)
            </h2>
            {isBank ? (
              <p className="text-[10px] text-amber-800 py-3">
                Standard ROIC/WACC locked for financial institutions. Debt and deposits function as
                raw operating material rather than solely financing capital.
              </p>
            ) : (
              <table className="w-full font-mono tabular-nums text-[10.5px]">
                <tbody>
                  <tr className="border-b border-slate-100">
                    <td className="py-0.5 font-sans text-slate-600">ROIC (GAAP NOPAT / Avg IC)</td>
                    <td className="py-0.5 text-right font-semibold">
                      {fmtPercent(latestRoic?.roic.value)}
                    </td>
                  </tr>
                  <tr className="border-b border-slate-100">
                    <td className="py-0.5 font-sans text-slate-600">
                      WACC (Synthetic Rating: {wb?.synthetic_credit_rating ?? "—"})
                    </td>
                    <td className="py-0.5 text-right font-semibold">
                      {fmtPercent(wb?.wacc.value)}
                    </td>
                  </tr>
                  <tr className="border-b border-slate-100">
                    <td className="py-0.5 font-sans text-slate-600">ROIC − WACC Spread</td>
                    <td
                      className={`py-0.5 text-right font-bold ${
                        (latestRoic?.roic_wacc_spread.value ?? 0) >= 0
                          ? "text-emerald-700"
                          : "text-rose-700"
                      }`}
                    >
                      {fmtPercent(latestRoic?.roic_wacc_spread.value)}
                    </td>
                  </tr>
                  <tr className="border-b border-slate-100">
                    <td className="py-0.5 font-sans text-slate-600">Economic Profit (EVA)</td>
                    <td className="py-0.5 text-right font-semibold">
                      {fmtCurrencyCompact(latestRoic?.economic_profit.value)}
                    </td>
                  </tr>
                  <tr className="border-b border-slate-100">
                    <td className="py-0.5 font-sans text-slate-600">
                      Country Risk Premium ({data.country || "US"} CRP)
                    </td>
                    <td className="py-0.5 text-right">
                      {fmtPercent(wb?.country_risk_premium?.value ?? 0, 2)}
                      {wb?.country_default_spread ? ` (CDS +${(wb.country_default_spread * 100).toFixed(2)}%)` : ""}
                    </td>
                  </tr>
                  <tr className="border-b border-slate-100">
                    <td className="py-0.5 font-sans text-slate-600">Beta (5Y OLS vs ^GSPC)</td>
                    <td className="py-0.5 text-right">
                      {wb?.beta_used.value !== null ? fmtDecimal(wb?.beta_used.value, 2) : "—"}
                    </td>
                  </tr>
                  <tr>
                    <td className="py-0.5 font-sans text-slate-600">NOPAT / Invested Capital</td>
                    <td className="py-0.5 text-right">
                      {fmtCurrencyCompact(latestRoic?.nopat.value)} /{" "}
                      {fmtCurrencyCompact(latestRoic?.invested_capital.value)}
                    </td>
                  </tr>
                </tbody>
              </table>
            )}
          </div>
        </section>

        {/* Row 3: Reverse DCF Expectations */}
        <section className="border border-slate-200 rounded p-3 space-y-2">
          <h2 className="text-[10px] font-bold uppercase tracking-wider text-slate-700 border-b border-slate-200 pb-1">
            5. Reverse DCF Market Expectations ({data.deduct_sbc ? "GAAP Economic View" : "Non-GAAP SBC Addback View"})
          </h2>
          {isBank ? (
            <p className="text-[10px] text-amber-800 py-1">
              FCFF Reverse DCF locked for financial institutions; evaluate via DDM / Residual Income.
            </p>
          ) : (
            <div className="grid grid-cols-5 gap-3 font-mono tabular-nums text-center pt-1">
              <div className="bg-slate-50 border border-slate-200 rounded p-2">
                <div className="text-[9px] font-sans uppercase text-slate-500">Steady-State EV</div>
                <div className="text-sm font-bold mt-0.5">
                  {fmtCurrencyCompact(vd?.steady_state_ev.value)}
                </div>
              </div>
              <div className="bg-slate-50 border border-slate-200 rounded p-2">
                <div className="text-[9px] font-sans uppercase text-slate-500">PVGO % of EV</div>
                <div className="text-sm font-bold mt-0.5">
                  {fmtPercent(vd?.pvgo_pct_of_ev.value)}
                </div>
              </div>
              <div className="bg-blue-50 border border-blue-200 rounded p-2">
                <div className="text-[9px] font-sans uppercase text-blue-700">Implied 5Y CAGR</div>
                <div className="text-sm font-bold text-blue-800 mt-0.5">
                  {fmtPercent(d5.implied_5y_revenue_cagr.value)}
                </div>
              </div>
              <div className="bg-blue-50 border border-blue-200 rounded p-2">
                <div className="text-[9px] font-sans uppercase text-blue-700">Implied 10Y CAGR</div>
                <div className="text-sm font-bold text-blue-800 mt-0.5">
                  {fmtPercent(d10.implied_5y_revenue_cagr.value)}
                </div>
              </div>
              <div className="bg-slate-50 border border-slate-200 rounded p-2">
                <div className="text-[9px] font-sans uppercase text-slate-500">Historical CAGR</div>
                <div className="text-sm font-bold mt-0.5">
                  {fmtPercent(d10.historical_5y_revenue_cagr.value)}
                </div>
              </div>
            </div>
          )}
          {!isBank && d10.diagnostic_note && (
            <p className="text-[10px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-2 py-1">
              Note: {d10.diagnostic_note}
            </p>
          )}
        </section>

        {/* Row 4: 5Y Financial Snapshot Table */}
        <section className="border border-slate-200 rounded p-3 space-y-1.5">
          <h2 className="text-[10px] font-bold uppercase tracking-wider text-slate-700 border-b border-slate-200 pb-1">
            6. 5-Year Historical Key Drivers
          </h2>
          <table className="w-full font-mono tabular-nums text-[10px]">
            <thead>
              <tr className="text-slate-500 uppercase text-[9px] border-b border-slate-200">
                <th className="py-1 text-left font-sans">Fiscal Year</th>
                <th className="py-1 text-right">Op Margin</th>
                <th className="py-1 text-right">ROE (DuPont)</th>
                <th className="py-1 text-right">Leverage</th>
                <th className="py-1 text-right">ROIC</th>
                <th className="py-1 text-right">CCC (Days)</th>
              </tr>
            </thead>
            <tbody>
              {f.dupont_5y.map((dp) => {
                const rMatch = c.roic_history.find((r) => r.fiscal_year === dp.fiscal_year);
                const cMatch = c.ccc_history.find((x) => x.fiscal_year === dp.fiscal_year);
                return (
                  <tr key={dp.fiscal_year} className="border-b border-slate-100 last:border-b-0">
                    <td className="py-0.5 font-semibold">FY{dp.fiscal_year}</td>
                    <td className="py-0.5 text-right">{fmtPercent(dp.operating_margin.value)}</td>
                    <td className="py-0.5 text-right">
                      {dp.status === "NOT_MEANINGFUL" ? "N/M (Neg Eq)" : fmtPercent(dp.roe.value)}
                    </td>
                    <td className="py-0.5 text-right">
                      {dp.financial_leverage.value !== null
                        ? `${dp.financial_leverage.value.toFixed(1)}x`
                        : "N/M"}
                    </td>
                    <td className="py-0.5 text-right">
                      {isBank ? "LOCKED" : fmtPercent(rMatch?.roic.value)}
                    </td>
                    <td className="py-0.5 text-right">
                      {cMatch?.ccc.value !== null && cMatch?.ccc.value !== undefined
                        ? `${cMatch.ccc.value.toFixed(1)}d`
                        : "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>

        {/* Provenance & Macro Footer */}
        <footer className="border-t border-slate-300 pt-2.5 flex flex-col gap-1 text-[9.5px] text-slate-600 font-mono">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>
              <strong>Macro Anchor (FRED):</strong> DGS10={data.dgs10_pct?.toFixed(2) ?? "—"}% (
              {data.dgs10_date ?? "—"}) · FEDFUNDS={data.fedfunds_pct?.toFixed(2) ?? "—"}% · CPI YoY=
              {data.cpi_yoy_pct?.toFixed(2) ?? "—"}%
            </span>
            <span>Generated: {fmtDateShort(data.generated_at)}</span>
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            {data.filing_lineage.map((fl) => (
              <span key={fl.label} className="inline-flex items-center gap-1">
                <span>
                  {fl.label}: {fl.form_type} filed {fl.filing_date} (end {fl.period_end})
                </span>
                {fl.sec_archive_url && (
                  <a
                    href={fl.sec_archive_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-blue-700 hover:underline inline-flex items-center gap-0.5 print:hidden"
                  >
                    SEC
                    <ExternalLink className="w-2.5 h-2.5" />
                  </a>
                )}
              </span>
            ))}
          </div>
          <div className="text-[8.5px] font-sans text-slate-500 pt-0.5">
            Disclaimer: GlassBox Equity produces deterministic corporate finance analytics grounded in
            official SEC EDGAR XBRL filings and FRED data. It is not investment advice or an ML price prediction.
          </div>
        </footer>
      </article>
    </div>
  );
}
