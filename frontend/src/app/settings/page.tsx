"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Copy, KeyRound, Power, RefreshCw, Save, Server } from "lucide-react";
import { api, McpStatus, SettingItem } from "@/lib/api";

const CATEGORY_LABELS: Record<string, string> = {
  llm: "Provider AI & LLM",
  google_oauth: "Google Search Console (OAuth 2.0)",
  notifications: "Canali di Notifica & Report",
};

export default function SettingsPage() {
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

  const loadSettings = async () => {
    setLoading(true);
    try {
      const [data, mcp] = await Promise.all([api.listSettings(), api.getMcpStatus()]);
      setItems(data.items);
      setMcpStatus(mcp);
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

  const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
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

  const categories = ["llm", "google_oauth", "notifications"];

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
        </>
      )}
    </div>
  );
}
