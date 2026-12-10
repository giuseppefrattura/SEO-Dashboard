import contextlib
import json
import logging
import uuid
from datetime import UTC, datetime

import httpx
from redis.asyncio import from_url as redis_from_url
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.models.crawl import (
    CrawledPage,
    CrawlIssue,
    CrawlJob,
    DuplicateCluster,
    KeywordGapAnalysis,
)
from app.modules.spider.analyzer import analyze_pages_and_issues
from app.modules.spider.crawler import AsyncSpider, CrawlConfig, RawCrawledPage
from app.modules.spider.duplicates import (
    compute_content_hash,
    compute_simhash,
    detect_duplicate_clusters,
)
from app.modules.spider.keywords import (
    analyze_keyword_gap,
    extract_page_keywords,
    parse_keyword_csv,
)
from app.modules.spider.parser import normalize_url

logger = logging.getLogger(__name__)


def _raw_to_dict(raw: RawCrawledPage) -> dict:
    parsed = raw.parsed
    text = parsed.extracted_text
    return {
        "url": raw.url,
        "final_url": raw.final_url,
        "depth": raw.depth,
        "discovered_from": raw.discovered_from,
        "status_code": raw.status_code,
        "ttfb_ms": raw.ttfb_ms,
        "redirect_chain": raw.redirect_chain,
        "canonical_url": parsed.canonical_url,
        "title": parsed.title,
        "title_length": parsed.title_length,
        "meta_description": parsed.meta_description,
        "meta_description_length": parsed.meta_description_length,
        "meta_robots": parsed.meta_robots,
        "is_noindex": parsed.is_noindex,
        "is_nofollow": parsed.is_nofollow,
        "rendered_with_js": raw.rendered_with_js,
        "headings": parsed.headings,
        "h1_count": parsed.h1_count,
        "word_count": parsed.word_count,
        "internal_links_count": len(parsed.internal_links),
        "external_links_count": len(parsed.external_links),
        "broken_links_count": 0,
        "inlinks_count": 0,
        "is_orphan": False,
        "images_count": parsed.images_count,
        "images_missing_alt": parsed.images_missing_alt,
        "json_ld_types": parsed.json_ld_types,
        "content_hash": compute_content_hash(text) if text else None,
        "simhash": compute_simhash(text) if text else None,
        "extracted_text": text,
        "top_keywords": [],
        "outbound_links": parsed.internal_links,
    }


async def _publish_progress(redis_client, crawl_id: str, payload: dict) -> None:
    if redis_client is None:
        return
    with contextlib.suppress(Exception):
        await redis_client.publish(f"crawl:progress:{crawl_id}", json.dumps(payload))


async def run_crawl_job(
    crawl_id: uuid.UUID,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    redis_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    js_renderer=None,
) -> None:
    """Execute a full SEO spider crawl, persist pages/duplicates/issues, and emit progress."""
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
        job = (
            await db.execute(select(CrawlJob).where(CrawlJob.id == crawl_id))
        ).scalar_one_or_none()
        if job is None:
            if redis_client:
                await redis_client.aclose()
            return

        job.status = "running"
        job.started_at = datetime.now(UTC)
        job.error_message = None
        await db.commit()

        await _publish_progress(
            redis_client,
            str(crawl_id),
            {
                "status": "running",
                "urls_crawled": 0,
                "urls_discovered": 1,
                "current_url": job.start_url,
            },
        )

        try:
            cfg_dict = job.config or {}
            config = CrawlConfig(
                max_urls=int(cfg_dict.get("max_urls", 100)),
                max_depth=int(cfg_dict.get("max_depth", 4)),
                rate_limit_rps=float(cfg_dict.get("rate_limit_rps", 5.0)),
                respect_robots=bool(cfg_dict.get("respect_robots", True)),
                use_sitemap=bool(cfg_dict.get("use_sitemap", True)),
                similarity_threshold=float(cfg_dict.get("similarity_threshold", 0.85)),
                render_js=bool(cfg_dict.get("render_js", False)),
                js_wait_ms=int(cfg_dict.get("js_wait_ms", 1500)),
            )
            spider = AsyncSpider(
                job.start_url,
                config=config,
                transport=transport,
                js_renderer=js_renderer,
            )

            async def on_progress(crawled: int, discovered: int, current_url: str) -> None:
                job.urls_crawled = crawled
                job.urls_discovered = discovered
                await db.commit()
                await _publish_progress(
                    redis_client,
                    str(crawl_id),
                    {
                        "status": "running",
                        "urls_crawled": crawled,
                        "urls_discovered": discovered,
                        "current_url": current_url,
                    },
                )

            raw_pages = await spider.crawl(on_progress=on_progress)
            page_dicts = [_raw_to_dict(rp) for rp in raw_pages]

            # Extract TF-IDF keywords per page and detect cannibalization.
            per_page_kw, _ = extract_page_keywords(page_dicts)
            for p_dict in page_dicts:
                p_dict["top_keywords"] = per_page_kw.get(p_dict["url"], [])

            gap_summary = analyze_keyword_gap(page_dicts, {})

            # Compute inlinks/orphans first so canonical selection can use inlinks_count.
            analyze_pages_and_issues(
                page_dicts,
                start_url=spider.start_url,
                duplicate_clusters=[],
            )
            duplicate_clusters = detect_duplicate_clusters(
                page_dicts,
                similarity_threshold=config.similarity_threshold,
            )
            issues = analyze_pages_and_issues(
                page_dicts,
                start_url=spider.start_url,
                duplicate_clusters=duplicate_clusters,
                cannibalization=gap_summary["cannibalization"],
            )

            # Clear previous artifacts if re-run.
            await db.execute(delete(CrawlIssue).where(CrawlIssue.crawl_id == job.id))
            await db.execute(delete(DuplicateCluster).where(DuplicateCluster.crawl_id == job.id))
            await db.execute(delete(CrawledPage).where(CrawledPage.crawl_id == job.id))

            page_id_by_url: dict[str, uuid.UUID] = {}
            for p_dict in page_dicts:
                page_row = CrawledPage(crawl_id=job.id, **p_dict)
                db.add(page_row)
                await db.flush()
                page_id_by_url[p_dict["url"]] = page_row.id

            for cluster in duplicate_clusters:
                db.add(
                    DuplicateCluster(
                        crawl_id=job.id,
                        cluster_type=cluster.cluster_type,
                        similarity=cluster.similarity,
                        canonical_candidate_url=cluster.canonical_candidate_url,
                        urls=cluster.urls,
                        size=len(cluster.urls),
                    )
                )

            crit_count = warn_count = info_count = 0
            for issue in issues:
                if issue.severity == "critical":
                    crit_count += 1
                elif issue.severity == "warning":
                    warn_count += 1
                else:
                    info_count += 1
                db.add(
                    CrawlIssue(
                        crawl_id=job.id,
                        page_id=page_id_by_url.get(issue.url),
                        url=issue.url,
                        code=issue.code,
                        severity=issue.severity,
                        message=issue.message,
                        details=issue.details,
                    )
                )

            job.urls_crawled = len(page_dicts)
            job.urls_discovered = max(job.urls_discovered, len(page_dicts))
            job.issues_critical = crit_count
            job.issues_warning = warn_count
            job.issues_info = info_count
            job.duplicate_clusters_count = len(duplicate_clusters)
            job.status = "completed"
            job.finished_at = datetime.now(UTC)
            await db.commit()

            await _publish_progress(
                redis_client,
                str(crawl_id),
                {
                    "status": "completed",
                    "urls_crawled": job.urls_crawled,
                    "urls_discovered": job.urls_discovered,
                    "issues_critical": crit_count,
                    "issues_warning": warn_count,
                    "issues_info": info_count,
                },
            )
        except Exception as exc:
            logger.exception("Crawl job %s failed", crawl_id)
            job.status = "failed"
            job.error_message = str(exc)
            job.finished_at = datetime.now(UTC)
            await db.commit()
            await _publish_progress(
                redis_client,
                str(crawl_id),
                {"status": "failed", "error_message": str(exc)},
            )
        finally:
            if redis_client:
                await redis_client.aclose()


async def run_keyword_gap(
    db: AsyncSession,
    crawl: CrawlJob,
    competitor_domains: list[str],
    csv_text: str | None = None,
    gsc_queries: list[dict] | None = None,
    max_competitor_urls: int = 20,
    transport: httpx.AsyncBaseTransport | None = None,
) -> KeywordGapAnalysis:
    """Run keyword gap analysis for a completed crawl against up to 3 competitors and/or CSV."""
    rows = (
        (await db.execute(select(CrawledPage).where(CrawledPage.crawl_id == crawl.id)))
        .scalars()
        .all()
    )
    target_pages = [
        {
            "url": r.url,
            "status_code": r.status_code,
            "is_noindex": r.is_noindex,
            "title": r.title,
            "headings": r.headings,
            "extracted_text": r.extracted_text,
            "word_count": r.word_count,
        }
        for r in rows
    ]

    cleaned_domains: list[str] = []
    competitor_pages_by_domain: dict[str, list[dict]] = {}
    for raw_domain in competitor_domains[:3]:
        norm = normalize_url(
            raw_domain
            if raw_domain.startswith(("http://", "https://"))
            else f"https://{raw_domain}"
        )
        if not norm:
            continue
        cleaned_domains.append(norm)
        comp_spider = AsyncSpider(
            norm,
            config=CrawlConfig(
                max_urls=max_competitor_urls,
                max_depth=2,
                rate_limit_rps=10.0,
                respect_robots=True,
                use_sitemap=False,
            ),
            transport=transport,
        )
        comp_raw = await comp_spider.crawl()
        competitor_pages_by_domain[norm] = [_raw_to_dict(rp) for rp in comp_raw]

    csv_keywords = parse_keyword_csv(csv_text or "")
    analysis = analyze_keyword_gap(
        target_pages=target_pages,
        competitor_pages_by_domain=competitor_pages_by_domain,
        csv_keywords=csv_keywords,
        gsc_queries=gsc_queries,
    )

    await db.execute(delete(KeywordGapAnalysis).where(KeywordGapAnalysis.crawl_id == crawl.id))
    record = KeywordGapAnalysis(
        crawl_id=crawl.id,
        client_id=crawl.client_id,
        competitor_domains=cleaned_domains,
        target_keywords=analysis["target_keywords"],
        gap_matrix=analysis["gap_matrix"],
        cannibalization=analysis["cannibalization"],
        thin_content_opportunities=analysis["thin_content_opportunities"],
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record
