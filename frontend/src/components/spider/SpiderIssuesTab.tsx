"use client";

import React from "react";
import { Wrench } from "lucide-react";
import { CrawlIssue } from "@/lib/api";

interface SpiderIssuesTabProps {
  issues: CrawlIssue[];
  countsByCode: Record<string, number>;
  severity: string;
  onSeverityChange: (val: string) => void;
  codeFilter: string;
  onCodeFilterChange: (val: string) => void;
  search: string;
  onSearchChange: (val: string) => void;
  onTriggerAutofix?: (issue: CrawlIssue) => void;
}

const SEVERITY_BADGE: Record<string, string> = {
  critical: "bg-rose-50 text-rose-700 border-rose-200",
  warning: "bg-amber-50 text-amber-700 border-amber-200",
  info: "bg-sky-50 text-sky-700 border-sky-200",
};

const SEVERITY_LABEL: Record<string, string> = {
  critical: "Critico",
  warning: "Avviso",
  info: "Info",
};

export function SpiderIssuesTab({
  issues,
  countsByCode,
  severity,
  onSeverityChange,
  codeFilter,
  onCodeFilterChange,
  search,
  onSearchChange,
  onTriggerAutofix,
}: SpiderIssuesTabProps) {
  const codeEntries = Object.entries(countsByCode).sort((a, b) => b[1] - a[1]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <input
          type="text"
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder="Cerca URL o descrizione problema..."
          className="min-w-[220px] flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-indigo-500 focus:outline-none"
        />
        <select
          value={severity}
          onChange={(e) => onSeverityChange(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm focus:border-indigo-500 focus:outline-none"
        >
          <option value="">Tutte le severità</option>
          <option value="critical">Critici</option>
          <option value="warning">Avvisi</option>
          <option value="info">Info</option>
        </select>
        {codeFilter && (
          <button
            type="button"
            onClick={() => onCodeFilterChange("")}
            className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700"
          >
            Codice: {codeFilter} ×
          </button>
        )}
      </div>

      {codeEntries.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {codeEntries.map(([code, count]) => {
            const active = codeFilter === code;
            return (
              <button
                key={code}
                type="button"
                onClick={() => onCodeFilterChange(active ? "" : code)}
                className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                  active
                    ? "border-indigo-500 bg-indigo-600 text-white"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {code} ({count})
              </button>
            );
          })}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
          <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-3">Severità</th>
              <th className="px-3 py-3">Codice</th>
              <th className="px-3 py-3">URL</th>
              <th className="px-4 py-3">Dettaglio</th>
              {onTriggerAutofix && <th className="px-4 py-3 text-right">Auto-Fix</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {issues.length === 0 ? (
              <tr>
                <td
                  colSpan={onTriggerAutofix ? 5 : 4}
                  className="px-4 py-8 text-center text-sm text-slate-500"
                >
                  Nessun problema rilevato per questi filtri.
                </td>
              </tr>
            ) : (
              issues.map((issue) => (
                <tr key={issue.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5">
                    <span
                      className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                        SEVERITY_BADGE[issue.severity] || "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {SEVERITY_LABEL[issue.severity] || issue.severity}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 font-mono text-[11px] text-slate-700">{issue.code}</td>
                  <td className="max-w-xs px-3 py-2.5">
                    <p className="truncate font-medium text-slate-800" title={issue.url}>
                      {issue.url}
                    </p>
                  </td>
                  <td className="px-4 py-2.5 text-slate-600">{issue.message}</td>
                  {onTriggerAutofix && (
                    <td className="px-4 py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => onTriggerAutofix(issue)}
                        className="inline-flex items-center gap-1 rounded border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100"
                      >
                        <Wrench className="h-3 w-3" />
                        Fix AI
                      </button>
                    </td>
                  )}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
