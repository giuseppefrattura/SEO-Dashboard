"use client";

import { ModulePlaceholder } from "@/components/ModulePlaceholder";

export default function AgentPage() {
  return (
    <ModulePlaceholder
      title="Agente Discovery & Schede"
      phase="Fase 4"
      description="Agente autonomo per scoprire nuovi contenuti da fonti configurate e generare schede ottimizzate pronte per la pubblicazione online."
      features={[
        "Monitoraggio feed RSS, sitemap, ricerche web e segnali da Keyword Gap / GSC",
        "Pipeline osservabile Discover → Research → Drafting con template personalizzabili",
        "Coda editoriale con editor Markdown, anteprima live e citazione fonti",
        "Pubblicazione diretta su WordPress REST API, Webhook generico o Markdown/Git",
      ]}
    />
  );
}
