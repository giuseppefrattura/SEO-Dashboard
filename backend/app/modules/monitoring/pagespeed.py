import uuid

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings_store import get_decrypted_settings
from app.models.monitoring import PageSpeedSnapshot

PSI_ENDPOINT = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"


def _normalize_target_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned.startswith(("http://", "https://")):
        return f"https://{cleaned}"
    return cleaned


async def run_pagespeed_check(
    db: AsyncSession,
    client_id: uuid.UUID,
    url: str,
    strategy: str = "mobile",
    transport: httpx.AsyncBaseTransport | None = None,
) -> PageSpeedSnapshot:
    """Query Google PageSpeed Insights v5 and persist a Core Web Vitals snapshot."""
    target_url = _normalize_target_url(url)
    settings = await get_decrypted_settings(db)
    api_key = settings.get("pagespeed_api_key", "").strip()

    params: list[tuple[str, str]] = [
        ("url", target_url),
        ("strategy", strategy),
        ("category", "performance"),
        ("category", "seo"),
        ("category", "accessibility"),
    ]
    if api_key:
        params.append(("key", api_key))

    client_kwargs: dict = {"timeout": httpx.Timeout(45.0)}
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        resp = await client.get(PSI_ENDPOINT, params=params)
        resp.raise_for_status()
        data = resp.json()

    lh = data.get("lighthouseResult") or {}
    cats = lh.get("categories") or {}
    audits = lh.get("audits") or {}

    def _score(cat_key: str) -> int:
        raw = cats.get(cat_key, {}).get("score")
        return int(round(float(raw) * 100)) if raw is not None else 0

    def _metric(audit_key: str) -> float:
        raw = audits.get(audit_key, {}).get("numericValue")
        return round(float(raw), 3) if raw is not None else 0.0

    inp_ms = _metric("interaction-to-next-paint") or _metric("max-potential-fid")
    snapshot = PageSpeedSnapshot(
        client_id=client_id,
        url=target_url,
        strategy=strategy,
        performance_score=_score("performance"),
        seo_score=_score("seo"),
        accessibility_score=_score("accessibility"),
        lcp_ms=_metric("largest-contentful-paint"),
        inp_ms=inp_ms,
        cls=_metric("cumulative-layout-shift"),
        fcp_ms=_metric("first-contentful-paint"),
        ttfb_ms=_metric("server-response-time"),
        raw_summary={
            "lighthouse_version": lh.get("lighthouseVersion"),
            "final_url": lh.get("finalUrl", target_url),
        },
    )
    db.add(snapshot)
    await db.commit()
    await db.refresh(snapshot)
    return snapshot


async def get_latest_pagespeed_summary(
    db: AsyncSession,
    client_id: uuid.UUID,
) -> dict | None:
    snap = (
        await db.execute(
            select(PageSpeedSnapshot)
            .where(PageSpeedSnapshot.client_id == client_id)
            .order_by(PageSpeedSnapshot.checked_at.desc())
        )
    ).scalar_one_or_none()
    if snap is None:
        return None
    return {
        "url": snap.url,
        "strategy": snap.strategy,
        "performance_score": snap.performance_score,
        "seo_score": snap.seo_score,
        "accessibility_score": snap.accessibility_score,
        "lcp_ms": snap.lcp_ms,
        "inp_ms": snap.inp_ms,
        "cls": snap.cls,
        "checked_at": snap.checked_at.isoformat(),
    }
