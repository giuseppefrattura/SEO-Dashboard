"""API routes for CWV/PageSpeed, AI Visibility, Watchdog, External Analytics & Rank Tracker."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import (
    AuthUser,
    assert_client_access,
    encrypt_value,
    get_current_auth_user,
)
from app.models.client import Client
from app.models.monitoring import (
    AiVisibilityAudit,
    AnalyticsConnection,
    PageSpeedSnapshot,
    TrackedKeyword,
    WatchdogAlert,
    WatchdogSnapshot,
)
from app.modules.monitoring.ai_visibility import run_ai_visibility_audit
from app.modules.monitoring.analytics_ext import (
    compute_blended_analytics,
    sync_analytics_connection,
)
from app.modules.monitoring.pagespeed import run_pagespeed_check
from app.modules.monitoring.rank_tracker import (
    check_keyword_rank,
    get_rank_history_with_delta,
    get_rank_tracker_summary,
)
from app.modules.monitoring.umami import (
    UmamiAPIError,
    discover_umami_websites,
    fetch_umami_dashboard,
)
from app.modules.monitoring.watchdog import run_watchdog_check

monitoring_router = APIRouter(prefix="/monitoring", tags=["monitoring"])
analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])
rank_tracker_router = APIRouter(prefix="/rank-tracker", tags=["rank-tracker"])


# ---------------------------------------------------------------------------
# Helpers & Schemas
# ---------------------------------------------------------------------------


async def _require_client(
    db: AsyncSession,
    auth_user: AuthUser,
    client_id: uuid.UUID,
    write: bool = False,
) -> Client:
    await assert_client_access(db, auth_user, client_id, write=write)
    client = (await db.execute(select(Client).where(Client.id == client_id))).scalar_one_or_none()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return client


def _resolve_client_domain(client: Client, explicit: str | None) -> str:
    domain = (explicit or (client.sites[0].domain if client.sites else "")).strip()
    if not domain:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target domain is required (add a site to the client or pass domain/url)",
        )
    return domain


class PageSpeedCheckRequest(BaseModel):
    client_id: uuid.UUID
    url: str | None = None
    strategy: str = Field(default="mobile", pattern="^(mobile|desktop)$")


class PageSpeedSnapshotResponse(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    url: str
    strategy: str
    performance_score: int
    seo_score: int
    accessibility_score: int
    lcp_ms: float
    inp_ms: float
    cls: float
    fcp_ms: float
    ttfb_ms: float
    checked_at: datetime

    model_config = {"from_attributes": True}


class AiVisibilityAuditRequest(BaseModel):
    client_id: uuid.UUID
    domain: str | None = None
    brand_name: str = ""
    queries: list[str] = Field(default_factory=list)


class AiVisibilityAuditResponse(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    domain: str
    robots_found: bool
    ai_bot_rules: dict
    llms_txt_found: bool
    llms_txt_valid: bool
    llms_txt_excerpt: str
    citation_checks: list
    geo_score: int
    recommendations: list
    checked_at: datetime

    model_config = {"from_attributes": True}


class WatchdogCheckRequest(BaseModel):
    client_id: uuid.UUID
    domain: str | None = None
    notify: bool = True


class WatchdogSnapshotResponse(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    domain: str
    robots_hash: str
    robots_status: int
    sitemap_status: int
    sitemap_url_count: int
    home_status: int
    home_title: str
    home_noindex: bool
    checked_at: datetime

    model_config = {"from_attributes": True}


class WatchdogAlertResponse(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    domain: str
    alert_type: str
    severity: str
    message: str
    details: dict
    acknowledged: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AnalyticsConnectionCreate(BaseModel):
    client_id: uuid.UUID
    provider: str = Field(pattern="^(ga4|plausible|umami)$")
    site_identifier: str = Field(min_length=1, max_length=255)
    base_url: str = ""
    credentials: dict = Field(default_factory=dict)


class AnalyticsConnectionResponse(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    provider: str
    site_identifier: str
    base_url: str
    is_active: bool
    last_synced_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AnalyticsSyncRequest(BaseModel):
    connection_id: uuid.UUID
    days: int = Field(default=28, ge=1, le=90)


class UmamiDiscoverRequest(BaseModel):
    client_id: uuid.UUID
    base_url: str = ""
    auth_mode: str = Field(default="self_hosted", pattern="^(self_hosted|cloud)$")
    username: str = ""
    password: str = ""
    api_key: str = ""


class TrackedKeywordCreate(BaseModel):
    client_id: uuid.UUID
    keyword: str = Field(min_length=1, max_length=300)
    target_domain: str | None = None
    device: str = Field(default="desktop", pattern="^(desktop|mobile)$")
    location: str = Field(default="Italy", max_length=120)


class TrackedKeywordResponse(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    keyword: str
    target_domain: str
    device: str
    location: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class SerpRankSnapshotResponse(BaseModel):
    id: uuid.UUID
    keyword_id: uuid.UUID
    client_id: uuid.UUID
    position: int | None
    matched_url: str | None
    serp_features: list
    top_results: list
    checked_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# CWV / PageSpeed Insights
# ---------------------------------------------------------------------------


@monitoring_router.post("/pagespeed/check", response_model=PageSpeedSnapshotResponse)
async def trigger_pagespeed_check(
    payload: PageSpeedCheckRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> PageSpeedSnapshot:
    client = await _require_client(db, auth_user, payload.client_id, write=True)
    target_url = _resolve_client_domain(client, payload.url)
    try:
        return await run_pagespeed_check(db, client.id, target_url, strategy=payload.strategy)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"PageSpeed Insights request failed: {exc}",
        ) from exc


@monitoring_router.get("/pagespeed/history", response_model=list[PageSpeedSnapshotResponse])
async def list_pagespeed_history(
    client_id: Annotated[uuid.UUID, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[PageSpeedSnapshot]:
    await _require_client(db, auth_user, client_id, write=False)
    rows = (
        (
            await db.execute(
                select(PageSpeedSnapshot)
                .where(PageSpeedSnapshot.client_id == client_id)
                .order_by(desc(PageSpeedSnapshot.checked_at))
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


# ---------------------------------------------------------------------------
# AI Visibility / GEO Audit
# ---------------------------------------------------------------------------


@monitoring_router.post("/ai-visibility/audit", response_model=AiVisibilityAuditResponse)
async def trigger_ai_visibility_audit(
    payload: AiVisibilityAuditRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> AiVisibilityAudit:
    client = await _require_client(db, auth_user, payload.client_id, write=True)
    target_domain = _resolve_client_domain(client, payload.domain)
    brand = (payload.brand_name or client.name).strip()
    return await run_ai_visibility_audit(
        db,
        client_id=client.id,
        domain=target_domain,
        brand_name=brand,
        queries=payload.queries,
    )


@monitoring_router.get("/ai-visibility/audits", response_model=list[AiVisibilityAuditResponse])
async def list_ai_visibility_audits(
    client_id: Annotated[uuid.UUID, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
    limit: Annotated[int, Query(ge=1, le=50)] = 15,
) -> list[AiVisibilityAudit]:
    await _require_client(db, auth_user, client_id, write=False)
    rows = (
        (
            await db.execute(
                select(AiVisibilityAudit)
                .where(AiVisibilityAudit.client_id == client_id)
                .order_by(desc(AiVisibilityAudit.checked_at))
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


# ---------------------------------------------------------------------------
# Watchdog Monitoring
# ---------------------------------------------------------------------------


@monitoring_router.post("/watchdog/check")
async def trigger_watchdog_check(
    payload: WatchdogCheckRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> dict:
    client = await _require_client(db, auth_user, payload.client_id, write=True)
    target_domain = _resolve_client_domain(client, payload.domain)
    snapshot, alerts = await run_watchdog_check(
        db,
        client_id=client.id,
        domain=target_domain,
        notify=payload.notify,
    )
    return {
        "snapshot": WatchdogSnapshotResponse.model_validate(snapshot),
        "alerts": [WatchdogAlertResponse.model_validate(a) for a in alerts],
    }


@monitoring_router.get("/watchdog/snapshots", response_model=list[WatchdogSnapshotResponse])
async def list_watchdog_snapshots(
    client_id: Annotated[uuid.UUID, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[WatchdogSnapshot]:
    await _require_client(db, auth_user, client_id, write=False)
    rows = (
        (
            await db.execute(
                select(WatchdogSnapshot)
                .where(WatchdogSnapshot.client_id == client_id)
                .order_by(desc(WatchdogSnapshot.checked_at))
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


@monitoring_router.get("/watchdog/alerts", response_model=list[WatchdogAlertResponse])
async def list_watchdog_alerts(
    client_id: Annotated[uuid.UUID, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
    only_unacknowledged: Annotated[bool, Query()] = False,
) -> list[WatchdogAlert]:
    await _require_client(db, auth_user, client_id, write=False)
    stmt = select(WatchdogAlert).where(WatchdogAlert.client_id == client_id)
    if only_unacknowledged:
        stmt = stmt.where(WatchdogAlert.acknowledged.is_(False))
    rows = (
        (await db.execute(stmt.order_by(desc(WatchdogAlert.created_at)).limit(100))).scalars().all()
    )
    return list(rows)


@monitoring_router.post("/watchdog/alerts/{alert_id}/ack", response_model=WatchdogAlertResponse)
async def acknowledge_watchdog_alert(
    alert_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> WatchdogAlert:
    alert = (
        await db.execute(select(WatchdogAlert).where(WatchdogAlert.id == alert_id))
    ).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    await assert_client_access(db, auth_user, alert.client_id, write=True)
    alert.acknowledged = True
    await db.commit()
    await db.refresh(alert)
    return alert


# ---------------------------------------------------------------------------
# External Analytics (GA4, Plausible, Umami) + Blended View
# ---------------------------------------------------------------------------


@analytics_router.get("/connections", response_model=list[AnalyticsConnectionResponse])
async def list_analytics_connections(
    client_id: Annotated[uuid.UUID, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> list[AnalyticsConnection]:
    await _require_client(db, auth_user, client_id, write=False)
    rows = (
        (
            await db.execute(
                select(AnalyticsConnection)
                .where(AnalyticsConnection.client_id == client_id)
                .order_by(AnalyticsConnection.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


@analytics_router.post(
    "/connections",
    response_model=AnalyticsConnectionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_analytics_connection(
    payload: AnalyticsConnectionCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> AnalyticsConnection:
    await _require_client(db, auth_user, payload.client_id, write=True)
    encrypted = encrypt_value(json.dumps(payload.credentials)) if payload.credentials else ""
    conn = AnalyticsConnection(
        client_id=payload.client_id,
        provider=payload.provider,
        site_identifier=payload.site_identifier.strip(),
        base_url=payload.base_url.strip(),
        encrypted_credentials=encrypted,
        is_active=True,
    )
    db.add(conn)
    await db.commit()
    await db.refresh(conn)
    return conn


@analytics_router.delete("/connections/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_analytics_connection(
    connection_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> None:
    conn = (
        await db.execute(select(AnalyticsConnection).where(AnalyticsConnection.id == connection_id))
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    await assert_client_access(db, auth_user, conn.client_id, write=True)
    await db.delete(conn)
    await db.commit()


@analytics_router.post("/sync")
async def trigger_analytics_sync(
    payload: AnalyticsSyncRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> dict:
    conn = (
        await db.execute(
            select(AnalyticsConnection).where(AnalyticsConnection.id == payload.connection_id)
        )
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    await assert_client_access(db, auth_user, conn.client_id, write=True)
    try:
        upserted = await sync_analytics_connection(db, conn, days=payload.days)
        await db.commit()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Analytics sync failed: {exc}",
        ) from exc
    return {"connection_id": str(conn.id), "rows_synced": upserted}


@analytics_router.get("/blended")
async def get_blended_analytics(
    client_id: Annotated[uuid.UUID, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
    days: Annotated[int, Query(ge=1, le=90)] = 28,
) -> dict:
    await _require_client(db, auth_user, client_id, write=False)
    return await compute_blended_analytics(db, client_id, days=days)


@analytics_router.post("/umami/discover")
async def discover_umami_sites_route(
    payload: UmamiDiscoverRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> dict:
    await _require_client(db, auth_user, payload.client_id, write=True)
    creds = {
        "auth_mode": payload.auth_mode,
        "username": payload.username.strip(),
        "password": payload.password,
        "api_key": payload.api_key.strip(),
    }
    try:
        websites = await discover_umami_websites(payload.base_url.strip(), creds)
    except (UmamiAPIError, httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Umami discovery failed: {exc}",
        ) from exc
    return {"websites": websites}


@analytics_router.get("/umami/dashboard")
async def get_umami_dashboard_route(
    connection_id: Annotated[uuid.UUID, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
    days: Annotated[int, Query(ge=1, le=90)] = 28,
) -> dict:
    conn = (
        await db.execute(select(AnalyticsConnection).where(AnalyticsConnection.id == connection_id))
    ).scalar_one_or_none()
    if conn is None or conn.provider != "umami":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Umami connection not found",
        )
    await assert_client_access(db, auth_user, conn.client_id, write=False)
    try:
        return await fetch_umami_dashboard(db, conn, days=days)
    except (UmamiAPIError, httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Umami dashboard failed: {exc}",
        ) from exc


# ---------------------------------------------------------------------------
# SERP Rank Tracker
# ---------------------------------------------------------------------------


@rank_tracker_router.get("/keywords", response_model=list[TrackedKeywordResponse])
async def list_tracked_keywords(
    client_id: Annotated[uuid.UUID, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> list[TrackedKeyword]:
    await _require_client(db, auth_user, client_id, write=False)
    rows = (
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
    return list(rows)


@rank_tracker_router.post(
    "/keywords",
    response_model=TrackedKeywordResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_tracked_keyword(
    payload: TrackedKeywordCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> TrackedKeyword:
    client = await _require_client(db, auth_user, payload.client_id, write=True)
    target_domain = _resolve_client_domain(client, payload.target_domain)
    kw = TrackedKeyword(
        client_id=client.id,
        keyword=payload.keyword.strip(),
        target_domain=target_domain,
        device=payload.device,
        location=payload.location.strip(),
        is_active=True,
    )
    db.add(kw)
    await db.commit()
    await db.refresh(kw)
    return kw


@rank_tracker_router.delete("/keywords/{keyword_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tracked_keyword(
    keyword_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> None:
    kw = (
        await db.execute(select(TrackedKeyword).where(TrackedKeyword.id == keyword_id))
    ).scalar_one_or_none()
    if kw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Keyword not found")
    await assert_client_access(db, auth_user, kw.client_id, write=True)
    await db.delete(kw)
    await db.commit()


@rank_tracker_router.post("/keywords/{keyword_id}/check", response_model=SerpRankSnapshotResponse)
async def trigger_keyword_rank_check(
    keyword_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> SerpRankSnapshotResponse:
    kw = (
        await db.execute(select(TrackedKeyword).where(TrackedKeyword.id == keyword_id))
    ).scalar_one_or_none()
    if kw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Keyword not found")
    await assert_client_access(db, auth_user, kw.client_id, write=True)
    try:
        snapshot = await check_keyword_rank(db, kw)
        await db.commit()
        await db.refresh(snapshot)
        return SerpRankSnapshotResponse.model_validate(snapshot)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"SERP check failed: {exc}",
        ) from exc


@rank_tracker_router.get("/keywords/{keyword_id}/history")
async def get_keyword_rank_history(
    keyword_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
    limit: Annotated[int, Query(ge=1, le=90)] = 30,
) -> dict:
    kw = (
        await db.execute(select(TrackedKeyword).where(TrackedKeyword.id == keyword_id))
    ).scalar_one_or_none()
    if kw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Keyword not found")
    await assert_client_access(db, auth_user, kw.client_id, write=False)
    data = await get_rank_history_with_delta(db, keyword_id, limit=limit)
    return {
        "keyword": TrackedKeywordResponse.model_validate(kw),
        "latest_position": data["latest_position"],
        "previous_position": data["previous_position"],
        "delta": data["delta"],
        "snapshots": [SerpRankSnapshotResponse.model_validate(s) for s in data["snapshots"]],
    }


@rank_tracker_router.get("/summary")
async def list_rank_tracker_summary(
    client_id: Annotated[uuid.UUID, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> list[dict]:
    await _require_client(db, auth_user, client_id, write=False)
    return await get_rank_tracker_summary(db, client_id)
