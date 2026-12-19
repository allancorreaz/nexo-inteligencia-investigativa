export const API_BASE =
  (import.meta.env.VITE_NEXO_API_BASE as string | undefined) ??
  "http://127.0.0.1:8010/api";

const TOKEN_KEY = "nexo_token";
export const getToken = () => sessionStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null) =>
  t ? sessionStorage.setItem(TOKEN_KEY, t) : sessionStorage.removeItem(TOKEN_KEY);

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...(token ? { Authorization: `Token ${token}` } : {}),
      ...(init.headers ?? {}),
    },
  });
  const text = await res.text();
  let data: unknown = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!res.ok) {
    const detail =
      (data as { detail?: string } | null)?.detail ??
      `Erro ${res.status} ao chamar ${path}`;
    throw new ApiError(res.status, detail);
  }
  return data as T;
}

export interface DashboardCounts {
  sources: number; active_sources: number; evidence: number; entities: number;
  relationships: number; public_roles: number; alerts: number;
  alerts_pending_review: number; cases: number; open_cases: number;
  ingestion_runs: number; failed_ingestion_runs: number;
}
export interface AlertItem {
  id: string; title: string; summary: string; severity: string;
  status: string; created_at: string; score?: number | null;
}
export type Series = { label: string; value: number }[];
export interface StatsOverview {
  alerts_by_severity?: Series;
  alerts_by_source?: Series;
  alerts_by_city?: Series;
  alerts_by_party?: Series;
  cases_by_city?: Series;
  cases_by_party?: Series;
  election_spending_by_party_year?: { label: string; value: number; change_pct?: number | null }[];
  public_spending_by_party_year?: { label: string; value: number; change_pct?: number | null }[];
  camara_propositions?: {
    title: string; type?: string; status?: string; author?: string;
    explanation?: string; what_changes?: string; who_is_affected?: string; next_step?: string;
  }[];
  [key: string]: unknown;
}
