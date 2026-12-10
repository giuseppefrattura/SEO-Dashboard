import hashlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import ContentCard, DiscoverySource
from app.models.crawl import CrawlJob, KeywordGapAnalysis
from app.modules.gsc.analytics import detect_opportunities, load_client_metrics
from app.modules.spider.parser import normalize_url


@dataclass
class DiscoveredItem:
    title: str
    url: str
    snippet: str
    source_type: str
    source_fingerprint: str
    relevance_score: float
    keywords: list[str] = field(default_factory=list)


def compute_fingerprint(identifier: str) -> str:
    return hashlib.sha256(identifier.strip().lower().encode("utf-8")).hexdigest()


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _parse_rss_or_atom(xml_text: str, source_url: str) -> list[dict]:
    items: list[dict] = []
    root = ET.fromstring(xml_text)
    root_name = _local_tag(root.tag)

    if root_name == "rss" or root.find(".//item") is not None:
        for idx, item in enumerate(root.findall(".//item")[:20]):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = (item.findtext("description") or "").strip()
            if title or link:
                items.append(
                    {
                        "title": title or link,
                        "url": normalize_url(link, source_url) or link or source_url,
                        "snippet": desc[:600],
                        "score": round(max(0.5, 0.95 - idx * 0.03), 3),
                    }
                )
        return items

    for idx, entry in enumerate(root.iter()):
        if _local_tag(entry.tag) != "entry":
            continue
        title = ""
        link = ""
        summary = ""
        for child in entry:
            cname = _local_tag(child.tag)
            if cname == "title" and child.text:
                title = child.text.strip()
            elif cname == "link":
                href = child.attrib.get("href") or (child.text or "").strip()
                if href and not link:
                    link = href
            elif cname in ("summary", "content") and child.text:
                summary = child.text.strip()
        if title or link:
            items.append(
                {
                    "title": title or link,
                    "url": normalize_url(link, source_url) or link or source_url,
                    "snippet": summary[:600],
                    "score": round(max(0.5, 0.95 - idx * 0.03), 3),
                }
            )
        if len(items) >= 20:
            break
    return items


async def discover_from_source(
    db: AsyncSession,
    source: DiscoverySource,
    max_items: int = 5,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[DiscoveredItem]:
    """Scan a DiscoverySource, deduplicate against existing ContentCards, and score items."""
    existing_fps = set(
        (
            await db.execute(
                select(ContentCard.source_fingerprint).where(
                    ContentCard.client_id == source.client_id
                )
            )
        )
        .scalars()
        .all()
    )

    client_kwargs: dict = {"timeout": httpx.Timeout(25.0)}
    if transport is not None:
        client_kwargs["transport"] = transport

    candidates: list[DiscoveredItem] = []

    if source.source_type == "rss":
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.get(source.url_or_query)
            resp.raise_for_status()
            parsed_items = _parse_rss_or_atom(resp.text, source.url_or_query)
        for item in parsed_items:
            fp = compute_fingerprint(item["url"] or item["title"])
            if fp in existing_fps:
                continue
            candidates.append(
                DiscoveredItem(
                    title=item["title"],
                    url=item["url"],
                    snippet=item["snippet"],
                    source_type="rss",
                    source_fingerprint=fp,
                    relevance_score=item["score"],
                )
            )

    elif source.source_type == "sitemap":
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.get(source.url_or_query)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
        urls: list[str] = []
        for elem in root.iter():
            if _local_tag(elem.tag) == "loc" and elem.text:
                norm = normalize_url(elem.text.strip())
                if norm:
                    urls.append(norm)
        for idx, url in enumerate(urls[:25]):
            fp = compute_fingerprint(url)
            if fp in existing_fps:
                continue
            slug_title = url.rstrip("/").rsplit("/", 1)[-1].replace("-", " ").title() or url
            candidates.append(
                DiscoveredItem(
                    title=slug_title,
                    url=url,
                    snippet=f"URL scoperta dalla sitemap {source.url_or_query}",
                    source_type="sitemap",
                    source_fingerprint=fp,
                    relevance_score=round(max(0.5, 0.90 - idx * 0.02), 3),
                )
            )

    elif source.source_type == "web_search":
        cfg = source.config or {}
        search_endpoint = (cfg.get("search_endpoint") or "http://localhost:8080/search").rstrip("/")
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.get(
                search_endpoint,
                params={"q": source.url_or_query, "format": "json"},
            )
            resp.raise_for_status()
            data = resp.json()
        raw_results = data.get("results") or data.get("web", {}).get("results") or []
        for idx, res in enumerate(raw_results[:15]):
            url = res.get("url") or ""
            title = (res.get("title") or url).strip()
            snippet = (res.get("content") or res.get("description") or "").strip()
            if not (title or url):
                continue
            fp = compute_fingerprint(url or title)
            if fp in existing_fps:
                continue
            candidates.append(
                DiscoveredItem(
                    title=title,
                    url=url,
                    snippet=snippet[:600],
                    source_type="web_search",
                    source_fingerprint=fp,
                    relevance_score=round(max(0.5, 0.92 - idx * 0.04), 3),
                    keywords=[source.url_or_query],
                )
            )

    elif source.source_type == "spider_gap":
        gap = (
            await db.execute(
                select(KeywordGapAnalysis)
                .join(CrawlJob, CrawlJob.id == KeywordGapAnalysis.crawl_id)
                .where(KeywordGapAnalysis.client_id == source.client_id)
                .order_by(KeywordGapAnalysis.created_at.desc())
            )
        ).scalar_one_or_none()
        if gap is not None:
            for row in gap.gap_matrix:
                if row.get("gap_status") not in ("missing", "weak"):
                    continue
                kw = row.get("keyword", "")
                if not kw:
                    continue
                fp = compute_fingerprint(f"spider_gap:{kw}")
                if fp in existing_fps:
                    continue
                score = round(
                    min(0.99, max(0.55, 0.65 + float(row.get("opportunity_score", 0)) * 0.05)), 3
                )
                candidates.append(
                    DiscoveredItem(
                        title=kw.title(),
                        url="",
                        snippet=(
                            f"Keyword Gap ({row.get('gap_status')}): score competitor "
                            f"{row.get('competitor_max_score', 0)}, "
                            f"volume {row.get('search_volume', 0)}"
                        ),
                        source_type="spider_gap",
                        source_fingerprint=fp,
                        relevance_score=score,
                        keywords=[kw],
                    )
                )

    elif source.source_type == "gsc_opportunities":
        end_d = datetime.now(UTC).date()
        start_d = end_d - timedelta(days=90)
        rows = await load_client_metrics(db, source.client_id, start_d, end_d)
        opps = detect_opportunities(rows, min_impressions=20)
        for opp in opps:
            query = opp["query"]
            fp = compute_fingerprint(f"gsc_opp:{query}")
            if fp in existing_fps:
                continue
            candidates.append(
                DiscoveredItem(
                    title=query.title(),
                    url=opp.get("page", ""),
                    snippet=opp["recommendation"],
                    source_type="gsc_opportunities",
                    source_fingerprint=fp,
                    relevance_score=round(
                        min(0.99, max(0.60, 0.65 + opp["potential_clicks"] / 100.0)), 3
                    ),
                    keywords=[query],
                )
            )

    candidates.sort(key=lambda c: c.relevance_score, reverse=True)
    source.last_checked_at = datetime.now(UTC)
    await db.commit()
    return candidates[:max_items]
