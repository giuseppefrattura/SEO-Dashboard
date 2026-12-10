import contextlib
import html as html_lib
import json
import logging
import re
import uuid
from datetime import UTC, datetime

import httpx
from redis.asyncio import from_url as redis_from_url
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.models.agent import AgentRun, CardTemplate, ContentCard, DiscoverySource
from app.models.crawl import CrawledPage, CrawlJob
from app.modules.agent.discovery import DiscoveredItem, discover_from_source
from app.modules.llm.client import LLMClient, LLMConfigurationError
from app.modules.spider.parser import parse_html

logger = logging.getLogger(__name__)


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:200] or f"scheda-{uuid.uuid4().hex[:8]}"


def _markdown_to_html(md_text: str) -> str:
    """Lightweight Markdown-to-HTML converter for headings, lists, links, and paragraphs."""
    lines = md_text.splitlines()
    html_parts: list[str] = []
    in_list = False

    def close_list() -> None:
        nonlocal in_list
        if in_list:
            html_parts.append("</ul>")
            in_list = False

    def inline_fmt(txt: str) -> str:
        escaped = html_lib.escape(txt)
        escaped = re.sub(
            r"\[([^\]]+)\]\((https?://[^)]+)\)",
            r'<a href="\2" rel="noopener noreferrer">\1</a>',
            escaped,
        )
        escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
        return escaped

    for raw in lines:
        line = raw.strip()
        if not line:
            close_list()
            continue
        if line.startswith("### "):
            close_list()
            html_parts.append(f"<h3>{inline_fmt(line[4:])}</h3>")
        elif line.startswith("## "):
            close_list()
            html_parts.append(f"<h2>{inline_fmt(line[3:])}</h2>")
        elif line.startswith("# "):
            close_list()
            html_parts.append(f"<h1>{inline_fmt(line[2:])}</h1>")
        elif line.startswith(("- ", "* ")):
            if not in_list:
                html_parts.append("<ul>")
                in_list = True
            html_parts.append(f"<li>{inline_fmt(line[2:])}</li>")
        else:
            close_list()
            html_parts.append(f"<p>{inline_fmt(line)}</p>")
    close_list()
    return "\n".join(html_parts)


async def _publish_event(redis_client, run_id: str, payload: dict) -> None:
    if redis_client is None:
        return
    with contextlib.suppress(Exception):
        await redis_client.publish(f"agent:progress:{run_id}", json.dumps(payload))


async def _append_log(
    db: AsyncSession,
    redis_client,
    run: AgentRun,
    step: str,
    message: str,
) -> None:
    entry = {"ts": datetime.now(UTC).isoformat(), "step": step, "message": message}
    run.current_step = step
    run.logs = [*(run.logs or []), entry]
    await db.commit()
    await _publish_event(
        redis_client,
        str(run.id),
        {
            "status": run.status,
            "current_step": step,
            "items_discovered": run.items_discovered,
            "cards_created": run.cards_created,
            "log": entry,
        },
    )


async def _suggest_internal_links(
    db: AsyncSession,
    client_id: uuid.UUID,
    keywords: list[str],
    title: str,
) -> list[dict]:
    latest_crawl = (
        await db.execute(
            select(CrawlJob)
            .where(CrawlJob.client_id == client_id, CrawlJob.status == "completed")
            .order_by(CrawlJob.created_at.desc())
        )
    ).scalar_one_or_none()
    if latest_crawl is None:
        return []

    pages = (
        (
            await db.execute(
                select(CrawledPage)
                .where(
                    CrawledPage.crawl_id == latest_crawl.id,
                    CrawledPage.status_code < 400,
                    CrawledPage.is_noindex.is_(False),
                )
                .limit(80)
            )
        )
        .scalars()
        .all()
    )

    terms = {
        tok for tok in re.findall(r"[a-zA-ZÀ-ÿ0-9]{4,}", f"{title} {' '.join(keywords)}".lower())
    }
    scored: list[tuple[int, CrawledPage]] = []
    for page in pages:
        haystack = f"{page.url} {page.title or ''}".lower()
        overlap = sum(1 for t in terms if t in haystack)
        if overlap > 0:
            scored.append((overlap, page))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {"url": page.url, "title": page.title or page.url, "anchor": page.title or page.url}
        for _, page in scored[:3]
    ]


async def _research_item(
    item: DiscoveredItem,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    """Fetch source URL content when available and extract structured research context."""
    context_text = item.snippet
    if item.url.startswith(("http://", "https://")):
        client_kwargs: dict = {"timeout": httpx.Timeout(15.0), "follow_redirects": True}
        if transport is not None:
            client_kwargs["transport"] = transport
        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.get(item.url)
                if (
                    resp.status_code < 400
                    and "text/html" in (resp.headers.get("content-type") or "").lower()
                ):
                    parsed = parse_html(resp.text, str(resp.url))
                    if parsed.extracted_text:
                        context_text = parsed.extracted_text[:2500]
        except Exception:
            pass
    return {
        "title": item.title,
        "url": item.url,
        "context": context_text,
        "keywords": item.keywords,
    }


def _fallback_draft(
    item: DiscoveredItem,
    research: dict,
    internal_links: list[dict],
    template: CardTemplate | None,
) -> dict:
    title = item.title[:120]
    slug = _slugify(title)
    meta_title = title[:60]
    meta_desc = (research["context"] or item.snippet or title)[:155]
    schema_type = template.schema_type if template else "Article"

    lines = [
        f"# {title}",
        "",
        research["context"][:1200] or f"Approfondimento editoriale su {title}.",
        "",
        "## Punti Chiave",
        f"- Argomento individuato da `{item.source_type}` "
        f"(rilevanza {int(item.relevance_score * 100)}%).",
        "- Contenuto strutturato secondo le linee guida SEO tecniche e semantiche.",
    ]
    if internal_links:
        lines.extend(["", "## Approfondimenti Correlati"])
        for lnk in internal_links:
            lines.append(f"- [{lnk['anchor']}]({lnk['url']})")
    if item.url:
        lines.extend(["", "## Fonti", f"- [{item.title}]({item.url})"])

    structured = {}
    if template and template.fields_schema:
        for field_def in template.fields_schema:
            fname = field_def.get("name") or "summary"
            structured[fname] = research["context"][:200]

    return {
        "title": title,
        "slug": slug,
        "meta_title": meta_title,
        "meta_description": meta_desc,
        "structured_fields": structured,
        "markdown_body": "\n".join(lines),
        "tags": item.keywords or [item.source_type],
        "categories": ["SEO Content"],
        "json_ld": {
            "@context": "https://schema.org",
            "@type": schema_type,
            "headline": title,
            "description": meta_desc,
        },
    }


async def run_agent_pipeline(
    run_id: uuid.UUID,
    max_cards: int = 3,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    redis_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """Execute Discover -> Research -> Drafting pipeline for an AgentRun."""
    factory = session_factory or async_session_factory
    settings = get_settings()
    r_url = redis_url or settings.redis_url

    redis_client = None
    try:
        redis_client = redis_from_url(r_url, socket_connect_timeout=1)
        await redis_client.ping()
    except Exception:
        redis_client = None

    async with factory() as db:
        run = await db.get(AgentRun, run_id)
        if run is None:
            if redis_client:
                await redis_client.aclose()
            return

        run.status = "running"
        run.started_at = datetime.now(UTC)
        run.error_message = None
        await db.commit()

        try:
            template = await db.get(CardTemplate, run.template_id) if run.template_id else None
            if run.source_id is not None:
                src = await db.get(DiscoverySource, run.source_id)
                sources = [src] if src is not None else []
            else:
                sources = list(
                    (
                        await db.execute(
                            select(DiscoverySource).where(
                                DiscoverySource.client_id == run.client_id,
                                DiscoverySource.is_active.is_(True),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )

            if not sources:
                await _append_log(
                    db,
                    redis_client,
                    run,
                    "discover",
                    "Nessuna fonte attiva trovata per il cliente.",
                )
                run.status = "completed"
                run.finished_at = datetime.now(UTC)
                await db.commit()
                return

            await _append_log(
                db,
                redis_client,
                run,
                "discover",
                f"Avvio discovery su {len(sources)} fonti configurate.",
            )

            discovered_pairs: list[tuple[DiscoverySource, DiscoveredItem]] = []
            for src in sources:
                items = await discover_from_source(
                    db, src, max_items=max_cards, transport=transport
                )
                for item in items:
                    discovered_pairs.append((src, item))

            discovered_pairs.sort(key=lambda pair: pair[1].relevance_score, reverse=True)
            discovered_pairs = discovered_pairs[:max_cards]
            run.items_discovered = len(discovered_pairs)
            await _append_log(
                db,
                redis_client,
                run,
                "discover",
                f"Individuati {len(discovered_pairs)} nuovi contenuti rilevanti.",
            )

            llm_client = await LLMClient.from_db(db, transport=transport)

            for idx, (src, item) in enumerate(discovered_pairs, 1):
                await _append_log(
                    db,
                    redis_client,
                    run,
                    "research",
                    f"[{idx}/{len(discovered_pairs)}] Ricerca fonte: {item.title}",
                )
                research = await _research_item(item, transport=transport)
                internal_links = await _suggest_internal_links(
                    db, run.client_id, item.keywords, item.title
                )

                await _append_log(
                    db,
                    redis_client,
                    run,
                    "drafting",
                    f"[{idx}/{len(discovered_pairs)}] Generazione scheda SEO per: {item.title}",
                )
                draft = _fallback_draft(item, research, internal_links, template)

                try:
                    template_hint = (
                        f"Schema: {template.schema_type}. Campi richiesti: "
                        f"{json.dumps(template.fields_schema)}. Istruzioni: "
                        f"{template.prompt_instructions}"
                        if template
                        else "Formato articolo/scheda informativa completa in italiano."
                    )
                    prompt = (
                        f"Crea una scheda editoriale ottimizzata SEO sul tema:\n"
                        f"Titolo spunto: {item.title}\n"
                        f"Fonte: {item.url}\n"
                        f"Contesto estratto: {research['context']}\n"
                        f"Link interni suggeriti dal sito cliente: {json.dumps(internal_links)}\n"
                        f"Template: {template_hint}\n\n"
                        "Rispondi SOLO in JSON valido con le chiavi: "
                        "title, slug, meta_title, meta_description, structured_fields, "
                        "markdown_body, tags, categories, json_ld."
                    )
                    llm_resp = await llm_client.generate(
                        prompt=prompt,
                        system_prompt=(
                            "Sei un SEO content strategist. Rispondi esclusivamente in JSON valido."
                        ),
                        max_tokens=1800,
                    )
                    run.tokens_used += llm_resp.input_tokens + llm_resp.output_tokens
                    run.estimated_cost_usd = round(
                        run.estimated_cost_usd + llm_resp.estimated_cost_usd, 6
                    )
                    raw_json = (
                        llm_resp.text.strip()
                        .removeprefix("```json")
                        .removeprefix("```")
                        .removesuffix("```")
                        .strip()
                    )
                    parsed_draft = json.loads(raw_json)
                    if isinstance(parsed_draft, dict) and parsed_draft.get("title"):
                        draft.update({k: v for k, v in parsed_draft.items() if v is not None})
                except (
                    LLMConfigurationError,
                    json.JSONDecodeError,
                    httpx.HTTPError,
                    ValueError,
                ) as exc:
                    await _append_log(
                        db,
                        redis_client,
                        run,
                        "drafting",
                        f"Fallback bozza deterministica ({exc})",
                    )

                md_body = str(draft.get("markdown_body") or "")
                card_status = "approved" if src.auto_publish else "draft"
                card = ContentCard(
                    client_id=run.client_id,
                    run_id=run.id,
                    source_id=src.id,
                    template_id=template.id if template else None,
                    status=card_status,
                    source_fingerprint=item.source_fingerprint,
                    relevance_score=item.relevance_score,
                    title=str(draft["title"])[:300],
                    slug=_slugify(str(draft.get("slug") or draft["title"])),
                    meta_title=str(draft.get("meta_title") or draft["title"])[:160],
                    meta_description=str(draft.get("meta_description") or "")[:320],
                    structured_fields=(
                        draft.get("structured_fields")
                        if isinstance(draft.get("structured_fields"), dict)
                        else {}
                    ),
                    markdown_body=md_body,
                    html_body=_markdown_to_html(md_body),
                    json_ld=draft.get("json_ld") if isinstance(draft.get("json_ld"), dict) else {},
                    tags=draft.get("tags") if isinstance(draft.get("tags"), list) else [],
                    categories=(
                        draft.get("categories") if isinstance(draft.get("categories"), list) else []
                    ),
                    citations=[{"title": item.title, "url": item.url}] if item.url else [],
                    internal_links=internal_links,
                )
                db.add(card)
                run.cards_created += 1
                await db.commit()

            run.status = "completed"
            run.finished_at = datetime.now(UTC)
            await _append_log(
                db,
                redis_client,
                run,
                "completed",
                f"Pipeline completata: {run.cards_created} schede create.",
            )
        except Exception as exc:
            logger.exception("Agent run %s failed", run_id)
            run.status = "failed"
            run.error_message = str(exc)
            run.finished_at = datetime.now(UTC)
            await _append_log(db, redis_client, run, "failed", f"Errore: {exc}")
        finally:
            if redis_client:
                await redis_client.aclose()
