"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ExternalLink,
  Link2,
  RefreshCw,
  Sparkles,
  TrendingUp,
  Wrench,
} from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, GscConnection, GscDashboardData } from "@/lib/api";
import { useClients } from "@/components/ClientContext";

type GscTab = "overview" | "opportunities" | "problems";

export default function GscPage() {
  const { activeClient } = useClients();
  const [connection, setConnection] = useState<GscConnection | null>(null);
  const [dashboard, setDashboard] = useState<GscDashboardData | null>(null);
  const [days, setDays] = useState(28);
  const [tab, setTab] = useState<GscTab>("overview");
  const [authCode, setAuthCode] = useState("");
  const [selectedProp, setSelectedProp] = useState("");
  const [syncing, setSyncing] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!activeClient) return;
    try {
      const [conn, dash] = await Promise.all([
        api.getGscConnection(activeClient.id),
        api.getGscDashboard(activeClient.id, days),
      ]);
      setConnection(conn);
      setSelectedProp(conn?.property_url || "");
      setDashboard(dash);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento Search Console");
    }
  }, [activeClient, days]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleOpenOAuth = async () => {
    if (!activeClient) return;
    setError(null);
    try {
      const { auth_url } = await api.getGscOAuthUrl(activeClient.id);
      window.open(auth_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossibile generare URL OAuth");
    }
  };

  const handleCompleteOAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient || !authCode.trim()) return;
    setConnecting(true);
    setError(null);
    setMessage(null);
    try {
      const conn = await api.completeGscOAuth({
        client_id: activeClient.id,
        code: authCode.trim(),
      });
      setConnection(conn);
      setSelectedProp(conn.property_url || "");
      setAuthCode("");
      setMessage("Account Google Search Console collegato con successo.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore collegamento OAuth");
    } finally {
      setConnecting(false);
    }
  };

  const handleSaveProperty = async () => {
    if (!activeClient || !selectedProp.trim()) return;
    setError(null);
    try {
      const updated = await api.selectGscProperty({
        client_id: activeClient.id,
        property_url: selectedProp.trim(),
      });
      setConnection(updated);
      setMessage("Proprietà GSC aggiornata.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore salvataggio proprietà");
    }
  };

  const handleSync = async () => {
    if (!activeClient) return;
    setSyncing(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.syncGsc({ client_id: activeClient.id, days });
      setMessage(`Sincronizzate ${res.rows_upserted} righe da ${res.property_url}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore sincronizzazione GSC");
    } finally {
      setSyncing(false);
    }
  };

  const handleAutofixGsc = async (
    sourceType: "gsc_problem" | "gsc_opportunity",
    targetUrl: string,
    summary: string
  ) => {
    if (!activeClient) return;
    setError(null);
    setMessage(null);
    try {
      await api.createAutofixJob({
        client_id: activeClient.id,
        source_type: sourceType,
        category: sourceType === "gsc_problem" ? "onpage_meta" : "content_seo",
        target_url: targetUrl,
        problem_summary: summary,
      });
      setMessage("Job AI Auto-Fix avviato su GitHub! Controlla la sezione AI Auto-Fix.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore avvio AI Auto-Fix");
    }
  };

  if (!activeClient) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
        <h1 className="text-xl font-bold text-slate-900">Google Search Console</h1>
        <p className="mt-2 text-sm text-slate-600">
          Seleziona o crea un cliente per collegare la sua Search Console.
        </p>
        <Link
          href="/clients"
          className="mt-4 inline-block rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white"
        >
          Vai a Clienti & Siti
        </Link>
      </div>
    );
  }

  const wow = dashboard?.wow;
  const mom = dashboard?.mom;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Google Search Console</h1>
          <p className="text-sm text-slate-600">
            Monitoraggio organico, opportunità e anomalie per{" "}
            <span className="font-semibold text-slate-800">{activeClient.name}</span>.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
          >
            <option value={14}>Ultimi 14 giorni</option>
            <option value={28}>Ultimi 28 giorni</option>
            <option value={90}>Ultimi 90 giorni</option>
          </select>
          {connection && (
            <button
              type="button"
              onClick={handleSync}
              disabled={syncing}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
              {syncing ? "Sincronizzazione..." : "Sincronizza Ora"}
            </button>
          )}
        </div>
      </div>

      {/* OAuth & Property Management */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Link2 className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">
              Connessione OAuth & Proprietà GSC
            </h2>
          </div>
          <button
            type="button"
            onClick={handleOpenOAuth}
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Autorizza con Google
          </button>
        </div>

        <form onSubmit={handleCompleteOAuth} className="mt-3 flex flex-wrap gap-2">
          <input
            type="text"
            value={authCode}
            onChange={(e) => setAuthCode(e.target.value)}
            placeholder="Incolla il codice OAuth restituito da Google..."
            className="min-w-[260px] flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={connecting || !authCode.trim()}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
          >
            {connecting ? "Verifica..." : "Completa Collegamento"}
          </button>
        </form>

        {connection && (
          <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-3">
            <label htmlFor="gsc-prop" className="text-xs font-medium text-slate-600">
              Proprietà attiva:
            </label>
            <input
              id="gsc-prop"
              list="gsc-props-list"
              value={selectedProp}
              onChange={(e) => setSelectedProp(e.target.value)}
              placeholder="sc-domain:esempio.it"
              className="min-w-[240px] flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            />
            <datalist id="gsc-props-list">
              {connection.available_properties.map((p) => (
                <option key={p.site_url} value={p.site_url} />
              ))}
            </datalist>
            <button
              type="button"
              onClick={handleSaveProperty}
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Salva Proprietà
            </button>
            {connection.last_synced_at && (
              <span className="text-[11px] text-slate-400">
                Ultimo sync: {new Date(connection.last_synced_at).toLocaleString("it-IT")}
              </span>
            )}
          </div>
        )}

        {message && (
          <p className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
            {message}
          </p>
        )}
        {error && (
          <p className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</p>
        )}
      </div>

      {/* KPI Cards */}
      {wow && mom && (
        <div className="grid gap-4 sm:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-[11px] font-semibold uppercase text-slate-500">Click (7gg)</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{wow.current.clicks}</p>
            <p className="mt-1 text-xs text-slate-500">
              WoW: {wow.deltas.clicks_pct ?? 0}% · MoM: {mom.deltas.clicks_pct ?? 0}%
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-[11px] font-semibold uppercase text-slate-500">Impressioni (7gg)</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{wow.current.impressions}</p>
            <p className="mt-1 text-xs text-slate-500">
              WoW: {wow.deltas.impressions_pct ?? 0}% · MoM: {mom.deltas.impressions_pct ?? 0}%
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-[11px] font-semibold uppercase text-slate-500">CTR Medio (7gg)</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {(wow.current.ctr * 100).toFixed(2)}%
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Delta WoW: {(wow.deltas.ctr_diff * 100).toFixed(2)} pt
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-[11px] font-semibold uppercase text-slate-500">Posizione Media</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {wow.current.position.toFixed(1)}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Var. WoW: {wow.deltas.position_diff >= 0 ? "+" : ""}
              {wow.deltas.position_diff.toFixed(1)}
            </p>
          </div>
        </div>
      )}

      {/* Trend Chart */}
      {dashboard && dashboard.trend.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">
              Trend Giornaliero ({dashboard.period_start} → {dashboard.period_end})
            </h2>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={dashboard.trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis yAxisId="left" tick={{ fontSize: 11 }} />
                <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="clicks"
                  name="Click"
                  stroke="#4f46e5"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="impressions"
                  name="Impressioni"
                  stroke="#0ea5e9"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Tabs */}
      {dashboard && (
        <>
          <div className="border-b border-slate-200">
            <nav className="-mb-px flex gap-6 text-sm font-medium">
              <button
                type="button"
                onClick={() => setTab("overview")}
                className={`border-b-2 pb-3 ${
                  tab === "overview"
                    ? "border-indigo-600 text-indigo-700"
                    : "border-transparent text-slate-500"
                }`}
              >
                Top Query & Pagine
              </button>
              <button
                type="button"
                onClick={() => setTab("opportunities")}
                className={`inline-flex items-center gap-1.5 border-b-2 pb-3 ${
                  tab === "opportunities"
                    ? "border-indigo-600 text-indigo-700"
                    : "border-transparent text-slate-500"
                }`}
              >
                <Sparkles className="h-3.5 w-3.5" />
                Opportunità ({dashboard.opportunities.length})
              </button>
              <button
                type="button"
                onClick={() => setTab("problems")}
                className={`inline-flex items-center gap-1.5 border-b-2 pb-3 ${
                  tab === "problems"
                    ? "border-indigo-600 text-indigo-700"
                    : "border-transparent text-slate-500"
                }`}
              >
                <AlertTriangle className="h-3.5 w-3.5" />
                Problemi ({dashboard.problems.length})
              </button>
            </nav>
          </div>

          {tab === "overview" && (
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
                <div className="border-b border-slate-100 px-4 py-3 text-xs font-semibold text-slate-700">
                  Top Query
                </div>
                <table className="min-w-full divide-y divide-slate-100 text-xs">
                  <thead className="bg-slate-50 text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2 text-left">Query</th>
                      <th className="px-3 py-2 text-right">Click</th>
                      <th className="px-3 py-2 text-right">Impr.</th>
                      <th className="px-3 py-2 text-right">Pos.</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {dashboard.top_queries.length === 0 ? (
                      <tr>
                        <td colSpan={4} className="px-4 py-6 text-center text-slate-400">
                          Nessun dato sincronizzato.
                        </td>
                      </tr>
                    ) : (
                      dashboard.top_queries.map((q) => (
                        <tr key={q.query}>
                          <td className="px-4 py-2 font-medium text-slate-800">{q.query}</td>
                          <td className="px-3 py-2 text-right">{q.clicks}</td>
                          <td className="px-3 py-2 text-right">{q.impressions}</td>
                          <td className="px-3 py-2 text-right">{q.position.toFixed(1)}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
                <div className="border-b border-slate-100 px-4 py-3 text-xs font-semibold text-slate-700">
                  Top Pagine
                </div>
                <table className="min-w-full divide-y divide-slate-100 text-xs">
                  <thead className="bg-slate-50 text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2 text-left">Pagina</th>
                      <th className="px-3 py-2 text-right">Click</th>
                      <th className="px-3 py-2 text-right">Impr.</th>
                      <th className="px-3 py-2 text-right">CTR</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {dashboard.top_pages.length === 0 ? (
                      <tr>
                        <td colSpan={4} className="px-4 py-6 text-center text-slate-400">
                          Nessun dato sincronizzato.
                        </td>
                      </tr>
                    ) : (
                      dashboard.top_pages.map((p) => (
                        <tr key={p.page}>
                          <td className="max-w-[220px] truncate px-4 py-2 font-medium text-slate-800">
                            {p.page}
                          </td>
                          <td className="px-3 py-2 text-right">{p.clicks}</td>
                          <td className="px-3 py-2 text-right">{p.impressions}</td>
                          <td className="px-3 py-2 text-right">{(p.ctr * 100).toFixed(1)}%</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === "opportunities" && (
            <div className="space-y-3">
              {dashboard.opportunities.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
                  Nessuna opportunità rilevata nel periodo.
                </div>
              ) : (
                dashboard.opportunities.map((opp, idx) => (
                  <div
                    key={`${opp.query}-${idx}`}
                    className="rounded-xl border border-slate-200 bg-white p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                          {opp.opportunity_type === "striking_distance"
                            ? "Striking Distance"
                            : "CTR Anomalo"}
                        </span>
                        <span className="text-sm font-semibold text-slate-900">{opp.query}</span>
                      </div>
                      <span className="text-xs font-medium text-indigo-700">
                        +{opp.potential_clicks} click potenziali · Pos {opp.position.toFixed(1)} ·{" "}
                        {opp.impressions} impr.
                      </span>
                    </div>
                    <p className="mt-1 truncate text-xs text-slate-500">{opp.page}</p>
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs text-slate-700">{opp.recommendation}</p>
                      <button
                        type="button"
                        onClick={() =>
                          handleAutofixGsc(
                            "gsc_opportunity",
                            opp.page,
                            `Opportunità GSC per query '${opp.query}' su ${opp.page} (pos ${opp.position.toFixed(1)}, CTR ${(opp.ctr * 100).toFixed(1)}%): ${opp.recommendation}`
                          )
                        }
                        className="inline-flex items-center gap-1 rounded border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100"
                      >
                        <Wrench className="h-3 w-3" />
                        Fix con AI
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {tab === "problems" && (
            <div className="space-y-3">
              {dashboard.problems.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
                  Nessun calo o criticità rilevata rispetto alla settimana precedente.
                </div>
              ) : (
                dashboard.problems.map((prob, idx) => (
                  <div
                    key={`${prob.entity}-${idx}`}
                    className="rounded-xl border border-slate-200 bg-white p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                            prob.severity === "critical"
                              ? "bg-rose-50 text-rose-700"
                              : "bg-amber-50 text-amber-700"
                          }`}
                        >
                          {prob.severity === "critical" ? "Critico" : "Avviso"}
                        </span>
                        <span className="truncate text-sm font-semibold text-slate-900">
                          {prob.entity}
                        </span>
                      </div>
                      <span className="text-xs text-slate-500">
                        Click: {prob.prev_clicks} → {prob.cur_clicks} ({prob.delta_clicks_pct}%)
                      </span>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs text-slate-700">{prob.message}</p>
                      <button
                        type="button"
                        onClick={() =>
                          handleAutofixGsc(
                            "gsc_problem",
                            prob.entity_type === "page" ? prob.entity : "",
                            `Problema GSC [${prob.severity.toUpperCase()}] su ${prob.entity}: ${prob.message}`
                          )
                        }
                        className="inline-flex items-center gap-1 rounded border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100"
                      >
                        <Wrench className="h-3 w-3" />
                        Fix con AI
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
