"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { BarChart3, Plus, RefreshCw, Search, Trash2, TrendingDown, TrendingUp } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AnalyticsConnection,
  api,
  BlendedAnalyticsResponse,
  SerpRankSnapshot,
  TrackedKeywordSummary,
} from "@/lib/api";
import { useClients } from "@/components/ClientContext";

type AnalyticsTab = "blended" | "rank_tracker";

export default function AnalyticsAndRankPage() {
  const { activeClient } = useClients();
  const [activeTab, setActiveTab] = useState<AnalyticsTab>("blended");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // External Analytics state
  const [connections, setConnections] = useState<AnalyticsConnection[]>([]);
  const [blended, setBlended] = useState<BlendedAnalyticsResponse | null>(null);
  const [provider, setProvider] = useState<"plausible" | "umami" | "ga4">("plausible");
  const [siteId, setSiteId] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiToken, setApiToken] = useState("");

  // Rank Tracker state
  const [keywords, setKeywords] = useState<TrackedKeywordSummary[]>([]);
  const [newKw, setNewKw] = useState("");
  const [newDomain, setNewDomain] = useState("");
  const [newLocation, setNewLocation] = useState("Italy");
  const [selectedKwId, setSelectedKwId] = useState<string>("");
  const [kwHistory, setKwHistory] = useState<SerpRankSnapshot[]>([]);

  useEffect(() => {
    setNewDomain(activeClient?.sites[0]?.domain || "");
  }, [activeClient]);

  const loadAll = useCallback(async () => {
    if (!activeClient) return;
    setError(null);
    try {
      const [conns, blend, kwSummary] = await Promise.all([
        api.listAnalyticsConnections(activeClient.id),
        api.getBlendedAnalytics(activeClient.id, 28),
        api.getRankTrackerSummary(activeClient.id),
      ]);
      setConnections(conns);
      setBlended(blend);
      setKeywords(kwSummary);
      setSelectedKwId((prev) =>
        prev && kwSummary.some((k) => k.keyword_id === prev)
          ? prev
          : kwSummary[0]?.keyword_id || ""
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento Analytics & SERP");
    }
  }, [activeClient]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!selectedKwId) {
      setKwHistory([]);
      return;
    }
    api
      .getKeywordRankHistory(selectedKwId)
      .then((res) => setKwHistory([...res.snapshots].reverse()))
      .catch(() => setKwHistory([]));
  }, [selectedKwId]);

  const handleAddConnection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient || !siteId.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api.createAnalyticsConnection({
        client_id: activeClient.id,
        provider,
        site_identifier: siteId.trim(),
        base_url: baseUrl.trim(),
        credentials: apiToken.trim()
          ? provider === "ga4"
            ? { access_token: apiToken.trim() }
            : { api_key: apiToken.trim() }
          : {},
      });
      setSiteId("");
      setBaseUrl("");
      setApiToken("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore salvataggio connettore Analytics");
    } finally {
      setBusy(false);
    }
  };

  const handleSyncConnection = async (connId: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.syncAnalyticsConnection(connId, 28);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore sincronizzazione Analytics");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteConnection = async (connId: string) => {
    try {
      await api.deleteAnalyticsConnection(connId);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore eliminazione connettore");
    }
  };

  const handleAddKeyword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient || !newKw.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api.createTrackedKeyword({
        client_id: activeClient.id,
        keyword: newKw.trim(),
        target_domain: newDomain.trim() || undefined,
        location: newLocation.trim() || "Italy",
      });
      setNewKw("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore creazione keyword");
    } finally {
      setBusy(false);
    }
  };

  const handleCheckKeyword = async (kwId: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.checkTrackedKeyword(kwId);
      await loadAll();
      if (kwId === selectedKwId) {
        const res = await api.getKeywordRankHistory(kwId);
        setKwHistory([...res.snapshots].reverse());
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore check SERP");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteKeyword = async (kwId: string) => {
    try {
      await api.deleteTrackedKeyword(kwId);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore eliminazione keyword");
    }
  };

  if (!activeClient) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
        <h1 className="text-xl font-bold text-slate-900">Analytics &amp; Rank Tracker</h1>
        <p className="mt-2 text-sm text-slate-600">
          Seleziona o crea un cliente prima di configurare GA4/Plausible/Umami o il Rank Tracker.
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

  const chartData = kwHistory
    .filter((s) => s.position !== null)
    .map((s) => ({
      date: s.checked_at.slice(0, 10),
      position: s.position,
    }));

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Analytics &amp; SERP Rank Tracker</h1>
          <p className="text-sm text-slate-600">
            Dati traffic blended GSC + GA4/Plausible/Umami e posizioni SERP per{" "}
            <span className="font-semibold text-slate-800">{activeClient.name}</span>.
          </p>
        </div>
        <button
          type="button"
          onClick={loadAll}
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

      <div className="border-b border-slate-200">
        <nav className="-mb-px flex gap-6 text-sm font-medium">
          <button
            type="button"
            onClick={() => setActiveTab("blended")}
            className={`inline-flex items-center gap-2 border-b-2 pb-3 ${
              activeTab === "blended"
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <BarChart3 className="h-4 w-4" />
            Analytics &amp; GSC Blended
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("rank_tracker")}
            className={`inline-flex items-center gap-2 border-b-2 pb-3 ${
              activeTab === "rank_tracker"
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Search className="h-4 w-4" />
            SERP Rank Tracker ({keywords.length})
          </button>
        </nav>
      </div>

      {activeTab === "blended" && (
        <div className="space-y-5">
          <form
            onSubmit={handleAddConnection}
            className="grid gap-3 rounded-xl border border-slate-200 bg-white p-5 sm:grid-cols-5"
          >
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value as "plausible" | "umami" | "ga4")}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
            >
              <option value="plausible">Plausible Analytics</option>
              <option value="umami">Umami Analytics</option>
              <option value="ga4">Google Analytics 4 (GA4)</option>
            </select>
            <input
              type="text"
              required
              placeholder={provider === "ga4" ? "Property ID (es. 123456)" : "Site ID / Domain"}
              value={siteId}
              onChange={(e) => setSiteId(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="text"
              placeholder="Base URL (opzionale per self-hosted)"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="password"
              placeholder={provider === "ga4" ? "OAuth Access Token" : "API Key / Token"}
              value={apiToken}
              onChange={(e) => setApiToken(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Plus className="h-3.5 w-3.5" />
              Collega
            </button>
          </form>

          {connections.length > 0 && (
            <div className="flex flex-wrap gap-3">
              {connections.map((c) => (
                <div
                  key={c.id}
                  className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs"
                >
                  <span className="rounded bg-indigo-50 px-2 py-0.5 font-semibold uppercase text-indigo-700">
                    {c.provider}
                  </span>
                  <span className="font-mono font-medium text-slate-800">{c.site_identifier}</span>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleSyncConnection(c.id)}
                    className="rounded border border-slate-200 px-2 py-1 font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Sync 28g
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteConnection(c.id)}
                    className="text-slate-400 hover:text-rose-600"
                    aria-label="Elimina connettore"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {blended && (
            <>
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
                {[
                  ["Click GSC", blended.summary.total_clicks],
                  ["Impressioni GSC", blended.summary.total_impressions],
                  ["Sessioni", blended.summary.total_sessions],
                  ["Pageviews", blended.summary.total_pageviews],
                  ["Conversioni", blended.summary.total_conversions],
                ].map(([label, val]) => (
                  <div key={String(label)} className="rounded-xl border border-slate-200 bg-white p-4">
                    <p className="text-[11px] font-semibold uppercase text-slate-500">{label}</p>
                    <p className="mt-1 text-xl font-bold text-slate-900">{val}</p>
                  </div>
                ))}
              </div>

              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Pagina</th>
                      <th className="px-4 py-3">Click GSC</th>
                      <th className="px-4 py-3">Impr GSC</th>
                      <th className="px-4 py-3">Pos. Media</th>
                      <th className="px-4 py-3">Sessioni</th>
                      <th className="px-4 py-3">Pageviews</th>
                      <th className="px-4 py-3">Conversioni</th>
                      <th className="px-4 py-3">Bounce %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {blended.pages.length === 0 ? (
                      <tr>
                        <td colSpan={8} className="px-4 py-6 text-center text-slate-400">
                          Nessun dato blended disponibile negli ultimi 28 giorni.
                        </td>
                      </tr>
                    ) : (
                      blended.pages.map((p) => (
                        <tr key={p.page}>
                          <td className="max-w-xs truncate px-4 py-3 font-mono text-slate-800">
                            {p.page}
                          </td>
                          <td className="px-4 py-3 font-semibold">{p.clicks}</td>
                          <td className="px-4 py-3">{p.impressions}</td>
                          <td className="px-4 py-3">{p.avg_position || "-"}</td>
                          <td className="px-4 py-3 font-semibold text-indigo-700">{p.sessions}</td>
                          <td className="px-4 py-3">{p.pageviews}</td>
                          <td className="px-4 py-3">{p.conversions}</td>
                          <td className="px-4 py-3">{p.bounce_rate}%</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}

      {activeTab === "rank_tracker" && (
        <div className="space-y-5">
          <form
            onSubmit={handleAddKeyword}
            className="grid gap-3 rounded-xl border border-slate-200 bg-white p-5 sm:grid-cols-4"
          >
            <input
              type="text"
              required
              placeholder="Keyword prioritaria (es. consulente seo)"
              value={newKw}
              onChange={(e) => setNewKw(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="text"
              placeholder="Dominio target"
              value={newDomain}
              onChange={(e) => setNewDomain(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="text"
              placeholder="Località (es. Italy)"
              value={newLocation}
              onChange={(e) => setNewLocation(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Plus className="h-3.5 w-3.5" />
              Aggiungi Keyword
            </button>
          </form>

          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-3">Keyword</th>
                  <th className="px-4 py-3">Posizione</th>
                  <th className="px-4 py-3">Delta</th>
                  <th className="px-4 py-3">URL Posizionato</th>
                  <th className="px-4 py-3">SERP Features</th>
                  <th className="px-4 py-3 text-right">Azioni</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {keywords.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                      Nessuna keyword tracciata.
                    </td>
                  </tr>
                ) : (
                  keywords.map((kw) => (
                    <tr
                      key={kw.keyword_id}
                      onClick={() => setSelectedKwId(kw.keyword_id)}
                      className={`cursor-pointer ${
                        kw.keyword_id === selectedKwId ? "bg-indigo-50/40" : "hover:bg-slate-50"
                      }`}
                    >
                      <td className="px-4 py-3 font-semibold text-slate-900">{kw.keyword}</td>
                      <td className="px-4 py-3 font-bold">
                        {kw.latest_position !== null ? `#${kw.latest_position}` : "Fuori Top 30"}
                      </td>
                      <td className="px-4 py-3">
                        {kw.delta === null ? (
                          <span className="text-slate-400">-</span>
                        ) : kw.delta > 0 ? (
                          <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                            <TrendingUp className="h-3.5 w-3.5" />+{kw.delta}
                          </span>
                        ) : kw.delta < 0 ? (
                          <span className="inline-flex items-center gap-1 font-semibold text-rose-700">
                            <TrendingDown className="h-3.5 w-3.5" />
                            {kw.delta}
                          </span>
                        ) : (
                          <span className="text-slate-500">0</span>
                        )}
                      </td>
                      <td className="max-w-xs truncate px-4 py-3 font-mono text-slate-600">
                        {kw.matched_url || "-"}
                      </td>
                      <td className="px-4 py-3 text-slate-500">
                        {kw.serp_features.join(", ") || "-"}
                      </td>
                      <td
                        className="px-4 py-3 text-right"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleCheckKeyword(kw.keyword_id)}
                            className="rounded border border-slate-200 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                          >
                            Controlla
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteKeyword(kw.keyword_id)}
                            className="text-slate-400 hover:text-rose-600"
                            aria-label="Elimina keyword"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {chartData.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">
                Andamento Storico Posizione SERP
              </h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis reversed domain={[1, "dataMax + 2"]} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line
                      type="monotone"
                      dataKey="position"
                      stroke="#4f46e5"
                      strokeWidth={2}
                      dot={{ r: 3 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
