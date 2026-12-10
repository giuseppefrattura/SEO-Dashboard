"use client";

import React from "react";
import { CopyCheck } from "lucide-react";
import { DuplicateCluster } from "@/lib/api";

export function SpiderDuplicatesTab({ clusters }: { clusters: DuplicateCluster[] }) {
  if (clusters.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
        Nessun cluster di contenuti duplicati o quasi-duplicati rilevato in questo crawl.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {clusters.map((cluster) => (
        <div
          key={cluster.id}
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2">
              <CopyCheck className="h-4 w-4 text-indigo-600" />
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                  cluster.cluster_type === "exact"
                    ? "bg-rose-50 text-rose-700"
                    : "bg-amber-50 text-amber-700"
                }`}
              >
                {cluster.cluster_type === "exact" ? "Duplicato Esatto" : "Quasi-Duplicato"}
              </span>
              <span className="text-xs font-medium text-slate-600">
                Similarità: {Math.round(cluster.similarity * 100)}% · {cluster.size} URL
              </span>
            </div>
            <div className="text-xs text-slate-500">
              Canonical suggerito:{" "}
              <span className="font-medium text-emerald-700">
                {cluster.canonical_candidate_url}
              </span>
            </div>
          </div>
          <ul className="mt-3 space-y-1.5 text-xs">
            {cluster.urls.map((url) => (
              <li
                key={url}
                className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2"
              >
                <span className="truncate font-mono text-slate-800">{url}</span>
                {url === cluster.canonical_candidate_url && (
                  <span className="ml-2 shrink-0 rounded bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                    Canonical
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
