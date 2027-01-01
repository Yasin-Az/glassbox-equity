"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Search, Moon, Sun, Loader2, ShieldCheck, Users, FileText } from "lucide-react";
import type { CachedCompanySummary } from "@/lib/types";
import { useTheme } from "./ThemeProvider";

interface CommandBarProps {
  activeTicker: string;
  cachedCompanies: CachedCompanySummary[];
  deductSbc: boolean;
  peersActive: boolean;
  syncingTicker: string | null;
  syncError: string | null;
  onSelectTicker: (ticker: string) => void;
  onSearchSubmit: (ticker: string) => void;
  onToggleSbc: () => void;
  onOpenPeers: () => void;
}

export function CommandBar({
  activeTicker,
  cachedCompanies,
  deductSbc,
  peersActive,
  syncingTicker,
  syncError,
  onSelectTicker,
  onSearchSubmit,
  onToggleSbc,
  onOpenPeers,
}: CommandBarProps) {
  const [query, setQuery] = useState("");
  const { theme, toggleTheme } = useTheme();

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = query.trim().toUpperCase();
    if (!cleaned) return;
    onSearchSubmit(cleaned);
    setQuery("");
  };

  return (
    <header className="sticky top-0 z-30 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 backdrop-blur">
      <div className="max-w-[1480px] mx-auto px-4 sm:px-6">
        {/* Top Row */}
        <div className="flex flex-wrap items-center justify-between gap-3 py-2.5">
          {/* Brand */}
          <div className="flex items-center gap-2.5 shrink-0">
            <div className="w-7 h-7 rounded-md bg-[var(--accent-blue)]/15 border border-[var(--accent-blue)]/30 flex items-center justify-center">
              <ShieldCheck className="w-4 h-4 text-[var(--accent-blue)]" />
            </div>
            <div className="leading-tight">
              <div className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">
                GlassBox Equity
              </div>
              <div className="text-[10px] font-mono uppercase tracking-wider text-[var(--text-muted)]">
                Auditable SEC Research
              </div>
            </div>
          </div>

          {/* Search / Sync */}
          <form onSubmit={handleSubmit} className="flex items-center gap-2 flex-1 max-w-xs min-w-[180px]">
            <div className="relative flex-1">
              <Search className="w-3.5 h-3.5 text-[var(--text-muted)] absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ticker + Enter to sync SEC..."
                disabled={Boolean(syncingTicker)}
                className="w-full h-8 pl-8 pr-3 text-xs font-mono uppercase bg-[var(--bg-canvas)] border border-[var(--border-subtle)] rounded-md text-[var(--text-primary)] placeholder:normal-case placeholder:font-sans placeholder:text-[var(--text-muted)] focus:outline-none focus:border-[var(--accent-blue)]"
              />
            </div>
            {syncingTicker && (
              <span className="inline-flex items-center gap-1.5 text-[11px] font-mono text-[var(--accent-blue)] shrink-0">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                {syncingTicker}
              </span>
            )}
          </form>

          {/* Global Controls */}
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onToggleSbc}
              title="Toggle Stock-Based Compensation adjustment across Cash Flow Bridge and Reverse DCF (zero double-counting on GAAP EBIT/NOPAT)"
              className={`h-8 px-3 rounded-md text-xs font-medium border inline-flex items-center gap-2 transition-colors cursor-pointer ${
                deductSbc
                  ? "bg-amber-500/15 border-amber-500/40 text-amber-600 dark:text-amber-300"
                  : "bg-[var(--bg-canvas)] border-[var(--border-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  deductSbc ? "bg-amber-500" : "bg-[var(--border-strong)]"
                }`}
              />
              <span>Deduct SBC</span>
              <span className="font-mono text-[10px] opacity-80">
                {deductSbc ? "ON" : "OFF"}
              </span>
            </button>

            <button
              type="button"
              onClick={onOpenPeers}
              className={`h-8 px-2.5 rounded-md border text-xs font-medium inline-flex items-center gap-1.5 transition-colors cursor-pointer ${
                peersActive
                  ? "bg-[var(--accent-blue)]/15 border-[var(--accent-blue)]/50 text-[var(--accent-blue)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Users className="w-3.5 h-3.5" />
              Peers
            </button>
            <Link
              href={`/company/${encodeURIComponent(activeTicker)}/tearsheet?deduct_sbc=${deductSbc}`}
              className="h-8 px-2.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] inline-flex items-center gap-1.5 transition-colors"
            >
              <FileText className="w-3.5 h-3.5" />
              Tear Sheet
            </Link>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle Light/Dark theme"
              className="h-8 w-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] flex items-center justify-center transition-colors cursor-pointer"
            >
              {theme === "dark" ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>

        {/* Cached Ticker Switcher Pills */}
        <div className="flex items-center gap-1.5 pb-2 overflow-x-auto no-scrollbar">
          <span className="text-[10px] uppercase tracking-wider text-[var(--text-muted)] mr-1 shrink-0">
            Cached:
          </span>
          {cachedCompanies.map((co) => {
            const active = co.ticker === activeTicker;
            return (
              <button
                key={co.ticker}
                type="button"
                onClick={() => onSelectTicker(co.ticker)}
                className={`px-2.5 py-0.5 rounded text-[11px] font-mono font-medium border transition-colors shrink-0 cursor-pointer ${
                  active
                    ? "bg-[var(--accent-blue)]/15 border-[var(--accent-blue)]/50 text-[var(--accent-blue)]"
                    : "bg-transparent border-[var(--border-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[var(--border-strong)]"
                }`}
              >
                {co.ticker}
                {co.country && co.country !== "US" && (
                  <span className="ml-1 text-[9px] text-cyan-600 dark:text-cyan-400 opacity-90">
                    {co.country}
                  </span>
                )}
                {co.sector_category !== "GENERAL_CORPORATE" && (
                  <span className="ml-1 text-[9px] opacity-70">
                    {co.sector_category === "BANK_FINANCIAL" ? "BK" : co.sector_category.slice(0, 3)}
                  </span>
                )}
              </button>
            );
          })}
          {syncError && (
            <span className="ml-3 text-[11px] text-rose-500 font-medium truncate">
              Sync failed: {syncError}
            </span>
          )}
        </div>
      </div>
    </header>
  );
}
