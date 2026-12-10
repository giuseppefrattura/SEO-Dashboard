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
  render_js?: boolean;
  js_wait_ms?: number;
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
  rendered_with_js?: boolean;
  crawled_at: string;
}

export interface CrawlDiffResponse {
  crawl_id: string;
  baseline_crawl_id: string | null;
  has_baseline: boolean;
  summary: {
    new_urls: number;
    removed_urls: number;
    new_4xx_5xx: number;
    fixed_4xx_5xx: number;
    changed_titles: number;
    changed_canonicals: number;
    newly_noindexed: number;
  };
  new_urls: string[];
  removed_urls: string[];
  new_4xx_5xx: { url: string; previous_status: number | null; current_status: number }[];
  fixed_4xx_5xx: { url: string; previous_status: number; current_status: number }[];
  changed_titles: { url: string; previous: string | null; current: string | null }[];
  changed_canonicals: { url: string; previous: string | null; current: string | null }[];
  newly_noindexed: string[];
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

export interface GscConnection {
  id: string;
  client_id: string;
  property_url: string | null;
  available_properties: { site_url: string; permission_level: string }[];
  sync_enabled: boolean;
  last_synced_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface GscKpiSummary {
  clicks: number;
  impressions: number;
  ctr: number;
  position: number;
}

export interface GscKpiBlock {
  current: GscKpiSummary;
  previous: GscKpiSummary;
  deltas: {
    clicks_pct: number | null;
    impressions_pct: number | null;
    ctr_diff: number;
    position_diff: number;
  };
}

export interface GscOpportunity {
  opportunity_type: string;
  query: string;
  page: string;
  clicks: number;
  impressions: number;
  ctr: number;
  position: number;
  expected_ctr: number;
  potential_clicks: number;
  recommendation: string;
}

export interface GscProblem {
  problem_type: string;
  severity: "critical" | "warning";
  entity: string;
  entity_type: string;
  prev_clicks: number;
  cur_clicks: number;
  prev_impressions: number;
  cur_impressions: number;
  delta_clicks_pct: number;
  message: string;
}

export interface GscDashboardData {
  period_start: string;
  period_end: string;
  wow: GscKpiBlock;
  mom: GscKpiBlock;
  trend: ({ date: string } & GscKpiSummary)[];
  top_queries: ({ query: string } & GscKpiSummary)[];
  top_pages: ({ page: string } & GscKpiSummary)[];
  opportunities: GscOpportunity[];
  problems: GscProblem[];
}

export interface WeeklyReport {
  id: string;
  client_id: string;
  period_start: string;
  period_end: string;
  previous_start: string;
  previous_end: string;
  summary_data: { wow: GscKpiBlock; yoy?: GscKpiBlock | null };
  opportunities: GscOpportunity[];
  problems: GscProblem[];
  ai_executive_summary: string;
  action_items: string[];
  markdown_body: string;
  sent_channels: string[];
  share_token?: string | null;
  share_enabled?: boolean;
  created_at: string;
}

export interface PublicSharedReport {
  id: string;
  client_name: string;
  period_start: string;
  period_end: string;
  summary_data: {
    wow?: GscKpiBlock;
    yoy?: GscKpiBlock | null;
    cwv?: {
      performance_score: number;
      seo_score: number;
      lcp_ms: number;
      inp_ms: number;
      cls: number;
    } | null;
  };
  opportunities: GscOpportunity[];
  problems: GscProblem[];
  ai_executive_summary: string;
  action_items: string[];
  branding: {
    brand_name: string;
    brand_logo_url: string;
    brand_primary_color: string;
  };
  created_at: string;
}

export interface DiscoverySource {
  id: string;
  client_id: string;
  name: string;
  source_type: "rss" | "sitemap" | "web_search" | "spider_gap" | "gsc_opportunities";
  url_or_query: string;
  config: Record<string, unknown>;
  is_active: boolean;
  auto_publish: boolean;
  schedule_cron: string | null;
  last_checked_at: string | null;
  created_at: string;
}

export interface CardTemplate {
  id: string;
  client_id: string | null;
  name: string;
  description: string;
  schema_type: string;
  fields_schema: { name: string; type: string }[];
  prompt_instructions: string;
  output_format: "markdown" | "html";
  created_at: string;
}

export interface AgentRun {
  id: string;
  client_id: string;
  source_id: string | null;
  template_id: string | null;
  status: "pending" | "running" | "completed" | "failed";
  current_step: string;
  items_discovered: number;
  cards_created: number;
  tokens_used: number;
  estimated_cost_usd: number;
  logs: { ts: string; step: string; message: string }[];
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface ContentCard {
  id: string;
  client_id: string;
  run_id: string | null;
  source_id: string | null;
  template_id: string | null;
  status: "draft" | "in_review" | "approved" | "published";
  source_fingerprint: string;
  relevance_score: number;
  title: string;
  slug: string;
  meta_title: string;
  meta_description: string;
  structured_fields: Record<string, unknown>;
  markdown_body: string;
  html_body: string;
  json_ld: Record<string, unknown>;
  tags: string[];
  categories: string[];
  citations: { title: string; url: string }[];
  internal_links: { url: string; title: string; anchor: string }[];
  published_url: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PublishConnector {
  id: string;
  client_id: string;
  name: string;
  connector_type: "wordpress" | "webhook" | "markdown_git";
  endpoint_url: string;
  config: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
}

export interface McpStatus {
  enabled: boolean;
  env_default: boolean;
  has_api_key: boolean;
  endpoint_path: string;
  protocol_version: string;
  tools: { name: string; description: string }[];
}

export interface ClientAccessEntry {
  id?: string;
  client_id: string;
  role: "editor" | "viewer";
}

export interface AppUser {
  id: string;
  username: string;
  email: string | null;
  role: "admin" | "editor" | "viewer";
  is_active: boolean;
  created_at: string;
  client_access: ClientAccessEntry[];
}

export interface PageSpeedSnapshot {
  id: string;
  client_id: string;
  url: string;
  strategy: "mobile" | "desktop";
  performance_score: number;
  seo_score: number;
  accessibility_score: number;
  lcp_ms: number;
  inp_ms: number;
  cls: number;
  fcp_ms: number;
  ttfb_ms: number;
  checked_at: string;
}

export interface AiVisibilityAudit {
  id: string;
  client_id: string;
  domain: string;
  robots_found: boolean;
  ai_bot_rules: Record<string, string>;
  llms_txt_found: boolean;
  llms_txt_valid: boolean;
  llms_txt_excerpt: string;
  citation_checks: { query: string; cited: boolean; mentioned_brands: string[]; skipped?: boolean }[];
  geo_score: number;
  recommendations: string[];
  checked_at: string;
}

export interface WatchdogSnapshot {
  id: string;
  client_id: string;
  domain: string;
  robots_hash: string;
  robots_status: number;
  sitemap_status: number;
  sitemap_url_count: number;
  home_status: number;
  home_title: string;
  home_noindex: boolean;
  checked_at: string;
}

export interface WatchdogAlert {
  id: string;
  client_id: string;
  domain: string;
  alert_type: string;
  severity: string;
  message: string;
  details: Record<string, unknown>;
  acknowledged: boolean;
  created_at: string;
}

export interface AnalyticsConnection {
  id: string;
  client_id: string;
  provider: "ga4" | "plausible" | "umami";
  site_identifier: string;
  base_url: string;
  is_active: boolean;
  last_synced_at: string | null;
  created_at: string;
}

export interface BlendedAnalyticsResponse {
  days: number;
  summary: {
    total_clicks: number;
    total_impressions: number;
    total_sessions: number;
    total_pageviews: number;
    total_conversions: number;
  };
  pages: {
    page: string;
    clicks: number;
    impressions: number;
    avg_position: number;
    sessions: number;
    pageviews: number;
    conversions: number;
    bounce_rate: number;
  }[];
}

export interface TrackedKeywordSummary {
  keyword_id: string;
  keyword: string;
  target_domain: string;
  device: string;
  location: string;
  is_active: boolean;
  latest_position: number | null;
  previous_position: number | null;
  delta: number | null;
  matched_url: string | null;
  serp_features: string[];
  checked_at: string | null;
}

export interface SerpRankSnapshot {
  id: string;
  keyword_id: string;
  client_id: string;
  position: number | null;
  matched_url: string | null;
  serp_features: string[];
  top_results: { position: number; title: string; url: string }[];
  checked_at: string;
}

export interface GitHubRepoConnection {
  id: string;
  client_id: string;
  site_id: string | null;
  repo_full_name: string;
  default_branch: string;
  framework_hint: "auto" | "html" | "hugo" | "astro" | "jekyll" | "eleventy";
  content_root: string;
  public_root: string;
  auto_merge_low_risk: boolean;
  require_ci_pass: boolean;
  merge_method: "squash" | "merge" | "rebase";
  is_active: boolean;
  has_token: boolean;
  created_at: string;
  updated_at: string;
}

export interface UmamiWebsite {
  id: string;
  name: string;
  domain: string;
  share_id: string | null;
}

export interface UmamiDashboardData {
  connection_id: string;
  website_id: string;
  days: number;
  active_visitors: number;
  stats: {
    pageviews: number;
    pageviews_prev: number;
    visitors: number;
    visitors_prev: number;
    visits: number;
    visits_prev: number;
    bounces: number;
    bounce_rate_pct: number;
    avg_visit_seconds: number;
  };
  timeseries: { date: string; pageviews: number; sessions: number }[];
  top_pages: { name: string; value: number }[];
  top_referrers: { name: string; value: number }[];
  top_countries: { name: string; value: number }[];
  top_devices: { name: string; value: number }[];
  top_browsers: { name: string; value: number }[];
}

export interface AutoFixJob {
  id: string;
  client_id: string;
  repo_connection_id: string;
  source_type: string;
  source_ref_id: string;
  category: string;
  risk_level: "low" | "medium" | "high";
  target_url: string;
  problem_summary: string;
  target_files: string[];
  status: "pending" | "analyzing" | "pr_open" | "merged" | "closed" | "reverted" | "failed";
  branch_name: string;
  pr_number: number | null;
  pr_url: string;
  commit_sha: string;
  revert_commit_sha: string;
  ci_status: string;
  unified_diff: string;
  ai_explanation: string;
  error_message: string | null;
  created_at: string;
  updated_at: string;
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
  getMe: () => request<{ username: string; role: string }>("/api/v1/auth/me"),

  // --- Users & RBAC ---
  listUsers: () => request<AppUser[]>("/api/v1/users"),
  createUser: (payload: {
    username: string;
    email?: string;
    password: string;
    role: "admin" | "editor" | "viewer";
  }) =>
    request<AppUser>("/api/v1/users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateUser: (
    userId: string,
    payload: { email?: string; password?: string; role?: "admin" | "editor" | "viewer"; is_active?: boolean }
  ) =>
    request<AppUser>(`/api/v1/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  setUserClients: (userId: string, assignments: { client_id: string; role: "editor" | "viewer" }[]) =>
    request<AppUser>(`/api/v1/users/${userId}/clients`, {
      method: "PUT",
      body: JSON.stringify(assignments),
    }),
  deleteUser: (userId: string) =>
    request<void>(`/api/v1/users/${userId}`, { method: "DELETE" }),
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
  getCrawlDiff: (crawlId: string, baselineCrawlId?: string) => {
    const qs = baselineCrawlId ? `?baseline_crawl_id=${encodeURIComponent(baselineCrawlId)}` : "";
    return request<CrawlDiffResponse>(`/api/v1/spider/crawls/${crawlId}/diff${qs}`);
  },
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

  // --- GSC & Weekly Reports ---
  getGscOAuthUrl: (clientId: string, redirectUri?: string) => {
    const qs = new URLSearchParams({ client_id: clientId });
    if (redirectUri) qs.set("redirect_uri", redirectUri);
    return request<{ auth_url: string }>(`/api/v1/gsc/oauth/url?${qs.toString()}`);
  },
  completeGscOAuth: (payload: { client_id: string; code: string; redirect_uri?: string }) =>
    request<GscConnection>("/api/v1/gsc/oauth/callback", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getGscConnection: (clientId: string) =>
    request<GscConnection | null>(
      `/api/v1/gsc/connection?client_id=${encodeURIComponent(clientId)}`
    ),
  selectGscProperty: (payload: {
    client_id: string;
    property_url: string;
    sync_enabled?: boolean;
  }) =>
    request<GscConnection>("/api/v1/gsc/property", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  syncGsc: (payload: { client_id: string; days?: number }) =>
    request<{ client_id: string; property_url: string; rows_upserted: number; synced_at: string }>(
      "/api/v1/gsc/sync",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
  getGscDashboard: (clientId: string, days = 28) =>
    request<GscDashboardData>(
      `/api/v1/gsc/dashboard?client_id=${encodeURIComponent(clientId)}&days=${days}`
    ),
  generateWeeklyReport: (payload: { client_id: string; use_ai?: boolean }) =>
    request<WeeklyReport>("/api/v1/gsc/reports/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listWeeklyReports: (clientId: string) =>
    request<WeeklyReport[]>(`/api/v1/gsc/reports?client_id=${encodeURIComponent(clientId)}`),
  deleteWeeklyReport: (reportId: string) =>
    request<void>(`/api/v1/gsc/reports/${reportId}`, { method: "DELETE" }),
  notifyWeeklyReport: (
    reportId: string,
    payload: { channels: string[]; email_to?: string }
  ) =>
    request<Record<string, string>>(`/api/v1/gsc/reports/${reportId}/notify`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  toggleReportShare: (reportId: string, enabled: boolean) =>
    request<{ report_id: string; share_enabled: boolean; share_token: string | null }>(
      `/api/v1/gsc/reports/${reportId}/share`,
      {
        method: "POST",
        body: JSON.stringify({ enabled }),
      }
    ),
  getPublicReport: async (shareToken: string): Promise<PublicSharedReport> => {
    const res = await fetch(`${API_BASE}/api/v1/public/reports/${encodeURIComponent(shareToken)}`, {
      cache: "no-store",
    });
    if (!res.ok) {
      throw new Error("Report pubblico non trovato o condivisione disattivata");
    }
    return (await res.json()) as PublicSharedReport;
  },
  getPublicReportPdfUrl: (shareToken: string) =>
    `${API_BASE}/api/v1/public/reports/${encodeURIComponent(shareToken)}/pdf`,
  downloadReportExport: async (reportId: string, format: "md" | "pdf") => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/api/v1/gsc/reports/${reportId}/export?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new Error(`Export report fallito (HTTP ${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `seo-report-${reportId}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  // --- Autonomous Content Agent ---
  listSources: (clientId: string) =>
    request<DiscoverySource[]>(`/api/v1/agent/sources?client_id=${encodeURIComponent(clientId)}`),
  createSource: (payload: {
    client_id: string;
    name: string;
    source_type: string;
    url_or_query: string;
    auto_publish?: boolean;
  }) =>
    request<DiscoverySource>("/api/v1/agent/sources", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateSource: (
    sourceId: string,
    payload: { is_active?: boolean; auto_publish?: boolean; name?: string }
  ) =>
    request<DiscoverySource>(`/api/v1/agent/sources/${sourceId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteSource: (sourceId: string) =>
    request<void>(`/api/v1/agent/sources/${sourceId}`, { method: "DELETE" }),

  listTemplates: (clientId: string) =>
    request<CardTemplate[]>(`/api/v1/agent/templates?client_id=${encodeURIComponent(clientId)}`),
  createTemplate: (payload: {
    client_id?: string | null;
    name: string;
    description?: string;
    schema_type?: string;
    fields_schema?: { name: string; type: string }[];
    prompt_instructions?: string;
  }) =>
    request<CardTemplate>("/api/v1/agent/templates", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteTemplate: (templateId: string) =>
    request<void>(`/api/v1/agent/templates/${templateId}`, { method: "DELETE" }),

  startAgentRun: (payload: {
    client_id: string;
    source_id?: string | null;
    template_id?: string | null;
    max_cards?: number;
  }) =>
    request<AgentRun>("/api/v1/agent/runs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listAgentRuns: (clientId: string) =>
    request<AgentRun[]>(`/api/v1/agent/runs?client_id=${encodeURIComponent(clientId)}`),
  getAgentRunStreamUrl: (runId: string) => {
    const token = getStoredToken() || "";
    return `${API_BASE}/api/v1/agent/runs/${runId}/stream?token=${encodeURIComponent(token)}`;
  },

  listCards: (clientId: string, status?: string) => {
    const qs = new URLSearchParams({ client_id: clientId });
    if (status) qs.set("status", status);
    return request<ContentCard[]>(`/api/v1/agent/cards?${qs.toString()}`);
  },
  updateCard: (
    cardId: string,
    payload: {
      status?: ContentCard["status"];
      title?: string;
      slug?: string;
      meta_title?: string;
      meta_description?: string;
      markdown_body?: string;
      tags?: string[];
    }
  ) =>
    request<ContentCard>(`/api/v1/agent/cards/${cardId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteCard: (cardId: string) =>
    request<void>(`/api/v1/agent/cards/${cardId}`, { method: "DELETE" }),
  publishCard: (cardId: string, connectorId: string) =>
    request<{ status: string; published_url: string }>(`/api/v1/agent/cards/${cardId}/publish`, {
      method: "POST",
      body: JSON.stringify({ connector_id: connectorId }),
    }),
  downloadCardMarkdown: async (cardId: string, slug: string) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/api/v1/agent/cards/${cardId}/export-markdown`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Export Markdown fallito (HTTP ${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${slug}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  listConnectors: (clientId: string) =>
    request<PublishConnector[]>(
      `/api/v1/agent/connectors?client_id=${encodeURIComponent(clientId)}`
    ),
  createConnector: (payload: {
    client_id: string;
    name: string;
    connector_type: "wordpress" | "webhook" | "markdown_git";
    endpoint_url?: string;
    config?: Record<string, unknown>;
    credentials?: Record<string, unknown>;
  }) =>
    request<PublishConnector>("/api/v1/agent/connectors", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteConnector: (connectorId: string) =>
    request<void>(`/api/v1/agent/connectors/${connectorId}`, { method: "DELETE" }),

  // --- MCP Server ---
  getMcpStatus: () => request<McpStatus>("/api/v1/mcp/status"),
  toggleMcp: (enabled: boolean) =>
    request<McpStatus>("/api/v1/mcp/toggle", {
      method: "PUT",
      body: JSON.stringify({ enabled }),
    }),
  rotateMcpApiKey: () =>
    request<{ api_key: string; has_api_key: boolean }>("/api/v1/mcp/api-key/rotate", {
      method: "POST",
    }),

  // --- Monitoring: CWV / PageSpeed, AI Visibility, Watchdog ---
  runPageSpeedCheck: (payload: {
    client_id: string;
    url?: string;
    strategy?: "mobile" | "desktop";
  }) =>
    request<PageSpeedSnapshot>("/api/v1/monitoring/pagespeed/check", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listPageSpeedHistory: (clientId: string) =>
    request<PageSpeedSnapshot[]>(
      `/api/v1/monitoring/pagespeed/history?client_id=${encodeURIComponent(clientId)}`
    ),
  runAiVisibilityAudit: (payload: {
    client_id: string;
    domain?: string;
    brand_name?: string;
    queries?: string[];
  }) =>
    request<AiVisibilityAudit>("/api/v1/monitoring/ai-visibility/audit", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listAiVisibilityAudits: (clientId: string) =>
    request<AiVisibilityAudit[]>(
      `/api/v1/monitoring/ai-visibility/audits?client_id=${encodeURIComponent(clientId)}`
    ),
  runWatchdogCheck: (payload: { client_id: string; domain?: string; notify?: boolean }) =>
    request<{ snapshot: WatchdogSnapshot; alerts: WatchdogAlert[] }>(
      "/api/v1/monitoring/watchdog/check",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
  listWatchdogSnapshots: (clientId: string) =>
    request<WatchdogSnapshot[]>(
      `/api/v1/monitoring/watchdog/snapshots?client_id=${encodeURIComponent(clientId)}`
    ),
  listWatchdogAlerts: (clientId: string) =>
    request<WatchdogAlert[]>(
      `/api/v1/monitoring/watchdog/alerts?client_id=${encodeURIComponent(clientId)}`
    ),
  ackWatchdogAlert: (alertId: string) =>
    request<WatchdogAlert>(`/api/v1/monitoring/watchdog/alerts/${alertId}/ack`, {
      method: "POST",
    }),

  // --- External Analytics ---
  listAnalyticsConnections: (clientId: string) =>
    request<AnalyticsConnection[]>(
      `/api/v1/analytics/connections?client_id=${encodeURIComponent(clientId)}`
    ),
  createAnalyticsConnection: (payload: {
    client_id: string;
    provider: "ga4" | "plausible" | "umami";
    site_identifier: string;
    base_url?: string;
    credentials: Record<string, string>;
  }) =>
    request<AnalyticsConnection>("/api/v1/analytics/connections", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteAnalyticsConnection: (connectionId: string) =>
    request<void>(`/api/v1/analytics/connections/${connectionId}`, { method: "DELETE" }),
  syncAnalyticsConnection: (connectionId: string, days = 28) =>
    request<{ connection_id: string; rows_synced: number }>("/api/v1/analytics/sync", {
      method: "POST",
      body: JSON.stringify({ connection_id: connectionId, days }),
    }),
  getBlendedAnalytics: (clientId: string, days = 28) =>
    request<BlendedAnalyticsResponse>(
      `/api/v1/analytics/blended?client_id=${encodeURIComponent(clientId)}&days=${days}`
    ),

  // --- SERP Rank Tracker ---
  getRankTrackerSummary: (clientId: string) =>
    request<TrackedKeywordSummary[]>(
      `/api/v1/rank-tracker/summary?client_id=${encodeURIComponent(clientId)}`
    ),
  createTrackedKeyword: (payload: {
    client_id: string;
    keyword: string;
    target_domain?: string;
    device?: "desktop" | "mobile";
    location?: string;
  }) =>
    request<{ id: string }>("/api/v1/rank-tracker/keywords", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteTrackedKeyword: (keywordId: string) =>
    request<void>(`/api/v1/rank-tracker/keywords/${keywordId}`, { method: "DELETE" }),
  checkTrackedKeyword: (keywordId: string) =>
    request<SerpRankSnapshot>(`/api/v1/rank-tracker/keywords/${keywordId}/check`, {
      method: "POST",
    }),
  getKeywordRankHistory: (keywordId: string) =>
    request<{
      latest_position: number | null;
      previous_position: number | null;
      delta: number | null;
      snapshots: SerpRankSnapshot[];
    }>(`/api/v1/rank-tracker/keywords/${keywordId}/history`),

  // --- AI Auto-Fix GitHub ---
  listAutofixRepos: (clientId: string) =>
    request<GitHubRepoConnection[]>(
      `/api/v1/autofix/repos?client_id=${encodeURIComponent(clientId)}`
    ),
  createAutofixRepo: (payload: {
    client_id: string;
    site_id?: string | null;
    repo_full_name: string;
    default_branch?: string;
    token: string;
    framework_hint?: "auto" | "html" | "hugo" | "astro" | "jekyll" | "eleventy";
    content_root?: string;
    public_root?: string;
    auto_merge_low_risk?: boolean;
    require_ci_pass?: boolean;
    merge_method?: "squash" | "merge" | "rebase";
  }) =>
    request<GitHubRepoConnection>("/api/v1/autofix/repos", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteAutofixRepo: (repoId: string) =>
    request<void>(`/api/v1/autofix/repos/${repoId}`, { method: "DELETE" }),
  testAutofixRepo: (repoId: string) =>
    request<{ ok: boolean; full_name: string; default_branch: string; head_sha: string }>(
      `/api/v1/autofix/repos/${repoId}/test`,
      { method: "POST" }
    ),
  listAutofixJobs: (clientId: string) =>
    request<AutoFixJob[]>(`/api/v1/autofix/jobs?client_id=${encodeURIComponent(clientId)}`),
  getAutofixJob: (jobId: string) => request<AutoFixJob>(`/api/v1/autofix/jobs/${jobId}`),
  createAutofixJob: (payload: {
    client_id: string;
    repo_connection_id?: string | null;
    source_type:
      | "crawl_issue"
      | "watchdog_alert"
      | "gsc_problem"
      | "gsc_opportunity"
      | "ai_visibility"
      | "keyword_gap"
      | "manual";
    source_ref_id?: string;
    category?: "onpage_meta" | "root_files" | "technical_code" | "content_seo" | "";
    target_url?: string;
    problem_summary?: string;
  }) =>
    request<AutoFixJob>("/api/v1/autofix/jobs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  syncAutofixJobCi: (jobId: string) =>
    request<AutoFixJob>(`/api/v1/autofix/jobs/${jobId}/sync-ci`, { method: "POST" }),
  mergeAutofixJob: (jobId: string, force = false) =>
    request<AutoFixJob>(`/api/v1/autofix/jobs/${jobId}/merge`, {
      method: "POST",
      body: JSON.stringify({ force }),
    }),
  closeAutofixJob: (jobId: string) =>
    request<AutoFixJob>(`/api/v1/autofix/jobs/${jobId}/close`, { method: "POST" }),
  revertAutofixJob: (jobId: string) =>
    request<AutoFixJob>(`/api/v1/autofix/jobs/${jobId}/revert`, { method: "POST" }),

  // --- Umami Dedicated ---
  discoverUmamiWebsites: (payload: {
    client_id: string;
    base_url: string;
    auth_mode: "self_hosted" | "cloud";
    username?: string;
    password?: string;
    api_key?: string;
  }) =>
    request<{ websites: UmamiWebsite[] }>("/api/v1/analytics/umami/discover", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getUmamiDashboard: (connectionId: string, days = 28) =>
    request<UmamiDashboardData>(
      `/api/v1/analytics/umami/dashboard?connection_id=${encodeURIComponent(connectionId)}&days=${days}`
    ),
};
