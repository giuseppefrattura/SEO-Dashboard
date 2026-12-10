"use client";

import React from "react";
import { CrawledPage } from "@/lib/api";

interface SpiderPagesTabProps {
  pages: CrawledPage[];
  total: number;
  search: string;
  onSearchChange: (val: string) => void;
  statusGroup: string;
  onStatusGroupChange: (val: string) => void;
  onlyOrphan: boolean;
  onOnlyOrphanChange: (val: boolean) => void;
  onlyNoindex: boolean;
  onOnlyNoindexChange: (val: boolean) => void;
}

function statusBadgeClass(code: number): string {
  if (code >= 200 && code < 300) return "bg-emerald-50 text-emerald-700";
  if (code >= 300 && code < 400) return "bg-amber-50 text-amber-700";
  return "bg-rose-50 text-rose-700";
}

export function SpiderPagesTab({
  pages,
  total,
  search,
  onSearchChange,
  statusGroup,
  onStatusGroupChange,
  onlyOrphan,
  onOnlyOrphanChange,
  onlyNoindex,
  onOnlyNoindexChange,
}: SpiderPagesTabProps) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <input
          type="text"
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder="Filtra per URL o title..."
          className="min-w-[220px] flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-indigo-500 focus:outline-none"
        />
        <select
          value={statusGroup}
          onChange={(e) => onStatusGroupChange(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm focus:border-indigo-500 focus:outline-none"
        >
          <option value="">Tutti gli status</option>
          <option value="2xx">2xx (OK)</option>
          <option value="3xx">3xx (Redirect)</option>
          <option value="4xx">4xx (Client Error)</option>
          <option value="5xx">5xx / Errore</option>
        </select>
        <label className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700">
          <input
            type="checkbox"
            checked={onlyOrphan}
            onChange={(e) => onOnlyOrphanChange(e.target.checked)}
            className="rounded border-slate-300 text-indigo-600"
          />
          Solo orfane
        </label>
        <label className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700">
          <input
            type="checkbox"
            checked={onlyNoindex}
            onChange={(e) => onOnlyNoindexChange(e.target.checked)}
            className="rounded border-slate-300 text-indigo-600"
          />
          Solo noindex
        </label>
        <span className="ml-auto text-xs text-slate-500">{total} URL trovati</span>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
          <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-3">URL</th>
              <th className="px-3 py-3">Status</th>
              <th className="px-3 py-3">Title</th>
              <th className="px-3 py-3">H1</th>
              <th className="px-3 py-3">Parole</th>
              <th className="px-3 py-3">In / Out</th>
              <th className="px-3 py-3">Rotti</th>
              <th className="px-3 py-3">TTFB</th>
              <th className="px-3 py-3">Flag</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {pages.length === 0 ? (
              <tr>
                <td colSpan={9} className="px-4 py-8 text-center text-sm text-slate-500">
                  Nessuna pagina corrisponde ai filtri selezionati.
                </td>
              </tr>
            ) : (
              pages.map((page) => (
                <tr key={page.id} className="hover:bg-slate-50">
                  <td className="max-w-xs px-4 py-2.5">
                    <p className="truncate font-medium text-slate-800" title={page.url}>
                      {page.url}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      depth {page.depth} · {page.discovered_from}
                      {page.json_ld_types.length > 0 && ` · ${page.json_ld_types.join(", ")}`}
                    </p>
                  </td>
                  <td className="px-3 py-2.5">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 font-semibold ${statusBadgeClass(
                        page.status_code
                      )}`}
                    >
                      {page.status_code || "ERR"}
                    </span>
                  </td>
                  <td className="max-w-[220px] px-3 py-2.5">
                    <p className="truncate text-slate-800" title={page.title || ""}>
                      {page.title || <span className="italic text-rose-600">Mancante</span>}
                    </p>
                    <p className="text-[11px] text-slate-400">{page.title_length} car.</p>
                  </td>
                  <td className="px-3 py-2.5 text-slate-700">{page.h1_count}</td>
                  <td className="px-3 py-2.5 text-slate-700">{page.word_count}</td>
                  <td className="px-3 py-2.5 text-slate-700">
                    {page.inlinks_count} / {page.internal_links_count}
                  </td>
                  <td className="px-3 py-2.5">
                    {page.broken_links_count > 0 ? (
                      <span className="font-semibold text-rose-600">{page.broken_links_count}</span>
                    ) : (
                      <span className="text-slate-400">0</span>
                    )}
                  </td>
                  <td className="px-3 py-2.5 text-slate-600">{page.ttfb_ms.toFixed(0)} ms</td>
                  <td className="px-3 py-2.5">
                    <div className="flex flex-wrap gap-1">
                      {page.is_orphan && (
                        <span className="rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700">
                          Orfana
                        </span>
                      )}
                      {page.is_noindex && (
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                          Noindex
                        </span>
                      )}
                      {page.redirect_chain.length > 0 && (
                        <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-medium text-indigo-700">
                          {page.redirect_chain.length}x 3xx
                        </span>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
