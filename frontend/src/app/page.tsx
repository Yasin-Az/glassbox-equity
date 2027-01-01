"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  FileSpreadsheet,
  Loader2,
  SlidersHorizontal,
  AlertCircle,
  Users,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  AuditPayload,
  CachedCompanySummary,
  CapitalAllocationResponse,
  CompanyProfile,
  FinancialsResponse,
  ForensicsResponse,
  MacroSnapshotResponse,
  MacroStressResponse,
  ReverseDCFRequest,
  ReverseDCFResponse,
} from "@/lib/types";
import { CommandBar } from "@/components/layout/CommandBar";
import { CompanyHeader } from "@/components/layout/CompanyHeader";
import { AuditDrawer } from "@/components/audit/AuditDrawer";
import { ForensicsTab } from "@/components/pillars/ForensicsTab";
import { CapitalAllocationTab } from "@/components/pillars/CapitalAllocationTab";
import { ReverseDCFTab } from "@/components/pillars/ReverseDCFTab";
import { StatementsTab } from "@/components/pillars/StatementsTab";
import { PeersTab } from "@/components/pillars/PeersTab";

type WorkspaceTab = "forensics" | "capital" | "reverse_dcf" | "peers" | "statements";

const TABS: { id: WorkspaceTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "forensics", label: "Earnings Quality & Forensics", icon: Activity },
  { id: "capital", label: "Capital Allocation & ROIC", icon: BarChart3 },
  { id: "reverse_dcf", label: "Reverse DCF Lab", icon: SlidersHorizontal },
  { id: "peers", label: "Peer Benchmarking", icon: Users },
  { id: "statements", label: "Statements (XBRL)", icon: FileSpreadsheet },
];

export default function HomePage() {
  const [activeTicker, setActiveTicker] = useState<string>("AAPL");
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("forensics");
  const [deductSbc, setDeductSbc] = useState<boolean>(true);
  const [auditPayload, setAuditPayload] = useState<AuditPayload | null>(null);

  const [cachedCompanies, setCachedCompanies] = useState<CachedCompanySummary[]>([]);
  const [macro, setMacro] = useState<MacroSnapshotResponse | null>(null);
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [forensics, setForensics] = useState<ForensicsResponse | null>(null);
  const [capital, setCapital] = useState<CapitalAllocationResponse | null>(null);
  const [reverseDcf, setReverseDcf] = useState<ReverseDCFResponse | null>(null);
  const [macroStress, setMacroStress] = useState<MacroStressResponse | null>(null);
  const [annualFin, setAnnualFin] = useState<FinancialsResponse | null>(null);
  const [ttmFin, setTtmFin] = useState<FinancialsResponse | null>(null);

  const [dcfOverrides, setDcfOverrides] = useState<ReverseDCFRequest>({
    forecast_years: 5,
    deduct_sbc: true,
  });
  const [dcfLoading, setDcfLoading] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [syncingTicker, setSyncingTicker] = useState<string | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);

  const dcfDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Initial load: cached ticker list + macro snapshot
  useEffect(() => {
    Promise.all([api.getCachedCompanies(), api.getMacroSnapshot()])
      .then(([list, mac]) => {
        setCachedCompanies(list);
        setMacro(mac);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to connect to FastAPI backend.");
      });
  }, []);

  // Load company data when ticker or SBC toggle changes
  const loadCompany = useCallback(
    async (ticker: string, sbc: boolean, resetDcf: boolean) => {
      setLoading(true);
      setError(null);
      const baseDcfReq: ReverseDCFRequest = resetDcf
        ? { forecast_years: 5, deduct_sbc: sbc }
        : { ...dcfOverrides, deduct_sbc: sbc };
      if (resetDcf) {
        setDcfOverrides(baseDcfReq);
      }

      try {
        const [prof, foren, cap, dcf, stress, ann, ttm] = await Promise.all([
          api.getProfile(ticker),
          api.getForensics(ticker, sbc),
          api.getCapitalAllocation(ticker, sbc),
          api.postReverseDCF(ticker, baseDcfReq),
          api.getMacroStress(ticker),
          api.getFinancials(ticker, "annual", 5),
          api.getFinancials(ticker, "ttm", 1),
        ]);
        setProfile(prof);
        setForensics(foren);
        setCapital(cap);
        setReverseDcf(dcf);
        setMacroStress(stress);
        setAnnualFin(ann);
        setTtmFin(ttm);
      } catch (err) {
        setError(err instanceof Error ? err.message : `Failed to load ${ticker}`);
      } finally {
        setLoading(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  // Reload on ticker change (reset DCF sliders to new company defaults)
  useEffect(() => {
    loadCompany(activeTicker, deductSbc, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTicker]);

  // Reload SBC-sensitive payloads on SBC toggle and clear any stale target_margin override
  const isFirstRender = useRef(true);
  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false;
      return;
    }
    const { target_margin: _dropped, ...restOverrides } = dcfOverrides;
    void _dropped;
    const nextOverrides: ReverseDCFRequest = { ...restOverrides, deduct_sbc: deductSbc };
    setDcfOverrides(nextOverrides);
    Promise.all([
      api.getForensics(activeTicker, deductSbc),
      api.getCapitalAllocation(activeTicker, deductSbc),
      api.postReverseDCF(activeTicker, nextOverrides),
    ])
      .then(([foren, cap, dcf]) => {
        setForensics(foren);
        setCapital(cap);
        setReverseDcf(dcf);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to refresh SBC toggle.");
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deductSbc]);

  // Debounced Reverse DCF solver updates on slider/horizon changes
  const handleDcfOverridesChange = (next: ReverseDCFRequest) => {
    const merged: ReverseDCFRequest = { ...next, deduct_sbc: deductSbc };
    setDcfOverrides(merged);
    if (dcfDebounceRef.current) clearTimeout(dcfDebounceRef.current);
    setDcfLoading(true);
    dcfDebounceRef.current = setTimeout(() => {
      api
        .postReverseDCF(activeTicker, merged)
        .then((res) => setReverseDcf(res))
        .catch((err) => setError(err instanceof Error ? err.message : "Reverse DCF solver failed."))
        .finally(() => setDcfLoading(false));
    }, 180);
  };

  const handleResetDcf = () => {
    const resetReq: ReverseDCFRequest = { forecast_years: 5, deduct_sbc: deductSbc };
    handleDcfOverridesChange(resetReq);
  };

  // Search / live SEC sync for arbitrary ticker
  const handleSearchSubmit = async (ticker: string) => {
    setSyncError(null);
    const alreadyCached = cachedCompanies.some((c) => c.ticker === ticker);
    if (alreadyCached) {
      setActiveTicker(ticker);
      return;
    }
    setSyncingTicker(ticker);
    try {
      await api.syncCompany(ticker);
      const updatedList = await api.getCachedCompanies();
      setCachedCompanies(updatedList);
      setActiveTicker(ticker);
    } catch (err) {
      setSyncError(err instanceof Error ? err.message : `Failed to sync ${ticker}`);
    } finally {
      setSyncingTicker(null);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <CommandBar
        activeTicker={activeTicker}
        cachedCompanies={cachedCompanies}
        deductSbc={deductSbc}
        peersActive={activeTab === "peers"}
        syncingTicker={syncingTicker}
        syncError={syncError}
        onSelectTicker={(t) => {
          setSyncError(null);
          setActiveTicker(t);
          if (activeTab === "peers") setActiveTab("forensics");
        }}
        onSearchSubmit={handleSearchSubmit}
        onToggleSbc={() => setDeductSbc((v) => !v)}
        onOpenPeers={() => setActiveTab("peers")}
      />

      <main className="flex-1 max-w-[1480px] w-full mx-auto px-4 sm:px-6 py-5 space-y-5">
        {error && (
          <div className="rounded-lg border border-rose-500/35 bg-rose-500/10 px-4 py-3 flex items-center gap-2.5 text-xs text-rose-500">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {profile && (
          <CompanyHeader
            profile={profile}
            enterpriseValue={reverseDcf?.value_decomposition?.enterprise_value.value ?? null}
            macro={macro}
          />
        )}

        {/* Workspace Tab Bar */}
        <nav className="flex items-center gap-1 border-b border-[var(--border-subtle)] overflow-x-auto">
          {TABS.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-2 px-4 py-2.5 text-xs font-medium border-b-2 transition-colors whitespace-nowrap cursor-pointer ${
                  active
                    ? "border-[var(--accent-blue)] text-[var(--accent-blue)]"
                    : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {tab.label}
              </button>
            );
          })}
        </nav>

        {/* Tab Content */}
        {loading ? (
          <div className="gb-card h-80 flex flex-col items-center justify-center gap-3 text-xs text-[var(--text-muted)]">
            <Loader2 className="w-6 h-6 animate-spin text-[var(--accent-blue)]" />
            <span>Loading audited SEC EDGAR filings &amp; deterministic models for {activeTicker}...</span>
          </div>
        ) : (
          <>
            {activeTab === "forensics" && forensics && (
              <ForensicsTab
                data={forensics}
                deductSbc={deductSbc}
                onAudit={setAuditPayload}
              />
            )}
            {activeTab === "capital" && capital && (
              <CapitalAllocationTab
                data={capital}
                macroStress={macroStress}
                onAudit={setAuditPayload}
              />
            )}
            {activeTab === "reverse_dcf" && reverseDcf && (
              <ReverseDCFTab
                data={reverseDcf}
                overrides={dcfOverrides}
                loading={dcfLoading}
                onChangeOverrides={handleDcfOverridesChange}
                onResetOverrides={handleResetDcf}
                onAudit={setAuditPayload}
              />
            )}
            {activeTab === "peers" && (
              <PeersTab
                activeTicker={activeTicker}
                deductSbc={deductSbc}
                onSelectTicker={(t) => {
                  setActiveTicker(t);
                  setActiveTab("forensics");
                }}
              />
            )}
            {activeTab === "statements" && annualFin && (
              <StatementsTab
                annual={annualFin}
                ttm={ttmFin}
                accountingStandard={profile?.accounting_standard}
                reportingCurrency={profile?.reporting_currency}
                country={profile?.country}
                onAudit={setAuditPayload}
              />
            )}
          </>
        )}
      </main>

      <footer className="border-t border-[var(--border-subtle)] py-3 px-6 text-[11px] text-[var(--text-muted)]">
        <div className="max-w-[1480px] mx-auto flex flex-wrap items-center justify-between gap-2">
          <span>
            GlassBox Equity · Deterministic Corporate Finance · Source: SEC EDGAR XBRL &amp; FRED
          </span>
          <span className="font-mono">
            Click any underlined number to inspect its exact XBRL provenance
          </span>
        </div>
      </footer>

      <AuditDrawer payload={auditPayload} onClose={() => setAuditPayload(null)} />
    </div>
  );
}
