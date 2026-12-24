import type {
  Category, Connector, HistoryPoint, Job, Network, Offer, OfferList, Opportunity, Summary, Filters,
} from "./types";

import { getToken } from "./auth";

const BASE = "/api/v1";
const auth = (): Record<string, string> => { const t = getToken(); return t ? { "X-Member-Token": t } : {}; };

async function get<T>(path: string): Promise<T> {
  const res = await fetch(BASE + path, path.startsWith("/crawl") || path.startsWith("/ops") ? { headers: auth() } : undefined);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return (await res.json()) as T;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...auth() },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? "잠시 뒤 다시 시도해 주세요.");
  return (await res.json()) as T;
}

function qs(f: Partial<Filters>): string {
  const p = new URLSearchParams();
  Object.entries(f).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  });
  return p.toString();
}

export interface OpsOrder { id: number; tenant_id: number; email: string | null; member: string; plan_code: string; plan_name: string; amount_usd: number; status: string; created_at: string; paid_at: string | null }
export interface OpsSummary {
  members: { total: number; paid: number }; pending_orders: number;
  products: { code: string; name: string; is_example: boolean; active: number; duplicate: number; expired: number; stale: number; last_seen_at: string | null }[];
  clicks: { total: number; direct: number; consigned: number; none: number };
  runs: { id: number; status: string; started_at: string; finished_at: string | null; steps: { name: string; ok: boolean; sec: number; result?: Record<string, unknown>; error?: string }[] }[];
  signals: { id: number; kind: string; severity: string; score: number; detected_at: string; partner: string }[];
}

export const api = {
  offers: (f: Filters) => get<OfferList>(`/offers?${qs(f)}`),
  rankings: (category?: string, limit = 50) =>
    get<Offer[]>(`/rankings?${qs({ category, limit } as never)}`),
  offerHistory: (id: number) => get<HistoryPoint[]>(`/offers/${id}/history?limit=60`),
  productOffers: (productId: number) => get<Offer[]>(`/products/${productId}/offers`),
  compare: (productId: number) => get<Offer[]>(`/compare?product_id=${productId}`),
  summary: () => get<Summary>(`/analytics/summary`),
  opportunities: (limit = 50) => get<Opportunity[]>(`/analytics/opportunities?limit=${limit}`),
  networks: () => get<Network[]>(`/meta/networks`),
  categories: () => get<Category[]>(`/meta/categories`),
  connectors: () => get<Connector[]>(`/crawl/connectors`),
  ops: () => get<OpsSummary>(`/ops/summary`),
  opsOrders: () => get<OpsOrder[]>(`/ops/orders`),
  opsConfirm: (id: number, reference: string) => post<{ already: boolean }>(`/ops/orders/${id}/confirm`, { reference }),
  opsCancel: (id: number) => post<unknown>(`/ops/orders/${id}/cancel`, {}),
  opsResolve: (id: number) => post<unknown>(`/ops/signals/${id}/resolve`, {}),
  jobs: (limit = 30) => get<Job[]>(`/crawl/jobs?limit=${limit}`),
  triggerIngest: (network: string, keyword: string, limit: number) =>
    post<Job>(`/crawl/ingest`, { network, keyword: keyword || null, limit }),
};
