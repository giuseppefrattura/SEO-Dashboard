"use client";

import React, { useState } from "react";
import { AlertTriangle, Sparkles } from "lucide-react";
import { Competitor, KeywordGapAnalysis } from "@/lib/api";

interface SpiderKeywordGapTabProps {
  competitors: Competitor[];
  analysis: KeywordGapAnalysis | null;
  running: boolean;
  onRunAnalysis: (competitorDomains: string[], csvText?: string) => Promise<void>;
}

const GAP_BADGE: Record<string, string> = {
  missing: "bg-rose-50 text-rose-700",
  weak: "bg-amber-50 text-amber-700",
  shared: "bg-emerald-50 text-emerald-700",
  strong: "bg-indigo-50 text-indigo-700",
};

const GAP_LABEL: Record<string, string> = {
  missing: "Mancante",
  weak: "Debole",
  shared: "Condivisa",
  strong: "Forte",
};

export function SpiderKeywordGapTab({
  competitors,
  analysis,
  running,
  onRunAnalysis,
}: SpiderKeywordGapTabProps) {
  const [selectedDomains, setSelectedDomains] = useState<string[]>(() =>
    competitors.slice(0, 3).map((c) => c.domain)
  );
  const [customCompetitor, setCustomCompetitor] = useState("");
  const [csvText, setCsvText] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("");

  const toggleDomain = (domain: string) => {
    setSelectedDomains((prev) => {
      if (prev.includes(domain)) return prev.filter((d) => d !== domain);
      if (prev.length >= 3) return prev;
      return [...prev, domain];
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const list = [...selectedDomains];
    if (customCompetitor.trim() && list.length < 3) {
      list.push(customCompetitor.trim());
    }
    await onRunAnalysis(list.slice(0, 3), csvText.trim() || undefined);
  };

  const filteredMatrix = (analysis?.gap_matrix || []).filter((row) =>
    statusFilter ? row.gap_status === statusFilter : true
  );

  return (
    <div className="space-y-6">
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Analisi Keyword Gap & Cannibalizzazione
            </h3>
            <p className="text-xs text-slate-500">
              Confronta le keyword TF-IDF del sito con fino a 3 competitor e/o un elenco CSV.
            </p>
          </div>
          <button
            type="submit"
            disabled={running}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {running ? "Analisi in corso..." : "Analizza Keyword Gap"}
          </button>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-2">
            <p className="text-xs font-medium text-slate-700">
              Competitor del cliente (max 3)
            </p>
            {competitors.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {competitors.map((comp) => {
                  const checked = selectedDomains.includes(comp.domain);
                  return (
                    <button
                      key={comp.id}
                      type="button"
                      onClick={() => toggleDomain(comp.domain)}
                      className={`rounded-lg border px-2.5 py-1 text-xs font-medium ${
                        checked
                          ? "border-indigo-500 bg-indigo-50 text-indigo-700"
                          : "border-slate-200 bg-slate-50 text-slate-600"
                      }`}
                    >
                      {comp.domain}
                    </button>
                  );
                })}
              </div>
            ) : (
              <p className="text-xs text-slate-400">
                Nessun competitor salvato nel cliente. Inseriscine uno sotto o usa il CSV.
              </p>
            )}
            <input
              type="text"
              value={customCompetitor}
              onChange={(e) => setCustomCompetitor(e.target.value)}
              placeholder="Competitor extra (es. https://competitor.it)"
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="space-y-1">
            <label htmlFor="kw-csv" className="block text-xs font-medium text-slate-700">
              Import CSV Keyword (colonne: keyword,competitor,volume)
            </label>
            <textarea
              id="kw-csv"
              rows={3}
              value={csvText}
              onChange={(e) => setCsvText(e.target.value)}
              placeholder={"keyword,competitor,volume\naudit seo tecnico,rival.it,1200"}
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 font-mono text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>
      </form>

      {analysis && (
        <>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h4 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                Cannibalizzazione Interna ({analysis.cannibalization.length})
              </h4>
              {analysis.cannibalization.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">Nessuna cannibalizzazione rilevata.</p>
              ) : (
                <ul className="mt-3 space-y-2 text-xs">
                  {analysis.cannibalization.slice(0, 10).map((item) => (
                    <li key={item.keyword} className="rounded-lg bg-slate-50 p-2.5">
                      <p className="font-semibold text-slate-800">
                        {item.keyword} ({item.count} URL)
                      </p>
                      <p className="mt-1 truncate text-[11px] text-slate-500">
                        {item.urls.join(" · ")}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h4 className="text-sm font-semibold text-slate-900">
                Pagine Thin-Content su Keyword Rilevanti (
                {analysis.thin_content_opportunities.length})
              </h4>
              {analysis.thin_content_opportunities.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">
                  Nessuna pagina thin-content rilevata.
                </p>
              ) : (
                <ul className="mt-3 space-y-2 text-xs">
                  {analysis.thin_content_opportunities.slice(0, 10).map((item) => (
                    <li key={item.url} className="rounded-lg bg-slate-50 p-2.5">
                      <p className="truncate font-semibold text-slate-800">{item.url}</p>
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        {item.word_count} parole · Keyword: {item.keywords.join(", ")}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-sm font-semibold text-slate-900">
                Matrice Keyword Gap ({filteredMatrix.length})
              </h4>
              <div className="flex gap-1.5">
                {["", "missing", "weak", "shared", "strong"].map((st) => (
                  <button
                    key={st || "all"}
                    type="button"
                    onClick={() => setStatusFilter(st)}
                    className={`rounded-full px-3 py-1 text-xs font-medium ${
                      statusFilter === st
                        ? "bg-indigo-600 text-white"
                        : "border border-slate-200 bg-white text-slate-600"
                    }`}
                  >
                    {st ? GAP_LABEL[st] : "Tutte"}
                  </button>
                ))}
              </div>
            </div>

            <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Keyword</th>
                    <th className="px-3 py-3">Stato</th>
                    <th className="px-3 py-3">Score Target</th>
                    <th className="px-3 py-3">Max Competitor</th>
                    <th className="px-3 py-3">Volume</th>
                    <th className="px-3 py-3">Opportunità</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredMatrix.slice(0, 100).map((row) => (
                    <tr key={row.keyword} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-medium text-slate-800">{row.keyword}</td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            GAP_BADGE[row.gap_status] || "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {GAP_LABEL[row.gap_status] || row.gap_status}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-slate-700">{row.target_score.toFixed(2)}</td>
                      <td className="px-3 py-2.5 text-slate-700">
                        {row.competitor_max_score.toFixed(2)}
                      </td>
                      <td className="px-3 py-2.5 text-slate-600">{row.search_volume || "—"}</td>
                      <td className="px-3 py-2.5 font-semibold text-indigo-700">
                        {row.opportunity_score.toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
