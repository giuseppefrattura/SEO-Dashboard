"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Download, Globe } from "lucide-react";
import { api, PublicSharedReport } from "@/lib/api";

export default function PublicSharedReportPage() {
  const params = useParams<{ token: string }>();
  const token = params?.token || "";
  const [report, setReport] = useState<PublicSharedReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!token) return;
    api
      .getPublicReport(token)
      .then(setReport)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Report non trovato")
      )
      .finally(() => setLoading(false));
  }, [token]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Caricamento report pubblico...
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
        <div className="max-w-md rounded-xl border border-rose-200 bg-white p-6 text-center shadow-sm">
          <h1 className="text-lg font-bold text-slate-900">Report non disponibile</h1>
          <p className="mt-2 text-sm text-slate-600">
            {error || "Il link non è valido o la condivisione è stata disattivata."}
          </p>
        </div>
      </div>
    );
  }

  const brandColor = report.branding.brand_primary_color || "#4f46e5";
  const cur = report.summary_data?.wow?.current;
  const deltas = report.summary_data?.wow?.deltas;
  const cwv = report.summary_data?.cwv;

  return (
    <div className="public-report-light min-h-screen bg-slate-50 py-10 px-4 text-slate-900">
      <div className="mx-auto max-w-4xl space-y-6">
        <header
          className="flex flex-wrap items-center justify-between gap-4 rounded-2xl p-6 text-white shadow-sm"
          style={{ backgroundColor: brandColor }}
        >
          <div className="flex items-center gap-3">
            {report.branding.brand_logo_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={report.branding.brand_logo_url}
                alt={report.branding.brand_name}
                className="h-10 w-10 rounded-lg bg-white/90 object-contain p-1"
              />
            ) : (
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-white/20">
                <Globe className="h-5 w-5" />
              </div>
            )}
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-white/80">
                {report.branding.brand_name}
              </p>
              <h1 className="text-xl font-bold">
                Report Settimanale SEO — {report.client_name}
              </h1>
              <p className="text-xs text-white/80">
                Periodo: {report.period_start} → {report.period_end}
              </p>
            </div>
          </div>

          <a
            href={api.getPublicReportPdfUrl(token)}
            className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-slate-900 shadow-sm hover:bg-slate-100"
          >
            <Download className="h-4 w-4" />
            Scarica PDF
          </a>
        </header>

        {cur && deltas && (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Click</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{cur.clicks}</p>
              <p className="text-xs text-slate-500">{deltas.clicks_pct ?? 0}% WoW</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Impressioni</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{cur.impressions}</p>
              <p className="text-xs text-slate-500">{deltas.impressions_pct ?? 0}% WoW</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">CTR</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {(cur.ctr * 100).toFixed(2)}%
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Posizione Media</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {cur.position.toFixed(1)}
              </p>
            </div>
          </div>
        )}

        {cwv && (
          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-slate-900">
              Core Web Vitals (Ultimo Snapshot PageSpeed)
            </h2>
            <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-[11px] text-slate-500">Performance</p>
                <p className="text-lg font-bold">{cwv.performance_score}/100</p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-[11px] text-slate-500">SEO</p>
                <p className="text-lg font-bold">{cwv.seo_score}/100</p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-[11px] text-slate-500">LCP</p>
                <p className="text-lg font-bold">{Math.round(cwv.lcp_ms)} ms</p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-[11px] text-slate-500">INP</p>
                <p className="text-lg font-bold">{Math.round(cwv.inp_ms)} ms</p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-[11px] text-slate-500">CLS</p>
                <p className="text-lg font-bold">{cwv.cls}</p>
              </div>
            </div>
          </section>
        )}

        <section className="rounded-xl border border-slate-200 bg-white p-6">
          <h2 className="text-sm font-semibold text-slate-900">Sintesi Esecutiva</h2>
          <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">
            {report.ai_executive_summary}
          </p>
        </section>

        <div className="grid gap-6 md:grid-cols-2">
          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-rose-700">
              Problemi Rilevati ({report.problems.length})
            </h2>
            <ul className="mt-3 space-y-2 text-xs text-slate-700">
              {report.problems.length === 0 ? (
                <li className="text-slate-400">Nessun problema rilevato.</li>
              ) : (
                report.problems.slice(0, 10).map((p, idx) => (
                  <li key={idx} className="rounded-lg bg-rose-50/50 p-2.5">
                    <span className="font-semibold text-rose-800">{p.entity}</span> — {p.message}
                  </li>
                ))
              )}
            </ul>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-emerald-700">
              Opportunità ({report.opportunities.length})
            </h2>
            <ul className="mt-3 space-y-2 text-xs text-slate-700">
              {report.opportunities.length === 0 ? (
                <li className="text-slate-400">Nessuna opportunità rilevata.</li>
              ) : (
                report.opportunities.slice(0, 10).map((o, idx) => (
                  <li key={idx} className="rounded-lg bg-emerald-50/50 p-2.5">
                    <span className="font-semibold text-emerald-800">{o.query}</span> (pos{" "}
                    {o.position?.toFixed(1)}) — {o.recommendation}
                  </li>
                ))
              )}
            </ul>
          </section>
        </div>

        {report.action_items.length > 0 && (
          <section className="rounded-xl border border-slate-200 bg-white p-6">
            <h2 className="text-sm font-semibold text-slate-900">Piano d&apos;Azione</h2>
            <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-sm text-slate-700">
              {report.action_items.map((item, idx) => (
                <li key={idx}>
                  {typeof item === "string" ? item : JSON.stringify(item)}
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
    </div>
  );
}
