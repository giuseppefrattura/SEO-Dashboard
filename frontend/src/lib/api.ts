export interface Site {
  id: string;
  client_id: string;
  domain: string;
  gsc_property: string | null;
  created_at: string;
}

export interface Competitor {
  id: string;
  client_id: string;
  domain: string;
  notes: string | null;
  created_at: string;
}

export interface Client {
  id: string;
  name: string;
  slug: string;
  notes: string | null;
  created_at: string;
  updated_at: string;
  sites: Site[];
  competitors: Competitor[];
}

export interface SettingItem {
  key: string;
  category: string;
  label: string;
  description: string;
  is_secret: boolean;
  has_value: boolean;
  value: string;
  updated_at: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface CrawlConfig {
  max_urls: number;
  max_depth: number;
  rate_limit_rps: number;
  respect_robots: boolean;
  use_sitemap: boolean;
  similarity_threshold: number;
}

export interface CrawlJob {
  id: string;
  client_id: string;
  site_id: string | null;
  start_url: string;
  status: "pending" | "running" | "completed" | "failed";
  config: CrawlConfig;
  urls_discovered: number;
  urls_crawled: number;
  issues_critical: number;
  issues_warning: number;
  issues_info: number;
  duplicate_clusters_count: number;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface CrawledPage {
  id: string;
  crawl_id: string;
  url: string;
  final_url: string;
  depth: number;
  discovered_from: string;
  status_code: number;
  ttfb_ms: number;
  redirect_chain: { url: string; status_code: number; location: string }[];
  canonical_url: string | null;
  title: string | null;
  title_length: number;
  meta_description: string | null;
  meta_description_length: number;
  meta_robots: string | null;
  is_noindex: boolean;
  is_nofollow: boolean;
  headings: Record<string, string[]>;
  h1_count: number;
  word_count: number;
  internal_links_count: number;
  external_links_count: number;
  broken_links_count: number;
  inlinks_count: number;
  is_orphan: boolean;
  images_count: number;
  images_missing_alt: number;
  json_ld_types: string[];
  top_keywords: { keyword: string; score: number }[];
  crawled_at: string;
}

export interface CrawlIssue {
  id: string;
  crawl_id: string;
  page_id: string | null;
  url: string;
  code: string;
  severity: "critical" | "warning" | "info";
  message: string;
  details: Record<string, unknown>;
}

export interface DuplicateCluster {
  id: string;
  crawl_id: string;
  cluster_type: "exact" | "near";
  similarity: number;
  canonical_candidate_url: string;
  urls: string[];
  size: number;
}

export interface KeywordGapMatrixRow {
  keyword: string;
  gap_status: "missing" | "weak" | "shared" | "strong";
  target_score: number;
  target_urls: string[];
  competitors: Record<string, number>;
  competitor_max_score: number;
  search_volume: number;
  gsc_impressions: number;
  opportunity_score: number;
}

export interface CannibalizationRow {
  keyword: string;
  urls: string[];
  count: number;
}

export interface ThinContentRow {
  url: string;
  title: string | null;
  word_count: number;
  keywords: string[];
  signal_impressions: number;
}

export interface KeywordGapAnalysis {
  id: string;
  crawl_id: string;
  client_id: string;
  competitor_domains: string[];
  target_keywords: { keyword: string; score: number; page_count: number; urls: string[] }[];
  gap_matrix: KeywordGapMatrixRow[];
  cannibalization: CannibalizationRow[];
  thin_content_opportunities: ThinContentRow[];
  created_at: string;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN_KEY = "seo_dashboard_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string): void {
  if (typeof window !== "undefined") {
    localStorage.setItem(TOKEN_KEY, token);
  }
}

export function clearStoredToken(): void {
  if (typeof window !== "undefined") {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (res.status === 401) {
    clearStoredToken();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
    throw new Error("Sessione scaduta o non autorizzata");
  }

  if (!res.ok) {
    let message = `Errore HTTP ${res.status}`;
    try {
      const data = (await res.json()) as { detail?: string };
      if (data.detail) message = data.detail;
    } catch {
      // ignore non-json errors
    }
    throw new Error(message);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  login: async (username: string, password: string): Promise<TokenResponse> => {
    const data = await request<TokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    setStoredToken(data.access_token);
    return data;
  },
  getMe: () => request<{ username: string }>("/api/v1/auth/me"),
  getHealth: () =>
    request<{ status: string; database: string; redis: string }>("/api/health"),

  listClients: () => request<Client[]>("/api/v1/clients"),
  createClient: (payload: { name: string; slug?: string; notes?: string }) =>
    request<Client>("/api/v1/clients", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateClient: (clientId: string, payload: { name?: string; notes?: string }) =>
    request<Client>(`/api/v1/clients/${clientId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteClient: (clientId: string) =>
    request<void>(`/api/v1/clients/${clientId}`, { method: "DELETE" }),

  addSite: (clientId: string, payload: { domain: string; gsc_property?: string }) =>
    request<Site>(`/api/v1/clients/${clientId}/sites`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteSite: (clientId: string, siteId: string) =>
    request<void>(`/api/v1/clients/${clientId}/sites/${siteId}`, { method: "DELETE" }),

  addCompetitor: (clientId: string, payload: { domain: string; notes?: string }) =>
    request<Competitor>(`/api/v1/clients/${clientId}/competitors`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteCompetitor: (clientId: string, competitorId: string) =>
    request<void>(`/api/v1/clients/${clientId}/competitors/${competitorId}`, {
      method: "DELETE",
    }),

  listSettings: () => request<{ items: SettingItem[] }>("/api/v1/settings"),
  updateSettings: (values: Record<string, string>) =>
    request<{ items: SettingItem[] }>("/api/v1/settings", {
      method: "PUT",
      body: JSON.stringify({ values }),
    }),

  listCrawls: (clientId?: string) =>
    request<CrawlJob[]>(
      clientId
        ? `/api/v1/spider/crawls?client_id=${encodeURIComponent(clientId)}`
        : "/api/v1/spider/crawls"
    ),
  startCrawl: (payload: {
    client_id: string;
    site_id?: string | null;
    start_url: string;
    config: CrawlConfig;
  }) =>
    request<CrawlJob>("/api/v1/spider/crawls", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCrawl: (crawlId: string) => request<CrawlJob>(`/api/v1/spider/crawls/${crawlId}`),
  deleteCrawl: (crawlId: string) =>
    request<void>(`/api/v1/spider/crawls/${crawlId}`, { method: "DELETE" }),
  getCrawlPages: (
    crawlId: string,
    params: {
      search?: string;
      status_group?: string;
      only_orphan?: boolean;
      only_noindex?: boolean;
      limit?: number;
      offset?: number;
    } = {}
  ) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set("search", params.search);
    if (params.status_group) qs.set("status_group", params.status_group);
    if (params.only_orphan) qs.set("only_orphan", "true");
    if (params.only_noindex) qs.set("only_noindex", "true");
    if (params.limit) qs.set("limit", String(params.limit));
    if (params.offset) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ total: number; items: CrawledPage[] }>(
      `/api/v1/spider/crawls/${crawlId}/pages${suffix}`
    );
  },
  getCrawlIssues: (
    crawlId: string,
    params: { severity?: string; code?: string; search?: string } = {}
  ) => {
    const qs = new URLSearchParams();
    if (params.severity) qs.set("severity", params.severity);
    if (params.code) qs.set("code", params.code);
    if (params.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ total: number; counts_by_code: Record<string, number>; items: CrawlIssue[] }>(
      `/api/v1/spider/crawls/${crawlId}/issues${suffix}`
    );
  },
  getCrawlDuplicates: (crawlId: string) =>
    request<DuplicateCluster[]>(`/api/v1/spider/crawls/${crawlId}/duplicates`),
  runKeywordGap: (
    crawlId: string,
    payload: { competitor_domains: string[]; csv_text?: string }
  ) =>
    request<KeywordGapAnalysis>(`/api/v1/spider/crawls/${crawlId}/keyword-gap`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getKeywordGap: (crawlId: string) =>
    request<KeywordGapAnalysis | null>(`/api/v1/spider/crawls/${crawlId}/keyword-gap`),
  getCrawlStreamUrl: (crawlId: string) => {
    const token = getStoredToken() || "";
    return `${API_BASE}/api/v1/spider/crawls/${crawlId}/stream?token=${encodeURIComponent(token)}`;
  },
  downloadCrawlExport: async (
    crawlId: string,
    format: "csv" | "json",
    section: "pages" | "issues" | "duplicates" | "keyword_gap"
  ) => {
    const token = getStoredToken();
    const res = await fetch(
      `${API_BASE}/api/v1/spider/crawls/${crawlId}/export?format=${format}&section=${section}`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }
    );
    if (!res.ok) {
      throw new Error(`Export fallito (HTTP ${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `crawl-${crawlId}-${section}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
