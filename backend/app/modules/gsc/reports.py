import json
import uuid
from datetime import UTC, date, datetime, timedelta

import httpx
from fpdf import FPDF
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client import Client
from app.models.gsc import WeeklyReport
from app.modules.gsc.analytics import (
    _compute_kpi_block,
    detect_opportunities,
    detect_problems,
    load_client_metrics,
)
from app.modules.llm.client import LLMClient, LLMConfigurationError
from app.modules.monitoring.pagespeed import get_latest_pagespeed_summary


def _pdf_safe(text: str) -> str:
    """Normalize text for built-in latin-1 PDF fonts without raising encoding errors."""
    replacements = {
        "—": "-",
        "–": "-",
        "•": "*",
        "“": '"',
        "”": '"',
        "’": "'",
        "‘": "'",
        "…": "...",
    }
    cleaned = text
    for src, dst in replacements.items():
        cleaned = cleaned.replace(src, dst)
    return cleaned.encode("latin-1", "replace").decode("latin-1")


def _deterministic_summary(
    client_name: str,
    period_start: date,
    period_end: date,
    wow: dict,
    opportunities: list[dict],
    problems: list[dict],
) -> tuple[str, list[str]]:
    cur = wow["current"]
    deltas = wow["deltas"]
    clicks_pct = deltas["clicks_pct"]
    clicks_txt = f"{clicks_pct:+.1f}%" if clicks_pct is not None else "n/d"

    summary = (
        f"Report settimanale per {client_name} ({period_start} -> {period_end}): "
        f"{cur['clicks']} click ({clicks_txt} WoW), {cur['impressions']} impressioni, "
        f"CTR medio {cur['ctr'] * 100:.2f}% e posizione media {cur['position']:.1f}. "
        f"Individuate {len(opportunities)} opportunità e {len(problems)} criticità."
    )

    actions: list[str] = []
    for prob in problems[:3]:
        actions.append(f"[Priorità Alta] {prob['entity']}: {prob['message']}")
    for opp in opportunities[:3]:
        actions.append(f"[Opportunità] {opp['query']}: {opp['recommendation']}")
    if not actions:
        actions.append("Monitorare l'indicizzazione e mantenere la cadenza editoriale settimanale.")
    return summary, actions


def _build_markdown(
    client_name: str,
    period_start: date,
    period_end: date,
    summary_data: dict,
    opportunities: list[dict],
    problems: list[dict],
    ai_summary: str,
    actions: list[str],
) -> str:
    wow = summary_data["wow"]
    cur = wow["current"]
    prev = wow["previous"]
    deltas = wow["deltas"]
    yoy = summary_data.get("yoy")

    lines = [
        f"# Report Settimanale SEO — {client_name}",
        f"**Periodo**: {period_start.isoformat()} -> {period_end.isoformat()}",
        "",
        "## Sintesi Esecutiva",
        ai_summary,
        "",
        "## KPI Settimanali (7gg vs 7gg precedenti)",
        f"- **Click**: {cur['clicks']} (prec: {prev['clicks']}, delta: {deltas['clicks_pct']}%)",
        f"- **Impressioni**: {cur['impressions']} "
        f"(prec: {prev['impressions']}, delta: {deltas['impressions_pct']}%)",
        f"- **CTR Medio**: {cur['ctr'] * 100:.2f}% (prec: {prev['ctr'] * 100:.2f}%)",
        f"- **Posizione Media**: {cur['position']:.1f} (prec: {prev['position']:.1f})",
    ]
    if yoy:
        lines.extend(
            [
                "",
                "## Confronto Anno su Anno (YoY)",
                f"- **Click YoY**: {yoy['current']['clicks']} vs "
                f"{yoy['previous']['clicks']} ({yoy['deltas']['clicks_pct']}%)",
                f"- **Impressioni YoY**: {yoy['current']['impressions']} vs "
                f"{yoy['previous']['impressions']} ({yoy['deltas']['impressions_pct']}%)",
            ]
        )

    cwv = summary_data.get("cwv")
    if cwv:
        lines.extend(
            [
                "",
                "## Core Web Vitals (Ultimo Snapshot)",
                (
                    f"- **Performance**: {cwv['performance_score']}/100 | "
                    f"**SEO**: {cwv['seo_score']}/100"
                ),
                (
                    f"- **LCP**: {cwv['lcp_ms']} ms | "
                    f"**INP**: {cwv['inp_ms']} ms | **CLS**: {cwv['cls']}"
                ),
            ]
        )

    lines.extend(["", "## Problemi Rilevati"])
    if problems:
        for p in problems[:10]:
            lines.append(f"- **[{p['severity'].upper()}]** `{p['entity']}` — {p['message']}")
    else:
        lines.append("- Nessuna anomalia critica rilevata in questa settimana.")

    lines.extend(["", "## Opportunità di Crescita"])
    if opportunities:
        for o in opportunities[:10]:
            lines.append(
                f"- **`{o['query']}`** (pos {o['position']:.1f}, "
                f"{o['impressions']} impr) — {o['recommendation']}"
            )
    else:
        lines.append("- Nessuna nuova opportunità rilevata con i dati attuali.")

    lines.extend(["", "## Azioni Prioritarie"])
    for idx, act in enumerate(actions, 1):
        lines.append(f"{idx}. {act}")

    return "\n".join(lines)


async def generate_weekly_report(
    db: AsyncSession,
    client_obj: Client,
    end_date: date | None = None,
    use_ai: bool = True,
    transport: httpx.AsyncBaseTransport | None = None,
) -> WeeklyReport:
    """Generate and persist a 7d vs 7d (+ YoY) weekly GSC report for a client."""
    period_end = end_date or (datetime.now(UTC).date() - timedelta(days=1))
    period_start = period_end - timedelta(days=6)
    previous_end = period_start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=6)

    cur_rows = await load_client_metrics(db, client_obj.id, period_start, period_end)
    prev_rows = await load_client_metrics(db, client_obj.id, previous_start, previous_end)

    yoy_end = period_end - timedelta(days=364)
    yoy_start = period_start - timedelta(days=364)
    yoy_rows = await load_client_metrics(db, client_obj.id, yoy_start, yoy_end)

    wow = _compute_kpi_block(cur_rows, prev_rows)
    yoy = _compute_kpi_block(cur_rows, yoy_rows) if yoy_rows else None
    cwv = await get_latest_pagespeed_summary(db, client_obj.id)
    summary_data = {"wow": wow, "yoy": yoy, "cwv": cwv}

    opportunities = detect_opportunities(cur_rows, min_impressions=20)
    problems = detect_problems(cur_rows, prev_rows)

    ai_summary, actions = _deterministic_summary(
        client_obj.name, period_start, period_end, wow, opportunities, problems
    )

    if use_ai:
        try:
            llm = await LLMClient.from_db(db, transport=transport)
            prompt = (
                f"Analizza questi dati SEO settimanali per il cliente '{client_obj.name}' "
                f"({period_start} -> {period_end}). Rispondi SOLO in JSON valido con chiavi "
                '`"summary"` (max 3 frasi) e `"actions"` (array di 3-5 azioni concrete).\n'
                f"KPI WoW: {json.dumps(wow)}\n"
                f"Problemi top: {json.dumps(problems[:5])}\n"
                f"Opportunità top: {json.dumps(opportunities[:5])}"
            )
            llm_resp = await llm.generate(
                prompt=prompt,
                system_prompt="Sei un consulente SEO senior. Rispondi in JSON valido.",
                max_tokens=700,
            )
            parsed = json.loads(
                llm_resp.text.strip().removeprefix("```json").removesuffix("```").strip()
            )
            if isinstance(parsed.get("summary"), str) and parsed["summary"].strip():
                ai_summary = parsed["summary"].strip()
            if isinstance(parsed.get("actions"), list) and parsed["actions"]:
                actions = [str(a) for a in parsed["actions"][:6]]
        except (LLMConfigurationError, json.JSONDecodeError, httpx.HTTPError, ValueError):
            pass

    markdown_body = _build_markdown(
        client_obj.name,
        period_start,
        period_end,
        summary_data,
        opportunities,
        problems,
        ai_summary,
        actions,
    )

    report = WeeklyReport(
        client_id=client_obj.id,
        period_start=period_start,
        period_end=period_end,
        previous_start=previous_start,
        previous_end=previous_end,
        summary_data=summary_data,
        opportunities=opportunities,
        problems=problems,
        ai_executive_summary=ai_summary,
        action_items=actions,
        markdown_body=markdown_body,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return report


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = (hex_color or "").strip().lstrip("#")
    if len(cleaned) == 6:
        try:
            return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
        except ValueError:
            pass
    return (79, 70, 229)


def render_report_pdf(
    report: WeeklyReport,
    client_name: str = "SEO Client",
    brand_name: str = "SEO Dashboard",
    brand_primary_color: str = "#4f46e5",
) -> bytes:
    """Render a WeeklyReport into a white-labeled PDF document using fpdf2."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    def write_heading(title: str) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(pdf.epw, 8, _pdf_safe(title), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)

    def write_para(text: str, height: float = 5.5) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, height, _pdf_safe(text), new_x="LMARGIN", new_y="NEXT")

    r, g, b = _hex_to_rgb(brand_primary_color)
    pdf.set_fill_color(r, g, b)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(
        pdf.epw,
        11,
        _pdf_safe(f"  {brand_name} | Report Settimanale - {client_name}"),
        fill=True,
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_text_color(15, 23, 42)
    pdf.ln(2)

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        pdf.epw,
        7,
        _pdf_safe(f"Periodo: {report.period_start.isoformat()} -> {report.period_end.isoformat()}"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(3)

    write_heading("Sintesi Esecutiva")
    write_para(report.ai_executive_summary, height=6)
    pdf.ln(3)

    wow = (report.summary_data or {}).get("wow", {})
    cur = wow.get("current", {})
    deltas = wow.get("deltas", {})

    write_heading("KPI Settimanali (WoW)")
    write_para(
        f"Click: {cur.get('clicks', 0)} ({deltas.get('clicks_pct')}% WoW) | "
        f"Impressioni: {cur.get('impressions', 0)} ({deltas.get('impressions_pct')}% WoW) | "
        f"CTR: {cur.get('ctr', 0) * 100:.2f}% | Posizione: {cur.get('position', 0):.1f}",
        height=6,
    )
    pdf.ln(3)

    write_heading("Problemi Rilevati")
    if report.problems:
        for prob in report.problems[:10]:
            sev = str(prob.get("severity", "warning")).upper()
            entity = prob.get("entity") or prob.get("type") or "-"
            msg = prob.get("message", "")
            write_para(f"* [{sev}] {entity}: {msg}")
    else:
        write_para("Nessun problema rilevato.")
    pdf.ln(3)

    write_heading("Opportunita")
    if report.opportunities:
        for opp in report.opportunities[:10]:
            query = opp.get("query", "-")
            pos = float(opp.get("position", 0.0) or 0.0)
            impr = opp.get("impressions", 0)
            rec = opp.get("recommendation") or opp.get("message") or ""
            write_para(f"* {query} (pos {pos:.1f}, {impr} impr): {rec}")
    else:
        write_para("Nessuna opportunita rilevata.")
    pdf.ln(3)

    write_heading("Azioni Prioritarie")
    for idx, act in enumerate(report.action_items, 1):
        write_para(f"{idx}. {act}")

    return bytes(pdf.output())


async def get_report_or_none(db: AsyncSession, report_id: uuid.UUID) -> WeeklyReport | None:
    return await db.get(WeeklyReport, report_id)
