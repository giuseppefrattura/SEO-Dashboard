"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Activity, Bot, CheckCircle2, Gauge, Play, RefreshCw, ShieldAlert, Wrench } from "lucide-react";
import {
  AiVisibilityAudit,
  api,
  PageSpeedSnapshot,
  WatchdogAlert,
  WatchdogSnapshot,
} from "@/lib/api";
import { useClients } from "@/components/ClientContext";

type MonitorTab = "cwv" | "ai_visibility" | "watchdog";

export default function MonitoringPage() {
  const { activeClient } = useClients();
  const [activeTab, setActiveTab] = useState<MonitorTab>("cwv");
  const [error, setError] = useState<string | null>(null);
  const [autofixNotice, setAutofixNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // CWV state
  const [psiUrl, setPsiUrl] = useState("");
  const [psiStrategy, setPsiStrategy] = useState<"mobile" | "desktop">("mobile");
  const [psiHistory, setPsiHistory] = useState<PageSpeedSnapshot[]>([]);

  // AI Visibility state
  const [aiDomain, setAiDomain] = useState("");
  const [aiBrand, setAiBrand] = useState("");
  const [aiQueriesText, setAiQueriesText] = useState("");
  const [aiAudits, setAiAudits] = useState<AiVisibilityAudit[]>([]);

  // Watchdog state
  const [wdDomain, setWdDomain] = useState("");
  const [wdSnapshots, setWdSnapshots] = useState<WatchdogSnapshot[]>([]);
  const [wdAlerts, setWdAlerts] = useState<WatchdogAlert[]>([]);

  useEffect(() => {
    const defaultDomain = activeClient?.sites[0]?.domain || "";
    setPsiUrl(defaultDomain);
    setAiDomain(defaultDomain);
    setAiBrand(activeClient?.name || "");
    setWdDomain(defaultDomain);
  }, [activeClient]);

  const loadData = useCallback(async () => {
    if (!activeClient) return;
    setError(null);
    try {
      const [psi, audits, snaps, alerts] = await Promise.all([
        api.listPageSpeedHistory(activeClient.id),
        api.listAiVisibilityAudits(activeClient.id),
        api.listWatchdogSnapshots(activeClient.id),
        api.listWatchdogAlerts(activeClient.id),
      ]);
      setPsiHistory(psi);
      setAiAudits(audits);
      setWdSnapshots(snaps);
      setWdAlerts(alerts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento dati monitoraggio");
    }
  }, [activeClient]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRunPsi = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient) return;
    setBusy(true);
    setError(null);
    try {
      await api.runPageSpeedCheck({
        client_id: activeClient.id,
        url: psiUrl.trim() || undefined,
        strategy: psiStrategy,
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore verifica PageSpeed Insights");
    } finally {
      setBusy(false);
    }
  };

  const handleRunAiAudit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient) return;
    setBusy(true);
    setError(null);
    try {
      const queries = aiQueriesText
        .split("\n")
        .map((q) => q.trim())
        .filter(Boolean);
      await api.runAiVisibilityAudit({
        client_id: activeClient.id,
        domain: aiDomain.trim() || undefined,
        brand_name: aiBrand.trim() || undefined,
        queries,
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore audit AI Visibility");
    } finally {
      setBusy(false);
    }
  };

  const handleRunWatchdog = async () => {
    if (!activeClient) return;
    setBusy(true);
    setError(null);
    try {
      await api.runWatchdogCheck({
        client_id: activeClient.id,
        domain: wdDomain.trim() || undefined,
        notify: true,
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore controllo Watchdog");
    } finally {
      setBusy(false);
    }
  };

  const handleAckAlert = async (alertId: string) => {
    setError(null);
    try {
      await api.ackWatchdogAlert(alertId);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore conferma alert");
    }
  };

  const handleAutofix = async (payload: {
    source_type: "ai_visibility" | "watchdog_alert";
    source_ref_id: string;
    category: "root_files" | "onpage_meta";
    target_url: string;
    problem_summary?: string;
  }) => {
    if (!activeClient) return;
    setError(null);
    setAutofixNotice(null);
    try {
      await api.createAutofixJob({ client_id: activeClient.id, ...payload });
      setAutofixNotice("Job AI Auto-Fix avviato su GitHub.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore avvio AI Auto-Fix");
    }
  };

  if (!activeClient) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
        <h1 className="text-xl font-bold text-slate-900">Monitoraggio Tecnico &amp; AI</h1>
        <p className="mt-2 text-sm text-slate-600">
          Seleziona o crea un cliente prima di accedere a CWV, AI Visibility e Watchdog.
        </p>
        <Link
          href="/clients"
          className="mt-4 inline-block rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white"
        >
          Vai a Clienti &amp; Siti
        </Link>
      </div>
    );
  }

  const latestPsi = psiHistory[0] ?? null;
  const latestAudit = aiAudits[0] ?? null;
  const latestSnap = wdSnapshots[0] ?? null;
  const openAlerts = wdAlerts.filter((a) => !a.acknowledged).length;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Monitoraggio Tecnico &amp; AI</h1>
          <p className="text-sm text-slate-600">
            Core Web Vitals (PageSpeed), AI Visibility / GEO e Watchdog per{" "}
            <span className="font-semibold text-slate-800">{activeClient.name}</span>.
          </p>
        </div>
        <button
          type="button"
          onClick={loadData}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Aggiorna
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      )}
      {autofixNotice && (
        <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          <span>{autofixNotice}</span>
          <Link href="/autofix" className="font-semibold underline">
            Apri AI Auto-Fix →
          </Link>
        </div>
      )}

      <div className="border-b border-slate-200">
        <nav className="-mb-px flex gap-6 text-sm font-medium">
          {(
            [
              ["cwv", "Core Web Vitals (PSI)", Gauge],
              ["ai_visibility", "AI Visibility / GEO", Bot],
              [
                "watchdog",
                openAlerts > 0 ? `Watchdog (${openAlerts} alert)` : "Watchdog",
                ShieldAlert,
              ],
            ] as const
          ).map(([key, label, Icon]) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveTab(key)}
              className={`inline-flex items-center gap-2 border-b-2 pb-3 transition-colors ${
                activeTab === key
                  ? "border-indigo-600 text-indigo-700"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </nav>
      </div>

      {activeTab === "cwv" && (
        <div className="space-y-5">
          <form
            onSubmit={handleRunPsi}
            className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-5"
          >
            <div className="min-w-[240px] flex-1">
              <label className="block text-xs font-semibold text-slate-700">
                URL da analizzare
              </label>
              <input
                type="text"
                value={psiUrl}
                onChange={(e) => setPsiUrl(e.target.value)}
                placeholder="https://esempio.it/"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Strategia</label>
              <select
                value={psiStrategy}
                onChange={(e) => setPsiStrategy(e.target.value as "mobile" | "desktop")}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="mobile">Mobile</option>
                <option value="desktop">Desktop</option>
              </select>
            </div>
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Play className="h-4 w-4" />
              Esegui PageSpeed
            </button>
          </form>

          {latestPsi && (
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-6">
              {[
                ["Performance", `${latestPsi.performance_score}/100`],
                ["SEO Score", `${latestPsi.seo_score}/100`],
                ["Accessibility", `${latestPsi.accessibility_score}/100`],
                ["LCP", `${Math.round(latestPsi.lcp_ms)} ms`],
                ["INP", `${Math.round(latestPsi.inp_ms)} ms`],
                ["CLS", String(latestPsi.cls)],
              ].map(([label, val]) => (
                <div key={label} className="rounded-xl border border-slate-200 bg-white p-4">
                  <p className="text-[11px] font-semibold uppercase text-slate-500">{label}</p>
                  <p className="mt-1 text-xl font-bold text-slate-900">{val}</p>
                </div>
              ))}
            </div>
          )}

          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-3">Data</th>
                  <th className="px-4 py-3">URL</th>
                  <th className="px-4 py-3">Strategia</th>
                  <th className="px-4 py-3">Perf</th>
                  <th className="px-4 py-3">SEO</th>
                  <th className="px-4 py-3">LCP</th>
                  <th className="px-4 py-3">INP</th>
                  <th className="px-4 py-3">CLS</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {psiHistory.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="px-4 py-6 text-center text-slate-400">
                      Nessun snapshot PageSpeed salvato.
                    </td>
                  </tr>
                ) : (
                  psiHistory.map((row) => (
                    <tr key={row.id}>
                      <td className="px-4 py-3 text-slate-500">{row.checked_at.slice(0, 16)}</td>
                      <td className="max-w-xs truncate px-4 py-3 font-mono">{row.url}</td>
                      <td className="px-4 py-3 uppercase">{row.strategy}</td>
                      <td className="px-4 py-3 font-semibold">{row.performance_score}</td>
                      <td className="px-4 py-3 font-semibold">{row.seo_score}</td>
                      <td className="px-4 py-3">{Math.round(row.lcp_ms)} ms</td>
                      <td className="px-4 py-3">{Math.round(row.inp_ms)} ms</td>
                      <td className="px-4 py-3">{row.cls}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === "ai_visibility" && (
        <div className="space-y-5">
          <form
            onSubmit={handleRunAiAudit}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5"
          >
            <div className="grid gap-3 md:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700">Dominio target</label>
                <input
                  type="text"
                  value={aiDomain}
                  onChange={(e) => setAiDomain(e.target.value)}
                  placeholder="https://esempio.it"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Nome Brand</label>
                <input
                  type="text"
                  value={aiBrand}
                  onChange={(e) => setAiBrand(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">
                Query test citazione LLM (opzionale, una per riga)
              </label>
              <textarea
                rows={2}
                value={aiQueriesText}
                onChange={(e) => setAiQueriesText(e.target.value)}
                placeholder="miglior software seo homelab&#10;agenzia seo b2b italia"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Activity className="h-4 w-4" />
              Avvia Audit GEO / AI Bot
            </button>
          </form>

          {latestAudit && (
            <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-4">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    Ultimo Audit — {latestAudit.domain}
                  </h2>
                  <p className="text-xs text-slate-500">
                    /robots.txt: {latestAudit.robots_found ? "presente" : "assente"} · /llms.txt:{" "}
                    {latestAudit.llms_txt_valid
                      ? "valido"
                      : latestAudit.llms_txt_found
                      ? "presente ma incompleto"
                      : "assente"}
                  </p>
                </div>
                <div className="rounded-xl bg-indigo-50 px-4 py-2 text-center">
                  <p className="text-[11px] font-semibold uppercase text-indigo-700">GEO Score</p>
                  <p className="text-2xl font-bold text-indigo-900">{latestAudit.geo_score}/100</p>
                </div>
              </div>

              <div>
                <p className="mb-2 text-xs font-semibold text-slate-700">
                  Accesso Crawler AI (robots.txt)
                </p>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {Object.entries(latestAudit.ai_bot_rules).map(([bot, status]) => (
                    <div
                      key={bot}
                      className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs"
                    >
                      <span className="font-mono font-medium">{bot}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          status === "allowed"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-rose-50 text-rose-700"
                        }`}
                      >
                        {status}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {latestAudit.recommendations.length > 0 && (
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <p className="text-xs font-semibold text-slate-700">Raccomandazioni GEO</p>
                    <button
                      type="button"
                      onClick={() =>
                        handleAutofix({
                          source_type: "ai_visibility",
                          source_ref_id: latestAudit.id,
                          category: "root_files",
                          target_url: latestAudit.domain,
                        })
                      }
                      className="inline-flex items-center gap-1 rounded border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100"
                    >
                      <Wrench className="h-3 w-3" />
                      Fix robots/llms.txt su GitHub
                    </button>
                  </div>
                  <ul className="list-disc space-y-1 pl-5 text-xs text-slate-700">
                    {latestAudit.recommendations.map((rec, i) => (
                      <li key={i}>{rec}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {activeTab === "watchdog" && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-5">
            <div className="min-w-[240px] flex-1">
              <label className="block text-xs font-semibold text-slate-700">
                Dominio monitorato
              </label>
              <input
                type="text"
                value={wdDomain}
                onChange={(e) => setWdDomain(e.target.value)}
                placeholder="https://esempio.it"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={handleRunWatchdog}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <ShieldAlert className="h-4 w-4" />
              Esegui Controllo Watchdog
            </button>
          </div>

          {latestSnap && (
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <p className="text-[11px] text-slate-500">HTTP Homepage</p>
                <p className="mt-1 text-xl font-bold">{latestSnap.home_status}</p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <p className="text-[11px] text-slate-500">Noindex Homepage</p>
                <p
                  className={`mt-1 text-xl font-bold ${
                    latestSnap.home_noindex ? "text-rose-700" : "text-emerald-700"
                  }`}
                >
                  {latestSnap.home_noindex ? "SI (PERICOLO)" : "NO"}
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <p className="text-[11px] text-slate-500">robots.txt</p>
                <p className="mt-1 text-xl font-bold">HTTP {latestSnap.robots_status}</p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <p className="text-[11px] text-slate-500">Sitemap URL</p>
                <p className="mt-1 text-xl font-bold">{latestSnap.sitemap_url_count}</p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <p className="text-[11px] text-slate-500">Title Homepage</p>
                <p className="mt-1 truncate text-xs font-semibold" title={latestSnap.home_title}>
                  {latestSnap.home_title || "-"}
                </p>
              </div>
            </div>
          )}

          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">
              Storico Alert ({wdAlerts.length})
            </h2>
            {wdAlerts.length === 0 ? (
              <p className="text-xs text-slate-500">Nessun alert registrato.</p>
            ) : (
              <div className="space-y-2">
                {wdAlerts.map((alert) => (
                  <div
                    key={alert.id}
                    className={`flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-xs ${
                      alert.acknowledged
                        ? "border-slate-200 bg-slate-50 text-slate-500"
                        : "border-rose-200 bg-rose-50/60 text-slate-900"
                    }`}
                  >
                    <div>
                      <span
                        className={`mr-2 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          alert.severity === "critical"
                            ? "bg-rose-600 text-white"
                            : "bg-amber-500 text-white"
                        }`}
                      >
                        {alert.severity}
                      </span>
                      <span className="font-semibold">{alert.alert_type}</span> — {alert.message}
                      <span className="ml-2 text-slate-400">{alert.created_at.slice(0, 16)}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() =>
                          handleAutofix({
                            source_type: "watchdog_alert",
                            source_ref_id: alert.id,
                            category:
                              alert.alert_type.includes("robots") ||
                              alert.alert_type.includes("sitemap")
                                ? "root_files"
                                : "onpage_meta",
                            target_url: alert.domain,
                            problem_summary: `${alert.alert_type}: ${alert.message}`,
                          })
                        }
                        className="inline-flex items-center gap-1 rounded border border-indigo-200 bg-indigo-50 px-2 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100"
                      >
                        <Wrench className="h-3 w-3" />
                        Fix AI
                      </button>
                      {!alert.acknowledged ? (
                        <button
                          type="button"
                          onClick={() => handleAckAlert(alert.id)}
                          className="inline-flex items-center gap-1 rounded bg-white px-2.5 py-1 font-semibold text-slate-800 shadow-sm hover:bg-slate-100"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          Conferma
                        </button>
                      ) : (
                        <span className="text-[11px] font-medium text-emerald-700">Confermato</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
