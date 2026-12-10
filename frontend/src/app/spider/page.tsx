"use client";

import { ModulePlaceholder } from "@/components/ModulePlaceholder";

export default function SpiderPage() {
  return (
    <ModulePlaceholder
      title="SEO Spider"
      phase="Fase 2"
      description="Motore di crawling asincrono per l'analisi tecnica dei siti, individuazione di contenuti duplicati e analisi Keyword Gap contro i competitor."
      features={[
        "Audit tecnico completo (status code, redirect, canonical, meta, H1–H6, link rotti, pagine orfane, JSON-LD)",
        "Rilevamento duplicati esatti (SHA-256) e quasi-duplicati (SimHash / MinHash)",
        "Estrazione keyword e matrice Keyword Gap rispetto ai competitor configurati",
        "Avanzamento live via SSE ed export CSV / JSON",
      ]}
    />
  );
}
