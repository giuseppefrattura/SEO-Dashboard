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
};
