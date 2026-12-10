"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Bot,
  CheckCircle2,
  Download,
  Play,
  Plus,
  Send,
  Trash2,
} from "lucide-react";
import {
  AgentRun,
  api,
  CardTemplate,
  ContentCard,
  DiscoverySource,
  PublishConnector,
} from "@/lib/api";
import { useClients } from "@/components/ClientContext";

type AgentTab = "queue" | "sources" | "templates" | "connectors";

const STATUS_BADGE: Record<ContentCard["status"], string> = {
  draft: "bg-slate-100 text-slate-700",
  in_review: "bg-amber-50 text-amber-700",
  approved: "bg-indigo-50 text-indigo-700",
  published: "bg-emerald-50 text-emerald-700",
};

export default function AgentPage() {
  const { activeClient } = useClients();
  const [tab, setTab] = useState<AgentTab>("queue");

  const [sources, setSources] = useState<DiscoverySource[]>([]);
  const [templates, setTemplates] = useState<CardTemplate[]>([]);
  const [connectors, setConnectors] = useState<PublishConnector[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [cards, setCards] = useState<ContentCard[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedCardId, setSelectedCardId] = useState("");

  // Editor state
  const [editTitle, setEditTitle] = useState("");
  const [editSlug, setEditSlug] = useState("");
  const [editMetaTitle, setEditMetaTitle] = useState("");
  const [editMetaDesc, setEditMetaDesc] = useState("");
  const [editMarkdown, setEditMarkdown] = useState("");
  const [selectedConnectorId, setSelectedConnectorId] = useState("");
  const [showPreview, setShowPreview] = useState(true);

  // Forms
  const [srcName, setSrcName] = useState("");
  const [srcType, setSrcType] = useState<DiscoverySource["source_type"]>("rss");
  const [srcUrl, setSrcUrl] = useState("");
  const [srcAutoPublish, setSrcAutoPublish] = useState(false);

  const [runSourceId, setRunSourceId] = useState("");
  const [runTemplateId, setRunTemplateId] = useState("");
  const [activeRunId, setActiveRunId] = useState("");

  const [tplName, setTplName] = useState("");
  const [tplSchema, setTplSchema] = useState("Article");
  const [tplFields, setTplFields] = useState("reading_time, target_audience");
  const [tplPrompt, setTplPrompt] = useState("");

  const [connName, setConnName] = useState("");
  const [connType, setConnType] = useState<PublishConnector["connector_type"]>("wordpress");
  const [connEndpoint, setConnEndpoint] = useState("");
  const [connUser, setConnUser] = useState("");
  const [connSecret, setConnSecret] = useState("");

  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!activeClient) return;
    try {
      const [srcList, tplList, connList, runList, cardList] = await Promise.all([
        api.listSources(activeClient.id),
        api.listTemplates(activeClient.id),
        api.listConnectors(activeClient.id),
        api.listAgentRuns(activeClient.id),
        api.listCards(activeClient.id, statusFilter || undefined),
      ]);
      setSources(srcList);
      setTemplates(tplList);
      setConnectors(connList);
      setRuns(runList);
      setCards(cardList);
      setSelectedConnectorId((prev) =>
        prev && connList.some((c) => c.id === prev) ? prev : connList[0]?.id || ""
      );
      setSelectedCardId((prev) =>
        prev && cardList.some((c) => c.id === prev) ? prev : cardList[0]?.id || ""
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento dati agente");
    }
  }, [activeClient, statusFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const selectedCard = cards.find((c) => c.id === selectedCardId) ?? null;

  useEffect(() => {
    if (!selectedCard) return;
    setEditTitle(selectedCard.title);
    setEditSlug(selectedCard.slug);
    setEditMetaTitle(selectedCard.meta_title);
    setEditMetaDesc(selectedCard.meta_description);
    setEditMarkdown(selectedCard.markdown_body);
  }, [selectedCard]);

  // SSE stream for active run
  useEffect(() => {
    if (!activeRunId) return;
    const run = runs.find((r) => r.id === activeRunId);
    if (!run || (run.status !== "pending" && run.status !== "running")) return;

    const source = new EventSource(api.getAgentRunStreamUrl(activeRunId));
    source.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data) as { status: string };
        loadAll();
        if (data.status === "completed" || data.status === "failed") {
          source.close();
        }
      } catch {
        // ignore malformed event
      }
    };
    source.onerror = () => source.close();
    return () => source.close();
  }, [activeRunId, runs, loadAll]);

  const handleSaveCard = async (nextStatus?: ContentCard["status"]) => {
    if (!selectedCard) return;
    setError(null);
    setMessage(null);
    try {
      await api.updateCard(selectedCard.id, {
        title: editTitle,
        slug: editSlug,
        meta_title: editMetaTitle,
        meta_description: editMetaDesc,
        markdown_body: editMarkdown,
        status: nextStatus,
      });
      setMessage(nextStatus ? `Scheda aggiornata a '${nextStatus}'.` : "Modifiche salvate.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore aggiornamento scheda");
    }
  };

  const handlePublishCard = async () => {
    if (!selectedCard || !selectedConnectorId) return;
    setError(null);
    setMessage(null);
    try {
      const res = await api.publishCard(selectedCard.id, selectedConnectorId);
      setMessage(`Scheda pubblicata: ${res.published_url}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore pubblicazione scheda");
    }
  };

  const handleCreateSource = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient || !srcName.trim()) return;
    setError(null);
    try {
      await api.createSource({
        client_id: activeClient.id,
        name: srcName.trim(),
        source_type: srcType,
        url_or_query: srcUrl.trim(),
        auto_publish: srcAutoPublish,
      });
      setSrcName("");
      setSrcUrl("");
      setSrcAutoPublish(false);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore creazione fonte");
    }
  };

  const handleStartRun = async () => {
    if (!activeClient) return;
    setError(null);
    setMessage(null);
    try {
      const created = await api.startAgentRun({
        client_id: activeClient.id,
        source_id: runSourceId || null,
        template_id: runTemplateId || null,
        max_cards: 3,
      });
      setActiveRunId(created.id);
      setMessage("Esecuzione agente avviata.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore avvio agente");
    }
  };

  const handleCreateTemplate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient || !tplName.trim()) return;
    const fields = tplFields
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
      .map((name) => ({ name, type: "string" }));
    await api.createTemplate({
      client_id: activeClient.id,
      name: tplName.trim(),
      schema_type: tplSchema.trim() || "Article",
      fields_schema: fields,
      prompt_instructions: tplPrompt.trim(),
    });
    setTplName("");
    setTplPrompt("");
    await loadAll();
  };

  const handleCreateConnector = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClient || !connName.trim()) return;
    const credentials: Record<string, string> = {};
    if (connType === "wordpress") {
      if (connUser) credentials.username = connUser;
      if (connSecret) credentials.application_password = connSecret;
    } else if (connType === "webhook" && connSecret) {
      credentials.bearer_token = connSecret;
    }
    await api.createConnector({
      client_id: activeClient.id,
      name: connName.trim(),
      connector_type: connType,
      endpoint_url: connEndpoint.trim(),
      config: connType === "markdown_git" && connEndpoint ? { output_dir: connEndpoint.trim() } : {},
      credentials,
    });
    setConnName("");
    setConnEndpoint("");
    setConnUser("");
    setConnSecret("");
    await loadAll();
  };

  if (!activeClient) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
        <h1 className="text-xl font-bold text-slate-900">Agente Discovery & Schede</h1>
        <p className="mt-2 text-sm text-slate-600">
          Seleziona o crea un cliente per configurare fonti, template e pubblicazioni.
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
          <h1 className="text-2xl font-bold text-slate-900">Agente Discovery & Schede</h1>
          <p className="text-sm text-slate-600">
            Scopri contenuti in autonomia, genera schede SEO e pubblicale online per{" "}
            <span className="font-semibold text-slate-800">{activeClient.name}</span>.
          </p>
        </div>
        <button
          type="button"
          onClick={handleStartRun}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
        >
          <Play className="h-3.5 w-3.5" />
          Esegui Agente Ora
        </button>
      </div>

      {message && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          <CheckCircle2 className="h-4 w-4" />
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
          {(
            [
              ["queue", `Coda Editoriale (${cards.length})`],
              ["sources", `Fonti & Esecuzioni (${sources.length})`],
              ["templates", `Template (${templates.length})`],
              ["connectors", `Connettori (${connectors.length})`],
            ] as [AgentTab, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`border-b-2 pb-3 ${
                tab === key
                  ? "border-indigo-600 text-indigo-700"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
      </div>

      {/* TAB 1: Coda Editoriale & Editor */}
      {tab === "queue" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
            >
              <option value="">Tutti gli stati</option>
              <option value="draft">Bozza</option>
              <option value="in_review">In Revisione</option>
              <option value="approved">Approvata</option>
              <option value="published">Pubblicata</option>
            </select>

            {cards.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-xs text-slate-500">
                Nessuna scheda generata. Configura una fonte e avvia l&apos;agente.
              </div>
            ) : (
              cards.map((card) => (
                <div
                  key={card.id}
                  className={`rounded-xl border p-3.5 ${
                    card.id === selectedCardId
                      ? "border-indigo-400 bg-indigo-50/40"
                      : "border-slate-200 bg-white"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => setSelectedCardId(card.id)}
                      className="flex-1 text-left"
                    >
                      <span
                        className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          STATUS_BADGE[card.status]
                        }`}
                      >
                        {card.status}
                      </span>
                      <p className="mt-1 line-clamp-2 text-xs font-semibold text-slate-900">
                        {card.title}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-400">/{card.slug}</p>
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.deleteCard(card.id);
                        await loadAll();
                      }}
                      className="text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          {selectedCard && (
            <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      STATUS_BADGE[selectedCard.status]
                    }`}
                  >
                    {selectedCard.status}
                  </span>
                  <span className="text-xs text-slate-500">
                    Rilevanza: {Math.round(selectedCard.relevance_score * 100)}%
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setShowPreview((p) => !p)}
                    className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700"
                  >
                    {showPreview ? "Solo Editor" : "Anteprima Live"}
                  </button>
                  <button
                    type="button"
                    onClick={() => api.downloadCardMarkdown(selectedCard.id, selectedCard.slug)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700"
                  >
                    <Download className="h-3.5 w-3.5" />
                    .md
                  </button>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600">Titolo</label>
                  <input
                    type="text"
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600">Slug SEO</label>
                  <input
                    type="text"
                    value={editSlug}
                    onChange={(e) => setEditSlug(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600">
                    Meta Title
                  </label>
                  <input
                    type="text"
                    value={editMetaTitle}
                    onChange={(e) => setEditMetaTitle(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600">
                    Meta Description
                  </label>
                  <input
                    type="text"
                    value={editMetaDesc}
                    onChange={(e) => setEditMetaDesc(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                </div>
              </div>

              <div className={`grid gap-4 ${showPreview ? "md:grid-cols-2" : ""}`}>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600">
                    Corpo Markdown
                  </label>
                  <textarea
                    rows={12}
                    value={editMarkdown}
                    onChange={(e) => setEditMarkdown(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 p-3 font-mono text-xs"
                  />
                </div>
                {showPreview && (
                  <div>
                    <p className="text-[11px] font-semibold text-slate-600">Anteprima</p>
                    <div className="mt-1 h-[270px] overflow-y-auto whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-800">
                      {editMarkdown}
                    </div>
                  </div>
                )}
              </div>

              {(selectedCard.citations.length > 0 || selectedCard.internal_links.length > 0) && (
                <div className="grid gap-3 rounded-lg bg-slate-50 p-3 text-xs sm:grid-cols-2">
                  <div>
                    <p className="font-semibold text-slate-700">Fonti Citate</p>
                    <ul className="mt-1 space-y-1">
                      {selectedCard.citations.map((cit, i) => (
                        <li key={i} className="truncate text-indigo-700">
                          {cit.url || cit.title}
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <p className="font-semibold text-slate-700">Link Interni Suggeriti (Spider)</p>
                    <ul className="mt-1 space-y-1">
                      {selectedCard.internal_links.map((lnk, i) => (
                        <li key={i} className="truncate text-slate-600">
                          {lnk.anchor} ({lnk.url})
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => handleSaveCard()}
                    className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Salva Bozza
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSaveCard("in_review")}
                    className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-800"
                  >
                    Invia in Revisione
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSaveCard("approved")}
                    className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-800"
                  >
                    Approva
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <select
                    value={selectedConnectorId}
                    onChange={(e) => setSelectedConnectorId(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  >
                    {connectors.length === 0 ? (
                      <option value="">Nessun connettore</option>
                    ) : (
                      connectors.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name} ({c.connector_type})
                        </option>
                      ))
                    )}
                  </select>
                  <button
                    type="button"
                    disabled={!selectedConnectorId}
                    onClick={handlePublishCard}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                  >
                    <Send className="h-3.5 w-3.5" />
                    Pubblica
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: Fonti & Esecuzioni */}
      {tab === "sources" && (
        <div className="space-y-6">
          <form
            onSubmit={handleCreateSource}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5"
          >
            <h2 className="text-sm font-semibold text-slate-900">Nuova Fonte di Discovery</h2>
            <div className="grid gap-3 md:grid-cols-4">
              <input
                type="text"
                required
                placeholder="Nome fonte"
                value={srcName}
                onChange={(e) => setSrcName(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <select
                value={srcType}
                onChange={(e) => setSrcType(e.target.value as DiscoverySource["source_type"])}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
              >
                <option value="rss">Feed RSS / Atom</option>
                <option value="sitemap">Sitemap XML</option>
                <option value="web_search">Ricerca Web (SearXNG)</option>
                <option value="spider_gap">Segnali Keyword Gap (Spider)</option>
                <option value="gsc_opportunities">Opportunità GSC</option>
              </select>
              <input
                type="text"
                placeholder="URL feed / sitemap / query"
                value={srcUrl}
                onChange={(e) => setSrcUrl(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <div className="flex items-center justify-between gap-2">
                <label className="inline-flex items-center gap-1.5 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={srcAutoPublish}
                    onChange={(e) => setSrcAutoPublish(e.target.checked)}
                  />
                  Auto-approve
                </label>
                <button
                  type="submit"
                  className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Aggiungi
                </button>
              </div>
            </div>
          </form>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900">Fonti Attive</h3>
              {sources.map((src) => (
                <div
                  key={src.id}
                  className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs"
                >
                  <div className="truncate">
                    <p className="font-semibold text-slate-800">
                      {src.name}{" "}
                      <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] text-indigo-700">
                        {src.source_type}
                      </span>
                    </p>
                    {src.url_or_query && (
                      <p className="truncate text-[11px] text-slate-500">{src.url_or_query}</p>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deleteSource(src.id);
                      await loadAll();
                    }}
                    className="ml-2 text-slate-400 hover:text-rose-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>

            <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                  <Bot className="h-4 w-4 text-indigo-600" />
                  Esecuzioni Agente ({runs.length})
                </h3>
                <div className="flex gap-2">
                  <select
                    value={runSourceId}
                    onChange={(e) => setRunSourceId(e.target.value)}
                    className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                  >
                    <option value="">Tutte le fonti</option>
                    {sources.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                  <select
                    value={runTemplateId}
                    onChange={(e) => setRunTemplateId(e.target.value)}
                    className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                  >
                    <option value="">Template default</option>
                    {templates.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {runs.slice(0, 5).map((run) => (
                <div key={run.id} className="rounded-lg border border-slate-200 p-3 text-xs">
                  <div className="flex items-center justify-between font-semibold">
                    <span>
                      {run.status.toUpperCase()} · {run.current_step}
                    </span>
                    <span className="text-slate-500">
                      {run.cards_created} schede · {run.tokens_used} tok (${run.estimated_cost_usd})
                    </span>
                  </div>
                  <div className="mt-2 max-h-28 overflow-y-auto space-y-1 font-mono text-[11px] text-slate-600">
                    {run.logs.map((l, i) => (
                      <div key={i}>
                        [{l.step}] {l.message}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: Template Schede */}
      {tab === "templates" && (
        <div className="space-y-5">
          <form
            onSubmit={handleCreateTemplate}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5"
          >
            <h2 className="text-sm font-semibold text-slate-900">Nuovo Template Scheda</h2>
            <div className="grid gap-3 sm:grid-cols-3">
              <input
                type="text"
                required
                placeholder="Nome template (es. Scheda Locale)"
                value={tplName}
                onChange={(e) => setTplName(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <input
                type="text"
                placeholder="Schema.org (es. Article, Product, Event)"
                value={tplSchema}
                onChange={(e) => setTplSchema(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <input
                type="text"
                placeholder="Campi (separati da virgola)"
                value={tplFields}
                onChange={(e) => setTplFields(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <textarea
              rows={2}
              placeholder="Istruzioni di stile/prompt per l'agente..."
              value={tplPrompt}
              onChange={(e) => setTplPrompt(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
            >
              <Plus className="h-3.5 w-3.5" />
              Salva Template
            </button>
          </form>

          <div className="grid gap-3 sm:grid-cols-2">
            {templates.map((tpl) => (
              <div
                key={tpl.id}
                className="flex items-start justify-between rounded-xl border border-slate-200 bg-white p-4 text-xs"
              >
                <div>
                  <p className="font-semibold text-slate-900">
                    {tpl.name}{" "}
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px]">
                      {tpl.schema_type}
                    </span>
                  </p>
                  <p className="mt-1 text-slate-500">{tpl.prompt_instructions || "—"}</p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteTemplate(tpl.id);
                    await loadAll();
                  }}
                  className="text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: Connettori di Pubblicazione */}
      {tab === "connectors" && (
        <div className="space-y-5">
          <form
            onSubmit={handleCreateConnector}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5"
          >
            <h2 className="text-sm font-semibold text-slate-900">
              Nuovo Connettore di Pubblicazione
            </h2>
            <div className="grid gap-3 sm:grid-cols-4">
              <input
                type="text"
                required
                placeholder="Nome connettore"
                value={connName}
                onChange={(e) => setConnName(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <select
                value={connType}
                onChange={(e) =>
                  setConnType(e.target.value as PublishConnector["connector_type"])
                }
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
              >
                <option value="wordpress">WordPress REST API</option>
                <option value="webhook">Webhook Generico</option>
                <option value="markdown_git">Export Markdown / Git</option>
              </select>
              <input
                type="text"
                placeholder={
                  connType === "markdown_git" ? "Directory output (opz.)" : "URL endpoint"
                }
                value={connEndpoint}
                onChange={(e) => setConnEndpoint(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <input
                type="password"
                placeholder={
                  connType === "wordpress" ? "Application Password" : "Bearer Token (opz.)"
                }
                value={connSecret}
                onChange={(e) => setConnSecret(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            {connType === "wordpress" && (
              <input
                type="text"
                placeholder="Username WordPress"
                value={connUser}
                onChange={(e) => setConnUser(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            )}
            <button
              type="submit"
              className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
            >
              <Plus className="h-3.5 w-3.5" />
              Aggiungi Connettore
            </button>
          </form>

          <div className="grid gap-3 sm:grid-cols-2">
            {connectors.map((c) => (
              <div
                key={c.id}
                className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-4 text-xs"
              >
                <div>
                  <p className="font-semibold text-slate-900">
                    {c.name}{" "}
                    <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] text-indigo-700">
                      {c.connector_type}
                    </span>
                  </p>
                  <p className="mt-1 truncate text-slate-500">{c.endpoint_url || "Export locale"}</p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteConnector(c.id);
                    await loadAll();
                  }}
                  className="text-slate-400 hover:text-rose-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
