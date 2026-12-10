"use client";

import Link from "next/link";
import { useClients } from "@/components/ClientContext";

interface ModulePlaceholderProps {
  title: string;
  phase: string;
  description: string;
  features: string[];
}

export function ModulePlaceholder({
  title,
  phase,
  description,
  features,
}: ModulePlaceholderProps) {
  const { activeClient } = useClients();

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-3 inline-flex items-center rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-700">
          {phase} — In roadmap
        </div>
        <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
        <p className="mt-2 text-sm text-slate-600">{description}</p>

        <div className="mt-5 rounded-lg bg-slate-50 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Cliente selezionato
          </p>
          <p className="mt-1 text-sm font-medium text-slate-800">
            {activeClient ? (
              <>
                {activeClient.name} — {activeClient.sites.length} siti,{" "}
                {activeClient.competitors.length} competitor
              </>
            ) : (
              <>
                Nessun cliente selezionato.{" "}
                <Link href="/clients" className="text-indigo-600 underline">
                  Crea il primo cliente
                </Link>
              </>
            )}
          </p>
        </div>

        <div className="mt-6">
          <h2 className="text-sm font-semibold text-slate-800">Funzionalità pianificate:</h2>
          <ul className="mt-2 list-inside list-disc space-y-1.5 text-sm text-slate-600">
            {features.map((feat) => (
              <li key={feat}>{feat}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
