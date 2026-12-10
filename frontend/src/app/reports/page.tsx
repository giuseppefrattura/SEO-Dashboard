"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Copy, Download, ExternalLink, FileText, Plus, Send, Share2, Trash2 } from "lucide-react";
import { api, WeeklyReport } from "@/lib/api";
import { useClients } from "@/components/ClientContext";

export default function ReportsPage() {
  const { activeClient } = useClients();
  const [reports, setReports] = useState<WeeklyReport[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [useAi, setUseAi] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [emailTo, setEmailTo] = useState("");
  const [sending, setSending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadReports = useCallback(async () => {
    if (!activeClient) {
      setReports([]);
      setSelectedId("");
      return;
    }
    try {
      const list = await api.listWeeklyReports(activeClient.id);
      setReports(list);
      setSelectedId((prev) =>
        prev && list.some((r) => r.id === prev) ? prev : list[0]?.id || ""
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento report");
    }
  }, [activeClient]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const selected = reports.find((r) => r.id === selectedId) ?? null;

  const handleGenerate = async () => {
    if (!activeClient) return;
    setGenerating(true);
    setError(null);
    setMessage(null);
    try {
      const created = await api.generateWeeklyReport({
        client_id: activeClient.id,
        use_ai: useAi,
      });
      await loadReports();
      setSelectedId(created.id);
      setMessage("Report settimanale generato con successo.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore generazione report");
    } finally {
      setGenerating(false);
    }
  };

  const handleDelete = async (reportId: string) => {
    try {
      await api.deleteWeeklyReport(reportId);
      await loadReports();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore eliminazione report");
    }
  };

  const handleNotify = async (channels: string[]) => {
    if (!selected) return;
    setSending(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.notifyWeeklyReport(selected.id, {
        channels,
        email_to: emailTo.trim() || undefined,
      });
      setMessage(
        "Esito invio: " +
          Object.entries(res)
            .map(([ch, status]) => `${ch}=${status}`)
            .join(", ")
      );
      await loadReports();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore invio notifiche");
    } finally {
      setSending(false);
    }
  };

  const handleToggleShare = async () => {
    if (!selected) return;
    setError(null);
    setMessage(null);
    try {
      const res = await api.toggleReportShare(selected.id, !selected.share_enabled);
      await loadReports();
      setMessage(
        res.share_enabled
          ? "Link pubblico white-label attivato."
          : "Condivisione pubblica disattivata."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore aggiornamento condivisione");
    }
  };

  const shareUrl =
    selected?.share_enabled && selected?.share_token && typeof window !== "undefined"
      ? `${window.location.origin}/share/report/${selected.share_token}`
      : null;

  if (!activeClient) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
        <h1 className="text-xl font-bold text-slate-900">Report Settimanali</h1>
        <p className="mt-2 text-sm text-slate-600">
          Seleziona o crea un cliente per generare e consultare i report settimanali.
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

  const cur = selected?.summary_data?.wow?.current;
  const deltas = selected?.summary_data?.wow?.deltas;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Report Settimanali</h1>
          <p className="text-sm text-slate-600">
            Archivio storico, sintesi AI ed export PDF/Markdown per{" "}
            <span className="font-semibold text-slate-800">{activeClient.name}</span>.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <label className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={useAi}
              onChange={(e) => setUseAi(e.target.checked)}
            />
            Sintesi esecutiva AI
          </label>
          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Plus className="h-3.5 w-3.5" />
            {generating ? "Generazione..." : "Genera Report"}
          </button>
        </div>
      </div>

      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      )}

      {reports.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          Nessun report presente per questo cliente. Clicca su &quot;Genera Report&quot; per crearne uno.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-2">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Archivio Report ({reports.length})
            </h2>
            {reports.map((rep) => (
              <div
                key={rep.id}
                className={`flex items-center justify-between rounded-xl border p-3.5 transition-colors ${
                  rep.id === selectedId
                    ? "border-indigo-400 bg-indigo-50/40"
                    : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <button
                  type="button"
                  onClick={() => setSelectedId(rep.id)}
                  className="flex flex-1 items-center gap-2.5 text-left"
                >
                  <FileText className="h-4 w-4 shrink-0 text-indigo-600" />
                  <div>
                    <p className="text-xs font-semibold text-slate-900">
                      {rep.period_start} → {rep.period_end}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      {rep.problems.length} problemi · {rep.opportunities.length} opportunità
                    </p>
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(rep.id)}
                  className="ml-2 text-slate-400 hover:text-rose-600"
                  aria-label="Elimina report"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>

          {selected && (
            <div className="space-y-5 lg:col-span-2">
              <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
                  <div>
                    <h3 className="text-lg font-bold text-slate-900">
                      Report {selected.period_start} → {selected.period_end}
                    </h3>
                    <p className="text-xs text-slate-500">
                      Confronto con {selected.previous_start} → {selected.previous_end}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={handleToggleShare}
                      className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                        selected.share_enabled
                          ? "border-indigo-300 bg-indigo-50 text-indigo-700"
                          : "border-slate-200 text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      <Share2 className="h-3.5 w-3.5" />
                      {selected.share_enabled ? "Disattiva Link" : "Condividi Link"}
                    </button>
                    <button
                      type="button"
                      onClick={() => api.downloadReportExport(selected.id, "md")}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Markdown
                    </button>
                    <button
                      type="button"
                      onClick={() => api.downloadReportExport(selected.id, "pdf")}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Download className="h-3.5 w-3.5" />
                      PDF
                    </button>
                  </div>
                </div>

                {shareUrl && (
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-indigo-200 bg-indigo-50/70 px-3 py-2 text-xs text-indigo-900">
                    <span className="truncate font-mono">{shareUrl}</span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText(shareUrl);
                          setMessage("Link pubblico copiato negli appunti.");
                        }}
                        className="inline-flex items-center gap-1 rounded bg-white px-2.5 py-1 font-semibold text-indigo-700 shadow-sm hover:bg-indigo-100"
                      >
                        <Copy className="h-3 w-3" />
                        Copia
                      </button>
                      <a
                        href={shareUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded bg-indigo-600 px-2.5 py-1 font-semibold text-white hover:bg-indigo-700"
                      >
                        <ExternalLink className="h-3 w-3" />
                        Apri
                      </a>
                    </div>
                  </div>
                )}

                {cur && deltas && (
                  <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-lg bg-slate-50 p-3">
                      <p className="text-[11px] text-slate-500">Click</p>
                      <p className="text-lg font-bold text-slate-900">{cur.clicks}</p>
                      <p className="text-[11px] text-slate-500">{deltas.clicks_pct ?? 0}% WoW</p>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-3">
                      <p className="text-[11px] text-slate-500">Impressioni</p>
                      <p className="text-lg font-bold text-slate-900">{cur.impressions}</p>
                      <p className="text-[11px] text-slate-500">
                        {deltas.impressions_pct ?? 0}% WoW
                      </p>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-3">
                      <p className="text-[11px] text-slate-500">CTR</p>
                      <p className="text-lg font-bold text-slate-900">
                        {(cur.ctr * 100).toFixed(2)}%
                      </p>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-3">
                      <p className="text-[11px] text-slate-500">Posizione</p>
                      <p className="text-lg font-bold text-slate-900">
                        {cur.position.toFixed(1)}
                      </p>
                    </div>
                  </div>
                )}

                <div className="mt-5">
                  <h4 className="text-xs font-semibold uppercase text-slate-500">
                    Sintesi Esecutiva
                  </h4>
                  <p className="mt-1.5 text-sm leading-relaxed text-slate-700">
                    {selected.ai_executive_summary}
                  </p>
                </div>

                <div className="mt-5">
                  <h4 className="text-xs font-semibold uppercase text-slate-500">
                    Azioni Prioritarie
                  </h4>
                  <ol className="mt-2 list-inside list-decimal space-y-1 text-sm text-slate-700">
                    {selected.action_items.map((act, i) => (
                      <li key={i}>{act}</li>
                    ))}
                  </ol>
                </div>

                <div className="mt-6 border-t border-slate-100 pt-4">
                  <h4 className="text-xs font-semibold uppercase text-slate-500">
                    Invia Report via Canali Configurati
                  </h4>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <input
                      type="email"
                      value={emailTo}
                      onChange={(e) => setEmailTo(e.target.value)}
                      placeholder="Email destinatario (opzionale)"
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      disabled={sending}
                      onClick={() => handleNotify(["email"])}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Send className="h-3 w-3" />
                      Email
                    </button>
                    <button
                      type="button"
                      disabled={sending}
                      onClick={() => handleNotify(["telegram"])}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Send className="h-3 w-3" />
                      Telegram
                    </button>
                    <button
                      type="button"
                      disabled={sending}
                      onClick={() => handleNotify(["webhook"])}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Send className="h-3 w-3" />
                      Webhook
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
