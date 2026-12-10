"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  ExternalLink,
  GitMerge,
  GitPullRequest,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Trash2,
  Wrench,
  XCircle,
} from "lucide-react";
import { api, AutoFixJob, GitHubRepoConnection } from "@/lib/api";
import { useClients } from "@/components/ClientContext";

type AutofixTab = "jobs" | "repos";

const STATUS_BADGE: Record<string, string> = {
  pending: "bg-slate-100 text-slate-700",
  analyzing: "bg-sky-50 text-sky-700",
  pr_open: "bg-indigo-50 text-indigo-700",
  merged: "bg-emerald-50 text-emerald-700",
  closed: "bg-slate-100 text-slate-500",
  reverted: "bg-amber-50 text-amber-800",
  failed: "bg-rose-50 text-rose-700",
};

const RISK_BADGE: Record<string, string> = {
  low: "bg-emerald-50 text-emerald-700",
  medium: "bg-amber-50 text-amber-700",
  high: "bg-rose-50 text-rose-700",
};

export default function AutoFixPage() {
  const { activeClient } = useClients();
  const [tab, setTab] = useState<AutofixTab>("jobs");
  const [repos, setRepos] = useState<GitHubRepoConnection[]>([]);
  const [jobs, setJobs] = useState<AutoFixJob[]>([]);
  const [selectedJobId, setSelectedJobId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Manual AutoFix form
  const [manualRepoId, setManualRepoId] = useState("");
  const [manualCategory, setManualCategory] = useState<
    "onpage_meta" | "root_files" | "technical_code" | "content_seo"
  >("onpage_meta");
  const [manualUrl, setManualUrl] = useState("");
  const [manualSummary, setManualSummary] = useState("");

  // Repo connection form
  const [repoName, setRepoName] = useState("");
  const [defaultBranch, setDefaultBranch] = useState("master");
  const [patToken, setPatToken] = useState("");
  const [frameworkHint, setFrameworkHint] = useState<
    "auto" | "html" | "hugo" | "astro" | "jekyll" | "eleventy"
  >("auto");
  const [contentRoot, setContentRoot] = useState("");
  const [publicRoot, setPublicRoot] = useState("");
  const [autoMergeLow, setAutoMergeLow] = useState(false);
  const [requireCi, setRequireCi] = useState(true);

  const loadData = useCallback(async () => {
    if (!activeClient) {
      setRepos([]);
      setJobs([]);
      return;
    }
    try {
      const [repoList, jobList] = await Promise.all([
        api.listAutofixRepos(activeClient.id),
        api.listAutofixJobs(activeClient.id),
      ]);
      setRepos(repoList);
      setJobs(jobList);
      setManualRepoId((prev) =>
        prev && repoList.some((r) => r.id === prev) ? prev : repoList[0]?.id || ""
      );
      setSelectedJobId((prev) =>
        prev && jobList.some((j) => j.id === prev) ? prev : jobList[0]?.id || ""
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento AI Auto-Fix");
    }
  }, [activeClient]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Poll while any job is pending or analyzing
  useEffect(() => {
    const hasRunning = jobs.some((j) => j.status === "pending" || j.status === "analyzing");
    if (!hasRunning) return;
    const timer = setInterval(loadData, 2500);
    return () => clearInterval(timer);
  }, [jobs, loadData]);

  const handleAddRepo = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient || !repoName.trim() || !patToken.trim()) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.createAutofixRepo({
        client_id: activeClient.id,
        repo_full_name: repoName.trim(),
        default_branch: defaultBranch.trim() || "master",
        token: patToken.trim(),
        framework_hint: frameworkHint,
        content_root: contentRoot.trim(),
        public_root: publicRoot.trim(),
        auto_merge_low_risk: autoMergeLow,
        require_ci_pass: requireCi,
      });
      setRepoName("");
      setPatToken("");
      setContentRoot("");
      setPublicRoot("");
      await loadData();
      setMessage("Repository GitHub collegato con successo.");
      setTab("jobs");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore collegamento repository");
    } finally {
      setBusy(false);
    }
  };

  const handleTestRepo = async (repoId: string) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.testAutofixRepo(repoId);
      setMessage(
        `Connessione OK a ${res.full_name} (${res.default_branch} @ ${res.head_sha.slice(0, 7)}).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Test connessione GitHub fallito");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteRepo = async (repoId: string) => {
    try {
      await api.deleteAutofixRepo(repoId);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore rimozione repository");
    }
  };

  const handleLaunchManualJob = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient || !manualSummary.trim()) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const created = await api.createAutofixJob({
        client_id: activeClient.id,
        repo_connection_id: manualRepoId || null,
        source_type: "manual",
        category: manualCategory,
        target_url: manualUrl.trim(),
        problem_summary: manualSummary.trim(),
      });
      setManualSummary("");
      await loadData();
      setSelectedJobId(created.id);
      setMessage("Analisi AI e apertura Pull Request avviate in background.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore avvio AI Auto-Fix");
    } finally {
      setBusy(false);
    }
  };

  const handleMerge = async (jobId: string, force = false) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.mergeAutofixJob(jobId, force);
      await loadData();
      setMessage("Pull Request mergiata su master! Il sito verrà aggiornato dal tuo workflow.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore durante il merge");
    } finally {
      setBusy(false);
    }
  };

  const handleSyncCi = async (jobId: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.syncAutofixJobCi(jobId);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore verifica CI GitHub");
    } finally {
      setBusy(false);
    }
  };

  const handleClosePr = async (jobId: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.closeAutofixJob(jobId);
      await loadData();
      setMessage("Pull Request chiusa e branch temporaneo rimosso.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore chiusura PR");
    } finally {
      setBusy(false);
    }
  };

  const handleRevert = async (jobId: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.revertAutofixJob(jobId);
      await loadData();
      setMessage("Rollback eseguito su master con commit di revert dedicato.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore rollback commit");
    } finally {
      setBusy(false);
    }
  };

  if (!activeClient) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
        <h1 className="text-xl font-bold text-slate-900">AI Auto-Fix su GitHub</h1>
        <p className="mt-2 text-sm text-slate-600">
          Seleziona o crea un cliente prima di collegare un repository GitHub.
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

  const selected = jobs.find((j) => j.id === selectedJobId) ?? null;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">AI Auto-Fix su GitHub</h1>
          <p className="text-sm text-slate-600">
            Genera patch SEO con AI, apri Pull Request verso <code>master</code>, verifica il
            diff ed esegui il merge con 1 click per{" "}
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

      {message && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="border-b border-slate-200">
        <nav className="-mb-px flex gap-6 text-sm font-medium">
          <button
            type="button"
            onClick={() => setTab("jobs")}
            className={`inline-flex items-center gap-2 border-b-2 pb-3 ${
              tab === "jobs"
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <GitPullRequest className="h-4 w-4" />
            Coda Fix &amp; Pull Request ({jobs.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("repos")}
            className={`inline-flex items-center gap-2 border-b-2 pb-3 ${
              tab === "repos"
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <ShieldCheck className="h-4 w-4" />
            Repository GitHub ({repos.length})
          </button>
        </nav>
      </div>

      {tab === "repos" && (
        <div className="space-y-5">
          <form
            onSubmit={handleAddRepo}
            className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h2 className="text-sm font-semibold text-slate-900">Collega Repository GitHub</h2>
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Repository (owner/repo)
                </label>
                <input
                  type="text"
                  required
                  placeholder="utente/mio-sito"
                  value={repoName}
                  onChange={(e) => setRepoName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Branch di destinazione
                </label>
                <input
                  type="text"
                  required
                  value={defaultBranch}
                  onChange={(e) => setDefaultBranch(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Fine-Grained PAT GitHub
                </label>
                <input
                  type="password"
                  required
                  placeholder="github_pat_..."
                  value={patToken}
                  onChange={(e) => setPatToken(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Framework Statico
                </label>
                <select
                  value={frameworkHint}
                  onChange={(e) =>
                    setFrameworkHint(
                      e.target.value as "auto" | "html" | "hugo" | "astro" | "jekyll" | "eleventy"
                    )
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                >
                  <option value="auto">Rilevamento automatico</option>
                  <option value="html">HTML / Statico puro</option>
                  <option value="hugo">Hugo (Markdown)</option>
                  <option value="astro">Astro (MD / MDX / Astro)</option>
                  <option value="jekyll">Jekyll (_posts Markdown)</option>
                  <option value="eleventy">Eleventy (11ty)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Cartella Contenuti (opz.)
                </label>
                <input
                  type="text"
                  placeholder="es. content/ o src/content/"
                  value={contentRoot}
                  onChange={(e) => setContentRoot(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Cartella File Pubblici (opz.)
                </label>
                <input
                  type="text"
                  placeholder="es. public/ o static/"
                  value={publicRoot}
                  onChange={(e) => setPublicRoot(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-6 border-t border-slate-100 pt-3 text-xs text-slate-700">
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={requireCi}
                  onChange={(e) => setRequireCi(e.target.checked)}
                />
                Richiedi check CI verdi prima del merge (se presenti su GitHub)
              </label>
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={autoMergeLow}
                  onChange={(e) => setAutoMergeLow(e.target.checked)}
                />
                Auto-merge automatico per fix a basso rischio (risk=low)
              </label>
              <button
                type="submit"
                disabled={busy}
                className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Plus className="h-3.5 w-3.5" />
                Salva Repository
              </button>
            </div>
          </form>

          <div className="space-y-3">
            {repos.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-xs text-slate-500">
                Nessun repository GitHub collegato. Aggiungine uno sopra (permessi consigliati:
                Contents R/W, Pull Requests R/W, Checks Read).
              </div>
            ) : (
              repos.map((r) => (
                <div
                  key={r.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 text-xs"
                >
                  <div>
                    <p className="font-mono text-sm font-semibold text-slate-900">
                      {r.repo_full_name}
                    </p>
                    <p className="mt-0.5 text-slate-500">
                      Branch: <code>{r.default_branch}</code> · Stack: <b>{r.framework_hint}</b> ·
                      Auto-merge low: <b>{r.auto_merge_low_risk ? "SI" : "NO"}</b>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleTestRepo(r.id)}
                      className="rounded-lg border border-slate-200 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      Test Connessione
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteRepo(r.id)}
                      className="text-slate-400 hover:text-rose-600"
                      aria-label="Elimina repository"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === "jobs" && (
        <div className="space-y-6">
          {repos.length === 0 ? (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-5 text-xs text-amber-900">
              Collega prima il repository GitHub nella tab{" "}
              <button
                type="button"
                onClick={() => setTab("repos")}
                className="font-semibold underline"
              >
                Repository GitHub
              </button>{" "}
              per poter avviare fix automatici.
            </div>
          ) : (
            <form
              onSubmit={handleLaunchManualJob}
              className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
            >
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-800">
                <Wrench className="h-4 w-4 text-indigo-600" />
                Nuovo Fix Manuale con AI su GitHub
              </div>
              <div className="grid gap-3 sm:grid-cols-3">
                <select
                  value={manualRepoId}
                  onChange={(e) => setManualRepoId(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                >
                  {repos.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.repo_full_name} ({r.default_branch})
                    </option>
                  ))}
                </select>
                <select
                  value={manualCategory}
                  onChange={(e) =>
                    setManualCategory(
                      e.target.value as
                        | "onpage_meta"
                        | "root_files"
                        | "technical_code"
                        | "content_seo"
                    )
                  }
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                >
                  <option value="onpage_meta">Meta Tag &amp; On-Page</option>
                  <option value="root_files">File Root (robots.txt / llms.txt)</option>
                  <option value="technical_code">Struttura, Link 404 &amp; JSON-LD</option>
                  <option value="content_seo">Contenuti &amp; Nuove Pagine</option>
                </select>
                <input
                  type="text"
                  placeholder="URL target (es. https://sito.it/guida)"
                  value={manualUrl}
                  onChange={(e) => setManualUrl(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div className="flex flex-wrap gap-3">
                <input
                  type="text"
                  required
                  placeholder="Descrivi il fix SEO richiesto (es. Aggiungi meta description e Schema FAQ alla pagina)"
                  value={manualSummary}
                  onChange={(e) => setManualSummary(e.target.value)}
                  className="min-w-[260px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
                <button
                  type="submit"
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  <Wrench className="h-3.5 w-3.5" />
                  Genera PR con AI
                </button>
              </div>
            </form>
          )}

          {jobs.length > 0 && (
            <div className="grid gap-6 lg:grid-cols-3">
              <div className="space-y-2">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Storico Fix ({jobs.length})
                </h2>
                {jobs.map((job) => (
                  <button
                    key={job.id}
                    type="button"
                    onClick={() => setSelectedJobId(job.id)}
                    className={`w-full rounded-xl border p-3.5 text-left transition-colors ${
                      job.id === selectedJobId
                        ? "border-indigo-400 bg-indigo-50/40"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          STATUS_BADGE[job.status] || "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {job.status}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          RISK_BADGE[job.risk_level] || "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {job.risk_level}
                      </span>
                    </div>
                    <p className="mt-2 line-clamp-2 text-xs font-semibold text-slate-900">
                      {job.problem_summary}
                    </p>
                    <p className="mt-1 truncate font-mono text-[11px] text-slate-500">
                      {job.pr_number ? `PR #${job.pr_number}` : job.category} ·{" "}
                      {job.created_at.slice(0, 16)}
                    </p>
                  </button>
                ))}
              </div>

              {selected && (
                <div className="space-y-4 lg:col-span-2">
                  <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                              STATUS_BADGE[selected.status] || "bg-slate-100"
                            }`}
                          >
                            {selected.status}
                          </span>
                          <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-700">
                            CI: {selected.ci_status}
                          </span>
                          {selected.branch_name && (
                            <span className="font-mono text-xs text-slate-500">
                              {selected.branch_name}
                            </span>
                          )}
                        </div>
                        <p className="text-sm font-semibold text-slate-900">
                          {selected.problem_summary}
                        </p>
                        {selected.target_url && (
                          <p className="text-xs text-slate-500">{selected.target_url}</p>
                        )}
                      </div>

                      <div className="flex flex-wrap gap-2">
                        {selected.pr_url && (
                          <a
                            href={selected.pr_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                            GitHub PR #{selected.pr_number}
                          </a>
                        )}
                        {selected.status === "pr_open" && (
                          <>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleSyncCi(selected.id)}
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                              Check CI
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleMerge(selected.id, false)}
                              className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
                            >
                              <GitMerge className="h-3.5 w-3.5" />
                              Approva &amp; Merge su master
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleClosePr(selected.id)}
                              className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
                            >
                              <XCircle className="h-3.5 w-3.5" />
                              Chiudi PR
                            </button>
                          </>
                        )}
                        {selected.status === "merged" && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleRevert(selected.id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            Rollback su master
                          </button>
                        )}
                      </div>
                    </div>

                    {selected.error_message && (
                      <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                        {selected.error_message}
                      </div>
                    )}

                    {selected.ai_explanation && (
                      <div className="mt-4 rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
                        <span className="font-semibold text-slate-900">Spiegazione AI: </span>
                        {selected.ai_explanation}
                      </div>
                    )}

                    {selected.target_files.length > 0 && (
                      <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
                        <span className="text-slate-500">File coinvolti:</span>
                        {selected.target_files.map((f) => (
                          <code
                            key={f}
                            className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px]"
                          >
                            {f}
                          </code>
                        ))}
                      </div>
                    )}

                    {selected.unified_diff && (
                      <div className="mt-4">
                        <p className="mb-2 text-xs font-semibold text-slate-700">
                          Unified Diff Preview
                        </p>
                        <pre className="max-h-96 overflow-x-auto overflow-y-auto rounded-lg bg-slate-950 p-3 font-mono text-[11px] leading-relaxed text-slate-100">
                          {selected.unified_diff.split("\n").map((line, i) => {
                            let cls = "text-slate-300";
                            if (line.startsWith("+") && !line.startsWith("+++")) {
                              cls = "bg-emerald-950/60 text-emerald-300";
                            } else if (line.startsWith("-") && !line.startsWith("---")) {
                              cls = "bg-rose-950/60 text-rose-300";
                            } else if (line.startsWith("@@")) {
                              cls = "text-indigo-300";
                            }
                            return (
                              <div key={i} className={cls}>
                                {line || " "}
                              </div>
                            );
                          })}
                        </pre>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
