"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, Bot, Bug, FileBarChart2, LineChart, Settings, Users } from "lucide-react";
import { api } from "@/lib/api";
import { useClients } from "@/components/ClientContext";

export default function OverviewPage() {
  const { clients, activeClient } = useClients();
  const [health, setHealth] = useState<{ status: string; database: string; redis: string } | null>(
    null
  );

  useEffect(() => {
    api
      .getHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const cards = [
    {
      title: "Clienti & Siti",
      href: "/clients",
      icon: Users,
      status: "Attivo",
      description: "Gestisci clienti, domini target, proprietà GSC e competitor.",
    },
    {
      title: "SEO Spider",
      href: "/spider",
      icon: Bug,
      status: "Attivo",
      description: "Audit tecnico, contenuti duplicati e analisi Keyword Gap.",
    },
    {
      title: "Search Console & Report",
      href: "/gsc",
      icon: LineChart,
      status: "Attivo",
      description: "Monitoraggio GSC e report settimanali automatici.",
    },
    {
      title: "Agente Schede",
      href: "/agent",
      icon: Bot,
      status: "Attivo",
      description: "Discovery contenuti e creazione schede AI pronte da pubblicare.",
    },
  ];

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Overview</h1>
          <p className="text-sm text-slate-600">
            Stato della piattaforma SEO Dashboard e riepilogo del cliente selezionato.
          </p>
        </div>
        <Link
          href="/settings"
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
        >
          <Settings className="h-4 w-4" />
          Impostazioni & Chiavi API
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Clienti Configurati
          </p>
          <p className="mt-2 text-3xl font-bold text-slate-900">{clients.length}</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Cliente Attivo
          </p>
          <p className="mt-2 truncate text-lg font-semibold text-slate-900">
            {activeClient ? activeClient.name : "Nessuno"}
          </p>
          <p className="mt-0.5 text-xs text-slate-500">
            {activeClient
              ? `${activeClient.sites.length} siti · ${activeClient.competitors.length} competitor`
              : "Aggiungi un cliente dalla sezione dedicata"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Stato Sistema
            </p>
            <Activity className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-lg font-semibold text-slate-900">
            {health ? health.status.toUpperCase() : "Verifica..."}
          </p>
          <p className="mt-0.5 text-xs text-slate-500">
            {health ? `DB: ${health.database} · Redis: ${health.redis}` : "Connessione API..."}
          </p>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <Link
              key={card.href}
              href={card.href}
              className="group rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition-all hover:border-indigo-300 hover:shadow"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h2 className="text-base font-semibold text-slate-900 group-hover:text-indigo-700">
                    {card.title}
                  </h2>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                    card.status === "Attivo"
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {card.status}
                </span>
              </div>
              <p className="mt-3 text-sm text-slate-600">{card.description}</p>
            </Link>
          );
        })}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <FileBarChart2 className="h-4 w-4 text-indigo-600" />
          Prossimi passi consigliati
        </div>
        <ol className="mt-2 list-inside list-decimal space-y-1 text-sm text-slate-600">
          <li>
            Crea il primo cliente e aggiungi i suoi domini e competitor in{" "}
            <Link href="/clients" className="text-indigo-600 underline">
              Clienti & Siti
            </Link>
            .
          </li>
          <li>
            Configura provider LLM (Ollama o cloud), Google OAuth e notifiche in{" "}
            <Link href="/settings" className="text-indigo-600 underline">
              Impostazioni
            </Link>
            .
          </li>
        </ol>
      </div>
    </div>
  );
}
