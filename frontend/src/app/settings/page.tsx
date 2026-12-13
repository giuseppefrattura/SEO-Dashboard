"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Copy, KeyRound, Monitor, Moon, Plus, Power, RefreshCw, Save, Server, Sun, Trash2, Users } from "lucide-react";
import { api, AppUser, Client, McpStatus, SettingItem } from "@/lib/api";
import { ThemePreference, useTheme } from "@/components/ThemeContext";

const CATEGORY_LABELS: Record<string, string> = {
  llm: "Provider AI & LLM",
  google_oauth: "Google Search Console (OAuth 2.0)",
  notifications: "Canali di Notifica & Report",
  branding: "White-Label & Branding",
  monitoring: "PageSpeed Insights & SERP API",
};

export default function SettingsPage() {
  const { preference, systemTheme, setPreference } = useTheme();
  const [items, setItems] = useState<SettingItem[]>([]);
  const [formValues, setFormValues] = useState<Record<string, string>>({});
  const [mcpStatus, setMcpStatus] = useState<McpStatus | null>(null);
  const [newMcpKey, setNewMcpKey] = useState<string | null>(null);
  const [mcpBusy, setMcpBusy] = useState(false);
  const [copiedSnippet, setCopiedSnippet] = useState(false);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // RBAC Admin State
  const [isAdmin, setIsAdmin] = useState(false);
  const [users, setUsers] = useState<AppUser[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [newUsername, setNewUsername] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newRole, setNewRole] = useState<"admin" | "editor" | "viewer">("viewer");
  const [userBusy, setUserBusy] = useState(false);

  const loadSettings = async () => {
    setLoading(true);
    try {
      const [data, mcp, me, clientList] = await Promise.all([
        api.listSettings(),
        api.getMcpStatus(),
        api.getMe(),
        api.listClients(),
      ]);
      setItems(data.items);
      setMcpStatus(mcp);
      setClients(clientList);
      const admin = me.role === "admin";
      setIsAdmin(admin);
      if (admin) {
        const userList = await api.listUsers();
        setUsers(userList);
      }
      const initial: Record<string, string> = {};
      for (const item of data.items) {
        initial[item.key] = item.value;
      }
      setFormValues(initial);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento impostazioni");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSettings();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const payloadValues: Record<string, string> = {};
      for (const item of items) {
        if (item.category !== "mcp") {
          payloadValues[item.key] = formValues[item.key] ?? "";
        }
      }
      const data = await api.updateSettings(payloadValues);
      setItems(data.items);
      const updated: Record<string, string> = {};
      for (const item of data.items) {
        updated[item.key] = item.value;
      }
      setFormValues(updated);
      setMessage("Impostazioni salvate e credenziali cifrate su database.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore salvataggio impostazioni");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleMcp = async () => {
    if (!mcpStatus) return;
    setMcpBusy(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await api.toggleMcp(!mcpStatus.enabled);
      setMcpStatus(updated);
      setMessage(
        updated.enabled
          ? "Server MCP attivato su /api/v1/mcp."
          : "Server MCP disattivato: le richieste esterne sono ora bloccate."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore cambio stato Server MCP");
    } finally {
      setMcpBusy(false);
    }
  };

  const handleRotateMcpKey = async () => {
    setMcpBusy(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.rotateMcpApiKey();
      setNewMcpKey(res.api_key);
      const refreshed = await api.getMcpStatus();
      setMcpStatus(refreshed);
      setMessage("Nuova API key MCP generata e cifrata su database.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore generazione API key MCP");
    } finally {
      setMcpBusy(false);
    }
  };

  const apiBase =
    (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "") ||
    (typeof window !== "undefined" ? window.location.origin : "http://localhost:8000");
  const mcpSnippet = JSON.stringify(
    {
      mcpServers: {
        "seo-dashboard": {
          url: `${apiBase}${mcpStatus?.endpoint_path || "/api/v1/mcp"}`,
          headers: {
            "X-MCP-API-Key": newMcpKey || "<INSERISCI_MCP_API_KEY>",
          },
        },
      },
    },
    null,
    2
  );

  const handleCopySnippet = async () => {
    try {
      await navigator.clipboard.writeText(mcpSnippet);
      setCopiedSnippet(true);
      setTimeout(() => setCopiedSnippet(false), 2000);
    } catch {
      // clipboard fallback not needed
    }
  };

  const categories = ["llm", "google_oauth", "notifications", "branding", "monitoring"];

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newUsername.trim() || !newPassword.trim()) return;
    setUserBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.createUser({
        username: newUsername.trim(),
        email: newEmail.trim() || undefined,
        password: newPassword,
        role: newRole,
      });
      setNewUsername("");
      setNewPassword("");
      setNewEmail("");
      setUsers(await api.listUsers());
      setMessage("Utente creato con successo.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore creazione utente");
    } finally {
      setUserBusy(false);
    }
  };

  const handleToggleClientAccess = async (
    user: AppUser,
    clientId: string,
    role: "editor" | "viewer" | null
  ) => {
    setUserBusy(true);
    try {
      const remaining = user.client_access
        .filter((a) => a.client_id !== clientId)
        .map((a) => ({ client_id: a.client_id, role: a.role }));
      const next = role ? [...remaining, { client_id: clientId, role }] : remaining;
      await api.setUserClients(user.id, next);
      setUsers(await api.listUsers());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore aggiornamento permessi utente");
    } finally {
      setUserBusy(false);
    }
  };

  const handleDeleteUser = async (userId: string) => {
    setUserBusy(true);
    try {
      await api.deleteUser(userId);
      setUsers(await api.listUsers());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore eliminazione utente");
    } finally {
      setUserBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Impostazioni</h1>
        <p className="text-sm text-slate-600">
          Configura provider LLM (cloud o Ollama locale), credenziali Google OAuth, canali di
          notifica e il Server MCP integrato. I segreti vengono cifrati prima di essere salvati su
          PostgreSQL.
        </p>
      </div>

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Caricamento configurazione...
        </div>
      ) : (
        <>
          <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="border-b border-slate-100 pb-4">
              <h2 className="text-base font-semibold text-slate-900">Aspetto &amp; Tema</h2>
              <p className="text-xs text-slate-500">
                Di default la dashboard segue la preferenza del tuo sistema operativo, oppure puoi
                fissare il tema chiaro o scuro.
              </p>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              {(
                [
                  {
                    value: "system",
                    label: "Sistema",
                    sub: `Attualmente ${systemTheme === "dark" ? "scuro" : "chiaro"}`,
                    Icon: Monitor,
                  },
                  {
                    value: "light",
                    label: "Chiaro",
                    sub: "Sfondo chiaro ad alta leggibilità",
                    Icon: Sun,
                  },
                  {
                    value: "dark",
                    label: "Scuro",
                    sub: "Sfondo dark ottimizzato per homelab",
                    Icon: Moon,
                  },
                ] as {
                  value: ThemePreference;
                  label: string;
                  sub: string;
                  Icon: React.ComponentType<{ className?: string }>;
                }[]
              ).map(({ value, label, sub, Icon }) => {
                const active = preference === value;
                return (
                  <button
                    key={value}
                    type="button"
                    onClick={() => setPreference(value)}
                    className={`flex items-start gap-3 rounded-xl border p-3.5 text-left transition-colors ${
                      active
                        ? "border-indigo-400 bg-indigo-50"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <Icon
                      className={`mt-0.5 h-4 w-4 shrink-0 ${
                        active ? "text-indigo-700" : "text-slate-500"
                      }`}
                    />
                    <div>
                      <p className="text-xs font-semibold text-slate-900">{label}</p>
                      <p className="mt-0.5 text-[11px] text-slate-500">{sub}</p>
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
              <div className="flex items-center gap-2.5">
                <Server className="h-5 w-5 text-indigo-600" />
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    Server MCP Integrato
                  </h2>
                  <p className="text-xs text-slate-500">
                    Espone i dati SEO (Clienti, Spider, GSC, Report e Schede) a IDE e assistenti AI
                    tramite Model Context Protocol.
                  </p>
                </div>
              </div>

              {mcpStatus && (
                <div className="flex items-center gap-3">
                  <span
                    className={`rounded-full px-3 py-1 text-xs font-semibold ${
                      mcpStatus.enabled
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {mcpStatus.enabled ? "Attivo" : "Disattivato"}
                  </span>
                  <button
                    type="button"
                    disabled={mcpBusy}
                    onClick={handleToggleMcp}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold text-white transition-colors disabled:opacity-60 ${
                      mcpStatus.enabled
                        ? "bg-rose-600 hover:bg-rose-700"
                        : "bg-indigo-600 hover:bg-indigo-700"
                    }`}
                  >
                    <Power className="h-3.5 w-3.5" />
                    {mcpStatus.enabled ? "Disattiva MCP" : "Attiva MCP"}
                  </button>
                </div>
              )}
            </div>

            {mcpStatus && (
              <div className="mt-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 p-3.5">
                  <div className="text-xs">
                    <p className="font-semibold text-slate-800">
                      Autenticazione MCP API Key{" "}
                      {mcpStatus.has_api_key ? (
                        <span className="ml-1 text-emerald-700">(Configurata)</span>
                      ) : (
                        <span className="ml-1 text-amber-700">(Non ancora generata)</span>
                      )}
                    </p>
                    <p className="mt-0.5 text-slate-500">
                      Endpoint: <code>{mcpStatus.endpoint_path}</code> · Protocollo:{" "}
                      <code>{mcpStatus.protocol_version}</code>
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={mcpBusy}
                    onClick={handleRotateMcpKey}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100 disabled:opacity-60"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    {mcpStatus.has_api_key ? "Rigenera API Key" : "Genera API Key"}
                  </button>
                </div>

                {newMcpKey && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                    <p className="font-semibold">
                      Nuova API Key MCP (copiala ora, non verrà mostrata di nuovo in chiaro):
                    </p>
                    <code className="mt-1 block break-all rounded bg-white px-2.5 py-1.5 font-mono text-slate-900">
                      {newMcpKey}
                    </code>
                  </div>
                )}

                <div>
                  <div className="flex items-center justify-between">
                    <p className="text-xs font-semibold text-slate-700">
                      Configurazione Client MCP (JSON)
                    </p>
                    <button
                      type="button"
                      onClick={handleCopySnippet}
                      className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"
                    >
                      <Copy className="h-3.5 w-3.5" />
                      {copiedSnippet ? "Copiato!" : "Copia JSON"}
                    </button>
                  </div>
                  <pre className="mt-1.5 overflow-x-auto rounded-lg bg-slate-900 p-3 font-mono text-[11px] text-slate-100">
                    {mcpSnippet}
                  </pre>
                </div>

                <div>
                  <p className="text-xs font-semibold text-slate-700">
                    Tool MCP Esposti ({mcpStatus.tools.length})
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {mcpStatus.tools.map((t) => (
                      <span
                        key={t.name}
                        title={t.description}
                        className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] text-slate-700"
                      >
                        {t.name}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </section>

          <form onSubmit={handleSave} className="space-y-6">
            {categories.map((category) => {
              const catItems = items.filter((item) => item.category === category);
              return (
                <section
                  key={category}
                  className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
                >
                  <h2 className="border-b border-slate-100 pb-3 text-base font-semibold text-slate-900">
                    {CATEGORY_LABELS[category] || category}
                  </h2>
                  <div className="mt-4 grid gap-4 sm:grid-cols-2">
                    {catItems.map((item) => (
                      <div key={item.key} className="space-y-1">
                        <div className="flex items-center justify-between">
                          <label
                            htmlFor={item.key}
                            className="text-xs font-semibold text-slate-700"
                          >
                            {item.label}
                          </label>
                          {item.is_secret && item.has_value && (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700">
                              <KeyRound className="h-3 w-3" />
                              Configurata
                            </span>
                          )}
                        </div>
                        <input
                          id={item.key}
                          type={item.is_secret ? "password" : "text"}
                          value={formValues[item.key] ?? ""}
                          onChange={(e) =>
                            setFormValues((prev) => ({ ...prev, [item.key]: e.target.value }))
                          }
                          placeholder={
                            item.is_secret ? "Inserisci nuovo valore per aggiornare" : ""
                          }
                          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                        />
                        <p className="text-[11px] text-slate-500">{item.description}</p>
                      </div>
                    ))}
                  </div>
                </section>
              );
            })}

            {message && (
              <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
                <CheckCircle2 className="h-4 w-4" />
                {message}
              </div>
            )}

            {error && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700">
                {error}
              </div>
            )}

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Save className="h-4 w-4" />
                {saving ? "Salvataggio..." : "Salva Impostazioni"}
              </button>
            </div>
          </form>

          {isAdmin && (
            <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex items-center gap-2.5 border-b border-slate-100 pb-4">
                <Users className="h-5 w-5 text-indigo-600" />
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    Gestione Utenti &amp; Permessi (RBAC)
                  </h2>
                  <p className="text-xs text-slate-500">
                    Crea account secondari (editor / viewer) e limita l&apos;accesso per cliente.
                  </p>
                </div>
              </div>

              <form onSubmit={handleCreateUser} className="grid gap-3 sm:grid-cols-4">
                <input
                  type="text"
                  required
                  placeholder="Username"
                  value={newUsername}
                  onChange={(e) => setNewUsername(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
                <input
                  type="email"
                  placeholder="Email (opzionale)"
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
                <input
                  type="password"
                  required
                  minLength={6}
                  placeholder="Password (min 6 car.)"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
                <div className="flex gap-2">
                  <select
                    value={newRole}
                    onChange={(e) =>
                      setNewRole(e.target.value as "admin" | "editor" | "viewer")
                    }
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
                  >
                    <option value="viewer">Viewer</option>
                    <option value="editor">Editor</option>
                    <option value="admin">Admin</option>
                  </select>
                  <button
                    type="submit"
                    disabled={userBusy}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Crea
                  </button>
                </div>
              </form>

              {users.length > 0 && (
                <div className="space-y-3 pt-2">
                  {users.map((u) => (
                    <div
                      key={u.id}
                      className="space-y-2 rounded-lg border border-slate-200 bg-slate-50/50 p-3.5"
                    >
                      <div className="flex items-center justify-between">
                        <div>
                          <span className="text-sm font-semibold text-slate-900">
                            {u.username}
                          </span>
                          <span className="ml-2 rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold uppercase text-indigo-700">
                            {u.role}
                          </span>
                          {u.email && (
                            <span className="ml-2 text-xs text-slate-500">{u.email}</span>
                          )}
                        </div>
                        <button
                          type="button"
                          disabled={userBusy}
                          onClick={() => handleDeleteUser(u.id)}
                          className="text-slate-400 hover:text-rose-600"
                          aria-label="Elimina utente"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                      {u.role !== "admin" && clients.length > 0 && (
                        <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
                          <span className="text-slate-500">Clienti assegnati:</span>
                          {clients.map((cl) => {
                            const entry = u.client_access.find((a) => a.client_id === cl.id);
                            return (
                              <div
                                key={cl.id}
                                className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1"
                              >
                                <span className="font-medium text-slate-700">{cl.name}</span>
                                <select
                                  value={entry?.role ?? ""}
                                  disabled={userBusy}
                                  onChange={(e) => {
                                    const val = e.target.value as "editor" | "viewer" | "";
                                    handleToggleClientAccess(u, cl.id, val || null);
                                  }}
                                  className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[11px]"
                                >
                                  <option value="">Nessuno</option>
                                  <option value="viewer">Viewer</option>
                                  <option value="editor">Editor</option>
                                </select>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
