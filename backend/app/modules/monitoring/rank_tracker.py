"""Dedicated SERP Rank Tracker module (SearXNG, Serper, Brave)."""

from __future__ import annotations

import uuid
from urllib.parse import urlparse

import httpx
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings_store import get_decrypted_settings
from app.models.monitoring import SerpRankSnapshot, TrackedKeyword


def _normalize_domain(domain: str) -> str:
    """Normalize a domain or URL to bare lowercase hostname without www."""
    value = (domain or "").strip().lower()
    if value.startswith("http://") or value.startswith("https://"):
        value = urlparse(value).netloc.lower()
    return value.split(":", 1)[0].removeprefix("www.")


def _url_matches_domain(url: str, target_domain: str) -> bool:
    """Return True if result URL host equals or is a subdomain of target_domain."""
    host = _normalize_domain(url)
    target = _normalize_domain(target_domain)
    if not host or not target:
        return False
    return host == target or host.endswith(f".{target}")


async def _query_searxng(
    client: httpx.AsyncClient,
    searxng_url: str,
    keyword: TrackedKeyword,
) -> tuple[list[dict], list[str]]:
    base = searxng_url.rstrip("/")
    resp = await client.get(
        f"{base}/search",
        params={"q": keyword.keyword, "format": "json", "categories": "general"},
    )
    resp.raise_for_status()
    data = resp.json()
    results = []
    for idx, item in enumerate(data.get("results", [])[:30], start=1):
        results.append(
            {
                "position": idx,
                "title": str(item.get("title", "")),
                "url": str(item.get("url", "")),
            }
        )
    features: list[str] = []
    if data.get("infoboxes"):
        features.append("knowledge_graph")
    if data.get("answers"):
        features.append("featured_snippet")
    if data.get("suggestions"):
        features.append("related_searches")
    return results, features


async def _query_serper(
    client: httpx.AsyncClient,
    api_key: str,
    keyword: TrackedKeyword,
) -> tuple[list[dict], list[str]]:
    resp = await client.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        json={"q": keyword.keyword, "num": 30},
    )
    resp.raise_for_status()
    data = resp.json()
    results = []
    for idx, item in enumerate(data.get("organic", [])[:30], start=1):
        results.append(
            {
                "position": int(item.get("position") or idx),
                "title": str(item.get("title", "")),
                "url": str(item.get("link", "")),
            }
        )
    features: list[str] = []
    if data.get("knowledgeGraph"):
        features.append("knowledge_graph")
    if data.get("answerBox"):
        features.append("featured_snippet")
    if data.get("peopleAlsoAsk"):
        features.append("people_also_ask")
    if data.get("topStories"):
        features.append("top_stories")
    return results, features


async def _query_brave(
    client: httpx.AsyncClient,
    api_key: str,
    keyword: TrackedKeyword,
) -> tuple[list[dict], list[str]]:
    resp = await client.get(
        "https://api.search.brave.com/res/v1/web/search",
        headers={"Accept": "application/json", "X-Subscription-Token": api_key},
        params={"q": keyword.keyword, "count": 20},
    )
    resp.raise_for_status()
    data = resp.json()
    web_results = data.get("web", {}).get("results", [])
    results = []
    for idx, item in enumerate(web_results[:20], start=1):
        results.append(
            {
                "position": idx,
                "title": str(item.get("title", "")),
                "url": str(item.get("url", "")),
            }
        )
    features: list[str] = []
    if data.get("infobox"):
        features.append("knowledge_graph")
    if data.get("faq", {}).get("results"):
        features.append("people_also_ask")
    if data.get("videos", {}).get("results"):
        features.append("videos")
    return results, features


async def check_keyword_rank(
    db: AsyncSession,
    keyword: TrackedKeyword,
    provider: str | None = None,
    api_key: str | None = None,
    searxng_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> SerpRankSnapshot:
    """Query configured SERP provider for keyword and record a SerpRankSnapshot."""
    settings_map = await get_decrypted_settings(db)
    resolved_provider = (provider or settings_map.get("serp_api_provider") or "searxng").lower()
    resolved_key = api_key if api_key is not None else settings_map.get("serp_api_key", "")
    resolved_searxng = (
        searxng_url
        if searxng_url is not None
        else settings_map.get("serp_searxng_url", "") or "http://searxng:8080"
    )

    client_kwargs: dict = {"timeout": 20.0}
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        if resolved_provider == "serper":
            if not resolved_key:
                raise ValueError("Missing serp_api_key for serper provider")
            results, features = await _query_serper(client, resolved_key, keyword)
        elif resolved_provider == "brave":
            if not resolved_key:
                raise ValueError("Missing serp_api_key for brave provider")
            results, features = await _query_brave(client, resolved_key, keyword)
        elif resolved_provider == "searxng":
            results, features = await _query_searxng(client, resolved_searxng, keyword)
        else:
            raise ValueError(f"Unsupported SERP provider: {resolved_provider}")

    matched_position: int | None = None
    matched_url: str | None = None
    for res in results:
        if _url_matches_domain(res["url"], keyword.target_domain):
            matched_position = int(res["position"])
            matched_url = res["url"]
            break

    snapshot = SerpRankSnapshot(
        keyword_id=keyword.id,
        client_id=keyword.client_id,
        position=matched_position,
        matched_url=matched_url,
        serp_features=features,
        top_results=results[:10],
    )
    db.add(snapshot)
    await db.flush()
    return snapshot


async def get_rank_history_with_delta(
    db: AsyncSession,
    keyword_id: uuid.UUID,
    limit: int = 30,
) -> dict:
    """Return snapshot history (newest first) plus delta vs previous check."""
    snapshots = (
        (
            await db.execute(
                select(SerpRankSnapshot)
                .where(SerpRankSnapshot.keyword_id == keyword_id)
                .order_by(desc(SerpRankSnapshot.checked_at))
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )

    latest_pos = snapshots[0].position if len(snapshots) >= 1 else None
    prev_pos = snapshots[1].position if len(snapshots) >= 2 else None
    delta: int | None = None
    if latest_pos is not None and prev_pos is not None:
        delta = prev_pos - latest_pos  # Positive delta = moved up in SERP (e.g. 8 -> 3 = +5)

    return {
        "latest_position": latest_pos,
        "previous_position": prev_pos,
        "delta": delta,
        "snapshots": snapshots,
    }


async def get_rank_tracker_summary(db: AsyncSession, client_id: uuid.UUID) -> list[dict]:
    """Summarize tracked keywords with latest position, delta, and URL."""
    keywords = (
        (
            await db.execute(
                select(TrackedKeyword)
                .where(TrackedKeyword.client_id == client_id)
                .order_by(TrackedKeyword.created_at.desc())
            )
        )
        .scalars()
        .all()
    )

    summary: list[dict] = []
    for kw in keywords:
        hist = await get_rank_history_with_delta(db, kw.id, limit=2)
        latest = hist["snapshots"][0] if hist["snapshots"] else None
        summary.append(
            {
                "keyword_id": kw.id,
                "keyword": kw.keyword,
                "target_domain": kw.target_domain,
                "device": kw.device,
                "location": kw.location,
                "is_active": kw.is_active,
                "latest_position": hist["latest_position"],
                "previous_position": hist["previous_position"],
                "delta": hist["delta"],
                "matched_url": latest.matched_url if latest else None,
                "serp_features": latest.serp_features if latest else [],
                "checked_at": latest.checked_at if latest else None,
            }
        )
    return summary
