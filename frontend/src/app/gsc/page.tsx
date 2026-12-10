"use client";

import { ModulePlaceholder } from "@/components/ModulePlaceholder";

export default function GscPage() {
  return (
    <ModulePlaceholder
      title="Google Search Console"
      phase="Fase 3"
      description="Sincronizzazione automatica giornaliera dei dati GSC su PostgreSQL con vista Opportunità e rilevamento Problemi."
      features={[
        "Connessione OAuth 2.0 multi-proprietà (sc-domain e URL-prefix)",
        "KPI con delta WoW/MoM e grafici trend temporali",
        "Opportunità striking-distance (posizioni 4–20) e CTR anomalo",
        "Rilevamento cali improvvisi di traffico e deindicizzazioni",
      ]}
    />
  );
}
