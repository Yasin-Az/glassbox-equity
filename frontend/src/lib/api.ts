import type {
  CachedCompanySummary,
  CapitalAllocationResponse,
  CompanyProfile,
  FinancialsResponse,
  ForensicsResponse,
  MacroSnapshotResponse,
  MacroStressResponse,
  PeerCompareResponse,
  ReverseDCFRequest,
  ReverseDCFResponse,
  SyncResponse,
  TearSheetResponse,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // keep status text
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getCachedCompanies(): Promise<CachedCompanySummary[]> {
    return request<CachedCompanySummary[]>("/api/v1/companies/cached");
  },

  syncCompany(ticker: string): Promise<SyncResponse> {
    return request<SyncResponse>(`/api/v1/companies/${encodeURIComponent(ticker.toUpperCase())}/sync`, {
      method: "POST",
    });
  },

  getProfile(ticker: string): Promise<CompanyProfile> {
    return request<CompanyProfile>(`/api/v1/companies/${encodeURIComponent(ticker.toUpperCase())}/profile`);
  },

  getFinancials(
    ticker: string,
    period: "annual" | "quarterly" | "ttm" = "annual",
    years = 5
  ): Promise<FinancialsResponse> {
    return request<FinancialsResponse>(
      `/api/v1/companies/${encodeURIComponent(ticker.toUpperCase())}/financials?period=${period}&years=${years}`
    );
  },

  getMacroSnapshot(): Promise<MacroSnapshotResponse> {
    return request<MacroSnapshotResponse>("/api/v1/macro/snapshot");
  },

  getForensics(ticker: string, deductSbc: boolean): Promise<ForensicsResponse> {
    return request<ForensicsResponse>(
      `/api/v1/companies/${encodeURIComponent(ticker.toUpperCase())}/forensics?deduct_sbc=${deductSbc}`
    );
  },

  getCapitalAllocation(ticker: string, deductSbc: boolean): Promise<CapitalAllocationResponse> {
    return request<CapitalAllocationResponse>(
      `/api/v1/companies/${encodeURIComponent(ticker.toUpperCase())}/capital-allocation?deduct_sbc=${deductSbc}`
    );
  },

  postReverseDCF(ticker: string, payload: ReverseDCFRequest): Promise<ReverseDCFResponse> {
    return request<ReverseDCFResponse>(
      `/api/v1/companies/${encodeURIComponent(ticker.toUpperCase())}/reverse-dcf`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  getMacroStress(ticker: string): Promise<MacroStressResponse> {
    return request<MacroStressResponse>(
      `/api/v1/companies/${encodeURIComponent(ticker.toUpperCase())}/macro-stress`
    );
  },

  comparePeers(tickers: string[], deductSbc: boolean): Promise<PeerCompareResponse> {
    const param = tickers.map((t) => t.trim().toUpperCase()).filter(Boolean).join(",");
    return request<PeerCompareResponse>(
      `/api/v1/peers/compare?tickers=${encodeURIComponent(param)}&deduct_sbc=${deductSbc}`
    );
  },

  getTearSheet(ticker: string, deductSbc: boolean): Promise<TearSheetResponse> {
    return request<TearSheetResponse>(
      `/api/v1/companies/${encodeURIComponent(ticker.toUpperCase())}/tearsheet?deduct_sbc=${deductSbc}`
    );
  },
};
