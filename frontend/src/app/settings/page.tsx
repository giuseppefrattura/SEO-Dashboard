"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Save } from "lucide-react";
import { api, SettingItem } from "@/lib/api";

const CATEGORY_LABELS: Record<string, string> = {
  llm: "Provider AI & LLM",
  google_oauth: "Google Search Console (OAuth 2.0)",
  notifications: "Canali di Notifica & Report",
};

export default function SettingsPage() {
  const [items, setItems] = useState<SettingItem[]>([]);
  const [formValues, setFormValues] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSettings = async () => {
    setLoading(true);
    try {
      const data = await api.listSettings();
      setItems(data.items);
      const initial: Record<string, string> = {};
      for (const item of data.items) {
        initial[item.key] = item.value;
      }
      setFormValues(initial);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore caricamento impostazioni");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSettings();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const data = await api.updateSettings(formValues);
      setItems(data.items);
      const updated: Record<string, string> = {};
      for (const item of data.items) {
        updated[item.key] = item.value;
      }
      setFormValues(updated);
      setMessage("Impostazioni salvate e credenziali cifrate su database.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Errore salvataggio impostazioni");
    } finally {
      setSaving(false);
    }
  };

  const categories = ["llm", "google_oauth", "notifications"];

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Impostazioni</h1>
        <p className="text-sm text-slate-600">
          Configura provider LLM (cloud o Ollama locale), credenziali Google OAuth e canali di
          notifica. I segreti vengono cifrati prima di essere salvati su PostgreSQL.
        </p>
      </div>

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Caricamento configurazione...
        </div>
      ) : (
        <form onSubmit={handleSave} className="space-y-6">
          {categories.map((category) => {
            const catItems = items.filter((item) => item.category === category);
            return (
              <section
                key={category}
                className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
              >
                <h2 className="border-b border-slate-100 pb-3 text-base font-semibold text-slate-900">
                  {CATEGORY_LABELS[category] || category}
                </h2>
                <div className="mt-4 grid gap-4 sm:grid-cols-2">
                  {catItems.map((item) => (
                    <div key={item.key} className="space-y-1">
                      <div className="flex items-center justify-between">
                        <label
                          htmlFor={item.key}
                          className="text-xs font-semibold text-slate-700"
                        >
                          {item.label}
                        </label>
                        {item.is_secret && item.has_value && (
                          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700">
                            <KeyRound className="h-3 w-3" />
                            Configurata
                          </span>
                        )}
                      </div>
                      <input
                        id={item.key}
                        type={item.is_secret ? "password" : "text"}
                        value={formValues[item.key] ?? ""}
                        onChange={(e) =>
                          setFormValues((prev) => ({ ...prev, [item.key]: e.target.value }))
                        }
                        placeholder={
                          item.is_secret ? "Inserisci nuovo valore per aggiornare" : ""
                        }
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                      />
                      <p className="text-[11px] text-slate-500">{item.description}</p>
                    </div>
                  ))}
                </div>
              </section>
            );
          })}

          {message && (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
              <CheckCircle2 className="h-4 w-4" />
              {message}
            </div>
          )}

          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700">
              {error}
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Save className="h-4 w-4" />
              {saving ? "Salvataggio..." : "Salva Impostazioni"}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
