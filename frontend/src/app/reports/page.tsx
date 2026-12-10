"use client";

import { ModulePlaceholder } from "@/components/ModulePlaceholder";

export default function ReportsPage() {
  return (
    <ModulePlaceholder
      title="Report Settimanali"
      phase="Fase 3"
      description="Generazione schedulata di report settimanali automatici con confronti temporali, sintesi AI e invio su Email, Telegram e Webhook."
      features={[
        "Confronto automatico ultimi 7 giorni vs 7 giorni precedenti (+ YoY)",
        "Riassunto esecutivo e azioni prioritarie generate via LLM",
        "Archivio storico dei report in dashboard ed export Markdown / PDF",
        "Invio automatico via SMTP Email, Telegram e Discord/Slack Webhook",
      ]}
    />
  );
}
