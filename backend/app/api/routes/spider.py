import asyncio
import csv
import io
import json
import uuid
from collections.abc import AsyncGenerator
from typing import Annotated

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status,
)
from fastapi.responses import StreamingResponse
from redis.asyncio import from_url as redis_from_url
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_access_token, get_current_user
from app.models.client import Client
from app.models.crawl import (
    CrawledPage,
    CrawlIssue,
    CrawlJob,
    DuplicateCluster,
    KeywordGapAnalysis,
)
from app.modules.spider.diff import compute_crawl_diff
from app.modules.spider.parser import normalize_url
from app.modules.spider.service import run_crawl_job, run_keyword_gap
from app.schemas.spider import (
    CrawlCreateRequest,
    CrawledPagesListResponse,
    CrawlIssueResponse,
    CrawlIssuesListResponse,
    CrawlJobResponse,
    DuplicateClusterResponse,
    KeywordGapRequest,
    KeywordGapResponse,
)

DbSession = Annotated[AsyncSession, Depends(get_db)]

router = APIRouter(prefix="/spider", tags=["spider"])


async def _get_crawl_or_404(crawl_id: uuid.UUID, db: AsyncSession) -> CrawlJob:
    job = (await db.execute(select(CrawlJob).where(CrawlJob.id == crawl_id))).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Crawl job not found")
    return job


async def _enqueue_crawl(crawl_id: uuid.UUID, background_tasks: BackgroundTasks) -> None:
    settings = get_settings()
    try:
        pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await pool.enqueue_job("execute_crawl_job", str(crawl_id))
            return
        finally:
            await pool.aclose()
    except Exception:
        # Fallback to in-process background task when Redis/ARQ worker is not running.
        background_tasks.add_task(run_crawl_job, crawl_id)


@router.post("/crawls", response_model=CrawlJobResponse, status_code=status.HTTP_201_CREATED)
async def create_crawl(
    payload: CrawlCreateRequest,
    background_tasks: BackgroundTasks,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> CrawlJob:
    client = (
        await db.execute(select(Client).where(Client.id == payload.client_id))
    ).scalar_one_or_none()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")

    raw_url = payload.start_url.strip()
    if not raw_url.startswith(("http://", "https://")):
        raw_url = f"https://{raw_url}"
    normalized = normalize_url(raw_url)
    if normalized is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid start URL",
        )

    job = CrawlJob(
        client_id=payload.client_id,
        site_id=payload.site_id,
        start_url=normalized,
        status="pending",
        config=payload.config.model_dump(),
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    await _enqueue_crawl(job.id, background_tasks)
    return job


@router.get("/crawls", response_model=list[CrawlJobResponse])
async def list_crawls(
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    client_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[CrawlJob]:
    stmt = select(CrawlJob).order_by(CrawlJob.created_at.desc())
    if client_id is not None:
        stmt = stmt.where(CrawlJob.client_id == client_id)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.get("/crawls/{crawl_id}", response_model=CrawlJobResponse)
async def get_crawl(
    crawl_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> CrawlJob:
    return await _get_crawl_or_404(crawl_id, db)


@router.delete("/crawls/{crawl_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_crawl(
    crawl_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> Response:
    job = await _get_crawl_or_404(crawl_id, db)
    await db.delete(job)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/crawls/{crawl_id}/stream")
async def stream_crawl_progress(
    crawl_id: uuid.UUID,
    db: DbSession,
    token: Annotated[str | None, Query()] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Stream live crawl progress via Server-Sent Events (SSE)."""
    raw_token = token
    if not raw_token and authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
        )
    decode_access_token(raw_token)
    initial_job = await _get_crawl_or_404(crawl_id, db)

    async def event_generator() -> AsyncGenerator[str, None]:
        initial_payload = {
            "status": initial_job.status,
            "urls_crawled": initial_job.urls_crawled,
            "urls_discovered": initial_job.urls_discovered,
            "issues_critical": initial_job.issues_critical,
            "issues_warning": initial_job.issues_warning,
            "issues_info": initial_job.issues_info,
        }
        yield f"data: {json.dumps(initial_payload)}\n\n"
        if initial_job.status in ("completed", "failed"):
            return

        settings = get_settings()
        pubsub = None
        redis_client = None
        try:
            redis_client = redis_from_url(settings.redis_url, socket_connect_timeout=1)
            await redis_client.ping()
            pubsub = redis_client.pubsub()
            await pubsub.subscribe(f"crawl:progress:{crawl_id}")
        except Exception:
            pubsub = None

        try:
            if pubsub is not None:
                for _ in range(120):
                    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    if msg and msg.get("data"):
                        data_str = (
                            msg["data"].decode("utf-8")
                            if isinstance(msg["data"], bytes)
                            else str(msg["data"])
                        )
                        yield f"data: {data_str}\n\n"
                        parsed = json.loads(data_str)
                        if parsed.get("status") in ("completed", "failed"):
                            return
                    else:
                        await asyncio.sleep(0.2)
            else:
                # Poll DB until finished when Redis Pub/Sub is unavailable.
                for _ in range(60):
                    await asyncio.sleep(0.5)
                    await db.refresh(initial_job)
                    payload = {
                        "status": initial_job.status,
                        "urls_crawled": initial_job.urls_crawled,
                        "urls_discovered": initial_job.urls_discovered,
                        "issues_critical": initial_job.issues_critical,
                        "issues_warning": initial_job.issues_warning,
                        "issues_info": initial_job.issues_info,
                    }
                    yield f"data: {json.dumps(payload)}\n\n"
                    if initial_job.status in ("completed", "failed"):
                        return
        finally:
            if pubsub is not None:
                await pubsub.unsubscribe(f"crawl:progress:{crawl_id}")
                await pubsub.aclose()
            if redis_client is not None:
                await redis_client.aclose()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/crawls/{crawl_id}/pages", response_model=CrawledPagesListResponse)
async def list_crawl_pages(
    crawl_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    search: Annotated[str | None, Query()] = None,
    status_group: Annotated[str | None, Query(pattern="^(2xx|3xx|4xx|5xx)$")] = None,
    only_orphan: Annotated[bool, Query()] = False,
    only_noindex: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CrawledPagesListResponse:
    await _get_crawl_or_404(crawl_id, db)

    filters = [CrawledPage.crawl_id == crawl_id]
    if search:
        term = f"%{search.strip()}%"
        filters.append(CrawledPage.url.ilike(term) | CrawledPage.title.ilike(term))
    if status_group == "2xx":
        filters.append(CrawledPage.status_code.between(200, 299))
    elif status_group == "3xx":
        filters.append(CrawledPage.status_code.between(300, 399))
    elif status_group == "4xx":
        filters.append(CrawledPage.status_code.between(400, 499))
    elif status_group == "5xx":
        filters.append((CrawledPage.status_code >= 500) | (CrawledPage.status_code == 0))
    if only_orphan:
        filters.append(CrawledPage.is_orphan.is_(True))
    if only_noindex:
        filters.append(CrawledPage.is_noindex.is_(True))

    total = (await db.execute(select(func.count(CrawledPage.id)).where(*filters))).scalar_one()
    rows = (
        (
            await db.execute(
                select(CrawledPage)
                .where(*filters)
                .order_by(CrawledPage.depth.asc(), CrawledPage.url.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )

    return CrawledPagesListResponse(total=total, items=list(rows))


@router.get("/crawls/{crawl_id}/issues", response_model=CrawlIssuesListResponse)
async def list_crawl_issues(
    crawl_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    severity: Annotated[str | None, Query(pattern="^(critical|warning|info)$")] = None,
    code: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CrawlIssuesListResponse:
    await _get_crawl_or_404(crawl_id, db)

    all_issues = (
        (await db.execute(select(CrawlIssue).where(CrawlIssue.crawl_id == crawl_id)))
        .scalars()
        .all()
    )

    counts_by_code: dict[str, int] = {}
    for item in all_issues:
        counts_by_code[item.code] = counts_by_code.get(item.code, 0) + 1

    filtered = all_issues
    if severity:
        filtered = [i for i in filtered if i.severity == severity]
    if code:
        filtered = [i for i in filtered if i.code == code]
    if search:
        s = search.strip().lower()
        filtered = [i for i in filtered if s in i.url.lower() or s in i.message.lower()]

    sev_rank = {"critical": 0, "warning": 1, "info": 2}
    filtered.sort(key=lambda i: (sev_rank.get(i.severity, 9), i.code, i.url))

    total = len(filtered)
    sliced = filtered[offset : offset + limit]
    return CrawlIssuesListResponse(
        total=total,
        counts_by_code=counts_by_code,
        items=[CrawlIssueResponse.model_validate(i) for i in sliced],
    )


@router.get("/crawls/{crawl_id}/duplicates", response_model=list[DuplicateClusterResponse])
async def list_duplicate_clusters(
    crawl_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> list[DuplicateCluster]:
    await _get_crawl_or_404(crawl_id, db)
    rows = (
        (
            await db.execute(
                select(DuplicateCluster)
                .where(DuplicateCluster.crawl_id == crawl_id)
                .order_by(DuplicateCluster.similarity.desc(), DuplicateCluster.size.desc())
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


@router.get("/crawls/{crawl_id}/diff")
async def get_crawl_diff(
    crawl_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    baseline_crawl_id: Annotated[uuid.UUID | None, Query()] = None,
) -> dict:
    await _get_crawl_or_404(crawl_id, db)
    return await compute_crawl_diff(db, crawl_id, baseline_crawl_id=baseline_crawl_id)


@router.post("/crawls/{crawl_id}/keyword-gap", response_model=KeywordGapResponse)
async def create_keyword_gap_analysis(
    crawl_id: uuid.UUID,
    payload: KeywordGapRequest,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> KeywordGapAnalysis:
    crawl = await _get_crawl_or_404(crawl_id, db)
    if crawl.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Crawl must be completed before running keyword gap analysis",
        )
    return await run_keyword_gap(
        db=db,
        crawl=crawl,
        competitor_domains=payload.competitor_domains,
        csv_text=payload.csv_text,
        gsc_queries=payload.gsc_queries,
        max_competitor_urls=payload.max_competitor_urls,
    )


@router.get("/crawls/{crawl_id}/keyword-gap", response_model=KeywordGapResponse | None)
async def get_keyword_gap_analysis(
    crawl_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> KeywordGapAnalysis | None:
    await _get_crawl_or_404(crawl_id, db)
    return (
        await db.execute(
            select(KeywordGapAnalysis)
            .where(KeywordGapAnalysis.crawl_id == crawl_id)
            .order_by(KeywordGapAnalysis.created_at.desc())
        )
    ).scalar_one_or_none()


@router.get("/crawls/{crawl_id}/export")
async def export_crawl_data(
    crawl_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    fmt: Annotated[str, Query(alias="format", pattern="^(csv|json)$")] = "csv",
    section: Annotated[
        str,
        Query(pattern="^(pages|issues|duplicates|keyword_gap)$"),
    ] = "pages",
) -> Response:
    await _get_crawl_or_404(crawl_id, db)

    rows_data: list[dict] = []
    if section == "pages":
        pages = (
            (await db.execute(select(CrawledPage).where(CrawledPage.crawl_id == crawl_id)))
            .scalars()
            .all()
        )
        rows_data = [
            {
                "url": p.url,
                "status_code": p.status_code,
                "depth": p.depth,
                "ttfb_ms": p.ttfb_ms,
                "title": p.title or "",
                "title_length": p.title_length,
                "meta_description": p.meta_description or "",
                "meta_description_length": p.meta_description_length,
                "h1_count": p.h1_count,
                "word_count": p.word_count,
                "inlinks_count": p.inlinks_count,
                "internal_links_count": p.internal_links_count,
                "external_links_count": p.external_links_count,
                "broken_links_count": p.broken_links_count,
                "is_orphan": p.is_orphan,
                "is_noindex": p.is_noindex,
                "canonical_url": p.canonical_url or "",
                "images_missing_alt": p.images_missing_alt,
                "json_ld_types": ", ".join(p.json_ld_types),
            }
            for p in pages
        ]
    elif section == "issues":
        issues = (
            (await db.execute(select(CrawlIssue).where(CrawlIssue.crawl_id == crawl_id)))
            .scalars()
            .all()
        )
        rows_data = [
            {
                "severity": i.severity,
                "code": i.code,
                "url": i.url,
                "message": i.message,
            }
            for i in issues
        ]
    elif section == "duplicates":
        clusters = (
            (
                await db.execute(
                    select(DuplicateCluster).where(DuplicateCluster.crawl_id == crawl_id)
                )
            )
            .scalars()
            .all()
        )
        rows_data = [
            {
                "cluster_type": c.cluster_type,
                "similarity": c.similarity,
                "size": c.size,
                "canonical_candidate_url": c.canonical_candidate_url,
                "urls": " | ".join(c.urls),
            }
            for c in clusters
        ]
    else:
        gap = (
            await db.execute(
                select(KeywordGapAnalysis).where(KeywordGapAnalysis.crawl_id == crawl_id)
            )
        ).scalar_one_or_none()
        rows_data = list(gap.gap_matrix) if gap else []

    if fmt == "json":
        return Response(
            content=json.dumps(rows_data, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="crawl-{crawl_id}-{section}.json"'
            },
        )

    buf = io.StringIO()
    if rows_data:
        fieldnames = list(rows_data[0].keys())
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows_data:
            writer.writerow(
                {
                    k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
                    for k, v in row.items()
                }
            )
    else:
        buf.write("empty\n")

    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="crawl-{crawl_id}-{section}.csv"'},
    )
