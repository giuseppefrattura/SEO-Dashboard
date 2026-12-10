"use client";

import React, { useState } from "react";
import { Globe, Plus, Trash2 } from "lucide-react";
import { api, Client } from "@/lib/api";
import { useClients } from "@/components/ClientContext";

export default function ClientsPage() {
  const { clients, activeClientId, setActiveClientId, refreshClients, loading } = useClients();
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [siteInputs, setSiteInputs] = useState<Record<string, { domain: string; gsc: string }>>(
    {}
  );
  const [compInputs, setCompInputs] = useState<Record<string, string>>({});

  const handleCreateClient = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSaving(true);
    try {
      const created = await api.createClient({
        name,
        notes: notes.trim() || undefined,
      });
      setName("");
      setNotes("");
      await refreshClients();
      setActiveClientId(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore creazione cliente");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteClient = async (clientId: string) => {
    setError(null);
    try {
      await api.deleteClient(clientId);
      await refreshClients();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore eliminazione cliente");
    }
  };

  const handleAddSite = async (client: Client) => {
    const input = siteInputs[client.id] || { domain: "", gsc: "" };
    if (!input.domain.trim()) return;
    setError(null);
    try {
      await api.addSite(client.id, {
        domain: input.domain.trim(),
        gsc_property: input.gsc.trim() || undefined,
      });
      setSiteInputs((prev) => ({ ...prev, [client.id]: { domain: "", gsc: "" } }));
      await refreshClients();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore aggiunta sito");
    }
  };

  const handleDeleteSite = async (clientId: string, siteId: string) => {
    try {
      await api.deleteSite(clientId, siteId);
      await refreshClients();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore rimozione sito");
    }
  };

  const handleAddCompetitor = async (clientId: string) => {
    const domain = (compInputs[clientId] || "").trim();
    if (!domain) return;
    setError(null);
    try {
      await api.addCompetitor(clientId, { domain });
      setCompInputs((prev) => ({ ...prev, [clientId]: "" }));
      await refreshClients();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore aggiunta competitor");
    }
  };

  const handleDeleteCompetitor = async (clientId: string, competitorId: string) => {
    try {
      await api.deleteCompetitor(clientId, competitorId);
      await refreshClients();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore rimozione competitor");
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Clienti & Siti</h1>
        <p className="text-sm text-slate-600">
          Organizza i progetti SEO con i rispettivi domini target, proprietà Search Console e
          competitor.
        </p>
      </div>

      <form
        onSubmit={handleCreateClient}
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <h2 className="text-sm font-semibold text-slate-900">Nuovo Cliente / Progetto</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <input
            type="text"
            required
            placeholder="Nome cliente (es. Rossi Srl)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <input
            type="text"
            placeholder="Note opzionali"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Plus className="h-4 w-4" />
            {saving ? "Salvataggio..." : "Crea Cliente"}
          </button>
        </div>
        {error && (
          <p className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</p>
        )}
      </form>

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Caricamento clienti...
        </div>
      ) : clients.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
          Nessun cliente presente. Crea il primo progetto utilizzando il modulo qui sopra.
        </div>
      ) : (
        <div className="space-y-4">
          {clients.map((client) => {
            const siteInput = siteInputs[client.id] || { domain: "", gsc: "" };
            const compInput = compInputs[client.id] || "";
            const isActive = client.id === activeClientId;

            return (
              <div
                key={client.id}
                className={`rounded-xl border bg-white p-5 shadow-sm ${
                  isActive ? "border-indigo-400 ring-1 ring-indigo-200" : "border-slate-200"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-lg font-semibold text-slate-900">{client.name}</h3>
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                        {client.slug}
                      </span>
                      {isActive && (
                        <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
                          Attivo
                        </span>
                      )}
                    </div>
                    {client.notes && <p className="mt-1 text-xs text-slate-500">{client.notes}</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    {!isActive && (
                      <button
                        type="button"
                        onClick={() => setActiveClientId(client.id)}
                        className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Seleziona
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleDeleteClient(client.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Elimina
                    </button>
                  </div>
                </div>

                <div className="mt-4 grid gap-6 md:grid-cols-2">
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Siti Target ({client.sites.length})
                    </h4>
                    <ul className="mt-2 space-y-2">
                      {client.sites.map((site) => (
                        <li
                          key={site.id}
                          className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-sm"
                        >
                          <div className="flex items-center gap-2 overflow-hidden">
                            <Globe className="h-4 w-4 shrink-0 text-indigo-500" />
                            <div className="truncate">
                              <p className="truncate font-medium text-slate-800">{site.domain}</p>
                              {site.gsc_property && (
                                <p className="truncate text-xs text-slate-500">
                                  GSC: {site.gsc_property}
                                </p>
                              )}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleDeleteSite(client.id, site.id)}
                            className="ml-2 text-slate-400 hover:text-rose-600"
                            aria-label="Rimuovi sito"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </li>
                      ))}
                    </ul>
                    <div className="mt-3 flex gap-2">
                      <input
                        type="text"
                        placeholder="https://esempio.it"
                        value={siteInput.domain}
                        onChange={(e) =>
                          setSiteInputs((prev) => ({
                            ...prev,
                            [client.id]: { ...siteInput, domain: e.target.value },
                          }))
                        }
                        className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
                      />
                      <input
                        type="text"
                        placeholder="sc-domain:esempio.it (opz.)"
                        value={siteInput.gsc}
                        onChange={(e) =>
                          setSiteInputs((prev) => ({
                            ...prev,
                            [client.id]: { ...siteInput, gsc: e.target.value },
                          }))
                        }
                        className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => handleAddSite(client)}
                        className="shrink-0 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                      >
                        Aggiungi
                      </button>
                    </div>
                  </div>

                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Competitor ({client.competitors.length})
                    </h4>
                    <ul className="mt-2 space-y-2">
                      {client.competitors.map((comp) => (
                        <li
                          key={comp.id}
                          className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-sm"
                        >
                          <span className="truncate font-medium text-slate-800">{comp.domain}</span>
                          <button
                            type="button"
                            onClick={() => handleDeleteCompetitor(client.id, comp.id)}
                            className="ml-2 text-slate-400 hover:text-rose-600"
                            aria-label="Rimuovi competitor"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </li>
                      ))}
                    </ul>
                    <div className="mt-3 flex gap-2">
                      <input
                        type="text"
                        placeholder="https://competitor.it"
                        value={compInput}
                        onChange={(e) =>
                          setCompInputs((prev) => ({ ...prev, [client.id]: e.target.value }))
                        }
                        className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => handleAddCompetitor(client.id)}
                        className="shrink-0 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                      >
                        Aggiungi
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
