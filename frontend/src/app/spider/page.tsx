"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Download, Play, RefreshCw, Trash2 } from "lucide-react";
import {
  api,
  CrawlDiffResponse,
  CrawledPage,
  CrawlIssue,
  CrawlJob,
  DuplicateCluster,
  KeywordGapAnalysis,
} from "@/lib/api";
import { useClients } from "@/components/ClientContext";
import { SpiderPagesTab } from "@/components/spider/SpiderPagesTab";
import { SpiderIssuesTab } from "@/components/spider/SpiderIssuesTab";
import { SpiderDuplicatesTab } from "@/components/spider/SpiderDuplicatesTab";
import { SpiderKeywordGapTab } from "@/components/spider/SpiderKeywordGapTab";

type ActiveTab = "pages" | "issues" | "duplicates" | "keyword_gap" | "diff";

export default function SpiderPage() {
  const { activeClient } = useClients();
  const [crawls, setCrawls] = useState<CrawlJob[]>([]);
  const [selectedCrawlId, setSelectedCrawlId] = useState<string>("");
  const [activeTab, setActiveTab] = useState<ActiveTab>("pages");

  // Launcher form state
  const [startUrl, setStartUrl] = useState("");
  const [maxUrls, setMaxUrls] = useState(100);
  const [maxDepth, setMaxDepth] = useState(4);
  const [rateLimit, setRateLimit] = useState(5);
  const [similarityThreshold, setSimilarityThreshold] = useState(0.85);
  const [respectRobots, setRespectRobots] = useState(true);
  const [useSitemap, setUseSitemap] = useState(true);
  const [renderJs, setRenderJs] = useState(false);
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Live progress state
  const [liveStatus, setLiveStatus] = useState<{
    status: string;
    urls_crawled: number;
    urls_discovered: number;
    current_url?: string;
  } | null>(null);

  // Selected crawl detail data
  const [pages, setPages] = useState<CrawledPage[]>([]);
  const [pagesTotal, setPagesTotal] = useState(0);
  const [pageSearch, setPageSearch] = useState("");
  const [statusGroup, setStatusGroup] = useState("");
  const [onlyOrphan, setOnlyOrphan] = useState(false);
  const [onlyNoindex, setOnlyNoindex] = useState(false);

  const [issues, setIssues] = useState<CrawlIssue[]>([]);
  const [countsByCode, setCountsByCode] = useState<Record<string, number>>({});
  const [issueSeverity, setIssueSeverity] = useState("");
  const [issueCode, setIssueCode] = useState("");
  const [issueSearch, setIssueSearch] = useState("");

  const [duplicates, setDuplicates] = useState<DuplicateCluster[]>([]);
  const [keywordGap, setKeywordGap] = useState<KeywordGapAnalysis | null>(null);
  const [runningGap, setRunningGap] = useState(false);
  const [diffData, setDiffData] = useState<CrawlDiffResponse | null>(null);
  const [baselineCrawlId, setBaselineCrawlId] = useState<string>("");
  const [autofixNotice, setAutofixNotice] = useState<string | null>(null);

  useEffect(() => {
    if (activeClient?.sites[0]?.domain) {
      setStartUrl(activeClient.sites[0].domain);
    } else {
      setStartUrl("");
    }
  }, [activeClient]);

  const loadCrawls = useCallback(async () => {
    if (!activeClient) {
      setCrawls([]);
      setSelectedCrawlId("");
      return;
    }
    try {
      const list = await api.listCrawls(activeClient.id);
      setCrawls(list);
      setSelectedCrawlId((prev) =>
        prev && list.some((c) => c.id === prev) ? prev : list[0]?.id || ""
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento crawl");
    }
  }, [activeClient]);

  useEffect(() => {
    loadCrawls();
  }, [loadCrawls]);

  const selectedCrawl = crawls.find((c) => c.id === selectedCrawlId) ?? null;

  const loadCrawlDetails = useCallback(async () => {
    if (!selectedCrawlId) return;
    try {
      const [pagesRes, issuesRes, dupRes, gapRes, diffRes] = await Promise.all([
        api.getCrawlPages(selectedCrawlId, {
          search: pageSearch || undefined,
          status_group: statusGroup || undefined,
          only_orphan: onlyOrphan,
          only_noindex: onlyNoindex,
        }),
        api.getCrawlIssues(selectedCrawlId, {
          severity: issueSeverity || undefined,
          code: issueCode || undefined,
          search: issueSearch || undefined,
        }),
        api.getCrawlDuplicates(selectedCrawlId),
        api.getKeywordGap(selectedCrawlId),
        api.getCrawlDiff(selectedCrawlId, baselineCrawlId || undefined),
      ]);
      setPages(pagesRes.items);
      setPagesTotal(pagesRes.total);
      setIssues(issuesRes.items);
      setCountsByCode(issuesRes.counts_by_code);
      setDuplicates(dupRes);
      setKeywordGap(gapRes);
      setDiffData(diffRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento dettagli crawl");
    }
  }, [
    selectedCrawlId,
    baselineCrawlId,
    pageSearch,
    statusGroup,
    onlyOrphan,
    onlyNoindex,
    issueSeverity,
    issueCode,
    issueSearch,
  ]);

  useEffect(() => {
    loadCrawlDetails();
  }, [loadCrawlDetails]);

  // Subscribe to SSE live progress when crawl is pending or running
  useEffect(() => {
    if (!selectedCrawl || (selectedCrawl.status !== "pending" && selectedCrawl.status !== "running")) {
      setLiveStatus(null);
      return;
    }
    const source = new EventSource(api.getCrawlStreamUrl(selectedCrawl.id));
    source.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data) as {
          status: string;
          urls_crawled: number;
          urls_discovered: number;
          current_url?: string;
        };
        setLiveStatus(data);
        if (data.status === "completed" || data.status === "failed") {
          source.close();
          loadCrawls();
          loadCrawlDetails();
        }
      } catch {
        // ignore malformed event payload
      }
    };
    source.onerror = () => {
      source.close();
    };
    return () => {
      source.close();
    };
  }, [selectedCrawl, loadCrawls, loadCrawlDetails]);

  const handleLaunchCrawl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient || !startUrl.trim()) return;
    setError(null);
    setLaunching(true);
    try {
      const matchedSite = activeClient.sites.find((s) => s.domain === startUrl.trim());
      const created = await api.startCrawl({
        client_id: activeClient.id,
        site_id: matchedSite?.id || null,
        start_url: startUrl.trim(),
        config: {
          max_urls: maxUrls,
          max_depth: maxDepth,
          rate_limit_rps: rateLimit,
          respect_robots: respectRobots,
          use_sitemap: useSitemap,
          similarity_threshold: similarityThreshold,
          render_js: renderJs,
        },
      });
      await loadCrawls();
      setSelectedCrawlId(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossibile avviare il crawl");
    } finally {
      setLaunching(false);
    }
  };

  const handleDeleteCrawl = async (crawlId: string) => {
    try {
      await api.deleteCrawl(crawlId);
      await loadCrawls();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore eliminazione crawl");
    }
  };

  const handleRunKeywordGap = async (competitorDomains: string[], csvText?: string) => {
    if (!selectedCrawlId) return;
    setError(null);
    setRunningGap(true);
    try {
      const result = await api.runKeywordGap(selectedCrawlId, {
        competitor_domains: competitorDomains,
        csv_text: csvText,
      });
      setKeywordGap(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore analisi keyword gap");
    } finally {
      setRunningGap(false);
    }
  };

  const handleTriggerAutofixIssue = async (issue: CrawlIssue) => {
    if (!activeClient) return;
    setError(null);
    setAutofixNotice(null);
    try {
      await api.createAutofixJob({
        client_id: activeClient.id,
        source_type: "crawl_issue",
        source_ref_id: issue.id,
        target_url: issue.url,
      });
      setAutofixNotice(`Auto-Fix AI avviato su GitHub per ${issue.code} (${issue.url}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore avvio Auto-Fix AI");
    }
  };

  if (!activeClient) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
        <h1 className="text-xl font-bold text-slate-900">SEO Spider</h1>
        <p className="mt-2 text-sm text-slate-600">
          Seleziona o crea un cliente prima di avviare una scansione tecnica.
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

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">SEO Spider</h1>
          <p className="text-sm text-slate-600">
            Audit tecnico, duplicati SHA-256 / SimHash e Keyword Gap per{" "}
            <span className="font-semibold text-slate-800">{activeClient.name}</span>.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            loadCrawls();
            loadCrawlDetails();
          }}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Aggiorna
        </button>
      </div>

      {/* Launcher */}
      <form
        onSubmit={handleLaunchCrawl}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <div className="grid gap-3 md:grid-cols-4">
          <div className="md:col-span-2">
            <label htmlFor="crawl-url" className="block text-xs font-semibold text-slate-700">
              URL iniziale
            </label>
            <input
              id="crawl-url"
              type="text"
              required
              list="client-sites-list"
              value={startUrl}
              onChange={(e) => setStartUrl(e.target.value)}
              placeholder="https://esempio.it"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
            <datalist id="client-sites-list">
              {activeClient.sites.map((site) => (
                <option key={site.id} value={site.domain} />
              ))}
            </datalist>
          </div>
          <div>
            <label htmlFor="max-urls" className="block text-xs font-semibold text-slate-700">
              Max URL
            </label>
            <input
              id="max-urls"
              type="number"
              min={1}
              max={2000}
              value={maxUrls}
              onChange={(e) => setMaxUrls(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="max-depth" className="block text-xs font-semibold text-slate-700">
              Profondità max
            </label>
            <input
              id="max-depth"
              type="number"
              min={0}
              max={10}
              value={maxDepth}
              onChange={(e) => setMaxDepth(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-5 border-t border-slate-100 pt-3 text-xs text-slate-700">
          <label className="inline-flex items-center gap-2">
            <span>Rate (req/s):</span>
            <input
              type="number"
              min={1}
              max={50}
              step={0.5}
              value={rateLimit}
              onChange={(e) => setRateLimit(Number(e.target.value))}
              className="w-16 rounded border border-slate-300 px-2 py-1"
            />
          </label>
          <label className="inline-flex items-center gap-2">
            <span>Soglia duplicati:</span>
            <input
              type="number"
              min={0.5}
              max={0.99}
              step={0.05}
              value={similarityThreshold}
              onChange={(e) => setSimilarityThreshold(Number(e.target.value))}
              className="w-16 rounded border border-slate-300 px-2 py-1"
            />
          </label>
          <label className="inline-flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={respectRobots}
              onChange={(e) => setRespectRobots(e.target.checked)}
            />
            Rispetta robots.txt
          </label>
          <label className="inline-flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={useSitemap}
              onChange={(e) => setUseSitemap(e.target.checked)}
            />
            Leggi sitemap.xml
          </label>
          <label
            className="inline-flex items-center gap-1.5"
            title="Richiede Playwright opzionale installato sul worker"
          >
            <input
              type="checkbox"
              checked={renderJs}
              onChange={(e) => setRenderJs(e.target.checked)}
            />
            Rendering JS (Playwright / SPA)
          </label>

          <button
            type="submit"
            disabled={launching}
            className="ml-auto inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            {launching ? "Avvio..." : "Avvia Crawl"}
          </button>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}
      </form>

      {/* Crawl selector & Export */}
      {crawls.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center gap-3">
            <label htmlFor="crawl-select" className="text-xs font-semibold uppercase text-slate-500">
              Scansione
            </label>
            <select
              id="crawl-select"
              value={selectedCrawlId}
              onChange={(e) => setSelectedCrawlId(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800"
            >
              {crawls.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.start_url} — {c.status.toUpperCase()} ({c.urls_crawled} URL)
                </option>
              ))}
            </select>
            {selectedCrawl && (
              <button
                type="button"
                onClick={() => handleDeleteCrawl(selectedCrawl.id)}
                className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Elimina
              </button>
            )}
          </div>

          {selectedCrawl && selectedCrawl.status === "completed" && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  api.downloadCrawlExport(
                    selectedCrawl.id,
                    "csv",
                    activeTab === "diff" ? "pages" : activeTab
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" />
                Esporta CSV
              </button>
              <button
                type="button"
                onClick={() =>
                  api.downloadCrawlExport(
                    selectedCrawl.id,
                    "json",
                    activeTab === "diff" ? "pages" : activeTab
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" />
                Esporta JSON
              </button>
            </div>
          )}
        </div>
      )}

      {/* Live progress bar */}
      {selectedCrawl && (selectedCrawl.status === "pending" || selectedCrawl.status === "running") && (
        <div className="rounded-xl border border-indigo-200 bg-indigo-50 p-4">
          <div className="flex items-center justify-between text-xs font-semibold text-indigo-800">
            <span>
              Scansione in corso ({liveStatus?.urls_crawled ?? selectedCrawl.urls_crawled} /{" "}
              {liveStatus?.urls_discovered ?? selectedCrawl.urls_discovered} URL scoperti)
            </span>
            <span>{liveStatus?.status || selectedCrawl.status}</span>
          </div>
          {liveStatus?.current_url && (
            <p className="mt-1 truncate text-xs text-indigo-600">{liveStatus.current_url}</p>
          )}
        </div>
      )}

      {/* KPI cards & Tabs */}
      {selectedCrawl && (
        <>
          <div className="grid gap-4 sm:grid-cols-5">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-[11px] font-semibold uppercase text-slate-500">URL Scansionati</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {selectedCrawl.urls_crawled}
              </p>
            </div>
            <div className="rounded-xl border border-rose-200 bg-white p-4">
              <p className="text-[11px] font-semibold uppercase text-rose-600">Critici</p>
              <p className="mt-1 text-2xl font-bold text-rose-700">
                {selectedCrawl.issues_critical}
              </p>
            </div>
            <div className="rounded-xl border border-amber-200 bg-white p-4">
              <p className="text-[11px] font-semibold uppercase text-amber-600">Avvisi</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">
                {selectedCrawl.issues_warning}
              </p>
            </div>
            <div className="rounded-xl border border-sky-200 bg-white p-4">
              <p className="text-[11px] font-semibold uppercase text-sky-600">Info</p>
              <p className="mt-1 text-2xl font-bold text-sky-700">{selectedCrawl.issues_info}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-[11px] font-semibold uppercase text-slate-500">
                Cluster Duplicati
              </p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {selectedCrawl.duplicate_clusters_count}
              </p>
            </div>
          </div>

          <div className="border-b border-slate-200">
            <nav className="-mb-px flex gap-6 text-sm font-medium">
              {(
                [
                  ["pages", `Pagine URL (${pagesTotal})`],
                  ["issues", `Problemi (${issues.length})`],
                  ["duplicates", `Duplicati (${duplicates.length})`],
                  ["keyword_gap", "Keyword Gap & Cannibalizzazione"],
                  ["diff", "Diff Crawl"],
                ] as [ActiveTab, string][]
              ).map(([tabKey, label]) => (
                <button
                  key={tabKey}
                  type="button"
                  onClick={() => setActiveTab(tabKey)}
                  className={`border-b-2 pb-3 transition-colors ${
                    activeTab === tabKey
                      ? "border-indigo-600 text-indigo-700"
                      : "border-transparent text-slate-500 hover:text-slate-800"
                  }`}
                >
                  {label}
                </button>
              ))}
            </nav>
          </div>

          {activeTab === "pages" && (
            <SpiderPagesTab
              pages={pages}
              total={pagesTotal}
              search={pageSearch}
              onSearchChange={setPageSearch}
              statusGroup={statusGroup}
              onStatusGroupChange={setStatusGroup}
              onlyOrphan={onlyOrphan}
              onOnlyOrphanChange={setOnlyOrphan}
              onlyNoindex={onlyNoindex}
              onOnlyNoindexChange={setOnlyNoindex}
            />
          )}

          {autofixNotice && (
            <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
              <span>{autofixNotice}</span>
              <Link href="/autofix" className="font-semibold underline">
                Apri AI Auto-Fix →
              </Link>
            </div>
          )}

          {activeTab === "issues" && (
            <SpiderIssuesTab
              issues={issues}
              countsByCode={countsByCode}
              severity={issueSeverity}
              onSeverityChange={setIssueSeverity}
              codeFilter={issueCode}
              onCodeFilterChange={setIssueCode}
              search={issueSearch}
              onSearchChange={setIssueSearch}
              onTriggerAutofix={handleTriggerAutofixIssue}
            />
          )}

          {activeTab === "duplicates" && <SpiderDuplicatesTab clusters={duplicates} />}

          {activeTab === "keyword_gap" && (
            <SpiderKeywordGapTab
              competitors={activeClient.competitors}
              analysis={keywordGap}
              running={runningGap}
              onRunAnalysis={handleRunKeywordGap}
            />
          )}

          {activeTab === "diff" && (
            <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Confronto Crawl (Baseline vs Corrente)
                  </h3>
                  <p className="text-xs text-slate-500">
                    Individua nuovi URL, rimozioni, cambi titolo/canonical, nuovi 4xx/5xx e noindex.
                  </p>
                </div>
                <select
                  value={baselineCrawlId}
                  onChange={(e) => setBaselineCrawlId(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800"
                >
                  <option value="">Baseline automatica (precedente)</option>
                  {crawls
                    .filter((c) => c.id !== selectedCrawl.id && c.status === "completed")
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.start_url} ({c.urls_crawled} URL - {c.created_at.slice(0, 10)})
                      </option>
                    ))}
                </select>
              </div>

              {!diffData?.has_baseline ? (
                <div className="rounded-lg border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500">
                  Nessuna scansione baseline disponibile per questo sito. Esegui almeno 2 crawl per
                  confrontarli.
                </div>
              ) : (
                <div className="space-y-5">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
                    {[
                      ["Nuovi URL", diffData.summary.new_urls, "text-emerald-700"],
                      ["Rimossi", diffData.summary.removed_urls, "text-rose-700"],
                      ["Nuovi 4xx/5xx", diffData.summary.new_4xx_5xx, "text-rose-700"],
                      ["Risolti 4xx/5xx", diffData.summary.fixed_4xx_5xx, "text-emerald-700"],
                      ["Titoli cambiati", diffData.summary.changed_titles, "text-amber-700"],
                      ["Canonical cambiati", diffData.summary.changed_canonicals, "text-amber-700"],
                      ["Nuovi Noindex", diffData.summary.newly_noindexed, "text-rose-700"],
                    ].map(([label, val, color]) => (
                      <div key={String(label)} className="rounded-lg bg-slate-50 p-3">
                        <p className="text-[11px] text-slate-500">{label}</p>
                        <p className={`mt-1 text-lg font-bold ${color}`}>{val}</p>
                      </div>
                    ))}
                  </div>

                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="rounded-lg border border-slate-200 p-3">
                      <p className="mb-2 text-xs font-semibold text-emerald-700">
                        Nuovi URL ({diffData.new_urls.length})
                      </p>
                      <ul className="max-h-48 space-y-1 overflow-y-auto text-xs text-slate-700">
                        {diffData.new_urls.length === 0 ? (
                          <li className="text-slate-400">Nessuno</li>
                        ) : (
                          diffData.new_urls.map((u) => (
                            <li key={u} className="truncate font-mono">
                              {u}
                            </li>
                          ))
                        )}
                      </ul>
                    </div>

                    <div className="rounded-lg border border-slate-200 p-3">
                      <p className="mb-2 text-xs font-semibold text-rose-700">
                        URL Rimossi ({diffData.removed_urls.length})
                      </p>
                      <ul className="max-h-48 space-y-1 overflow-y-auto text-xs text-slate-700">
                        {diffData.removed_urls.length === 0 ? (
                          <li className="text-slate-400">Nessuno</li>
                        ) : (
                          diffData.removed_urls.map((u) => (
                            <li key={u} className="truncate font-mono">
                              {u}
                            </li>
                          ))
                        )}
                      </ul>
                    </div>
                  </div>

                  {diffData.new_4xx_5xx.length > 0 && (
                    <div className="rounded-lg border border-rose-200 bg-rose-50/40 p-3">
                      <p className="mb-2 text-xs font-semibold text-rose-800">
                        Nuovi Errori HTTP 4xx / 5xx
                      </p>
                      <ul className="space-y-1 text-xs text-rose-900">
                        {diffData.new_4xx_5xx.map((row) => (
                          <li key={row.url} className="font-mono">
                            {row.url} ({row.previous_status ?? "nuovo"} → {row.current_status})
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {diffData.changed_titles.length > 0 && (
                    <div className="rounded-lg border border-slate-200 p-3">
                      <p className="mb-2 text-xs font-semibold text-slate-800">
                        Titoli Modificati ({diffData.changed_titles.length})
                      </p>
                      <div className="max-h-48 space-y-2 overflow-y-auto text-xs">
                        {diffData.changed_titles.map((row) => (
                          <div key={row.url} className="rounded bg-slate-50 p-2">
                            <p className="truncate font-mono text-slate-700">{row.url}</p>
                            <p className="text-rose-600 line-through">
                              {row.previous || "(vuoto)"}
                            </p>
                            <p className="text-emerald-700">{row.current || "(vuoto)"}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
