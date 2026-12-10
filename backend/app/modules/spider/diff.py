import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.crawl import CrawledPage, CrawlJob


async def compute_crawl_diff(
    db: AsyncSession,
    crawl_id: uuid.UUID,
    baseline_crawl_id: uuid.UUID | None = None,
) -> dict:
    """Compare a crawl against a baseline crawl (defaults to the previous completed crawl)."""
    current_job = await db.get(CrawlJob, crawl_id)
    if current_job is None:
        raise ValueError("Crawl not found")

    baseline_job: CrawlJob | None = None
    if baseline_crawl_id is not None:
        baseline_job = await db.get(CrawlJob, baseline_crawl_id)
    else:
        baseline_job = (
            await db.execute(
                select(CrawlJob)
                .where(
                    CrawlJob.client_id == current_job.client_id,
                    CrawlJob.id != current_job.id,
                    CrawlJob.status == "completed",
                    CrawlJob.created_at <= current_job.created_at,
                )
                .order_by(CrawlJob.created_at.desc())
            )
        ).scalar_one_or_none()

    if baseline_job is None:
        return {
            "crawl_id": str(crawl_id),
            "baseline_crawl_id": None,
            "has_baseline": False,
            "summary": {
                "new_urls": 0,
                "removed_urls": 0,
                "new_4xx_5xx": 0,
                "fixed_4xx_5xx": 0,
                "changed_titles": 0,
                "changed_canonicals": 0,
                "newly_noindexed": 0,
            },
            "new_urls": [],
            "removed_urls": [],
            "new_4xx_5xx": [],
            "fixed_4xx_5xx": [],
            "changed_titles": [],
            "changed_canonicals": [],
            "newly_noindexed": [],
        }

    cur_pages = {
        p.url: p
        for p in (
            await db.execute(select(CrawledPage).where(CrawledPage.crawl_id == current_job.id))
        )
        .scalars()
        .all()
    }
    prev_pages = {
        p.url: p
        for p in (
            await db.execute(select(CrawledPage).where(CrawledPage.crawl_id == baseline_job.id))
        )
        .scalars()
        .all()
    }

    cur_urls = set(cur_pages.keys())
    prev_urls = set(prev_pages.keys())

    new_urls = sorted(cur_urls - prev_urls)
    removed_urls = sorted(prev_urls - cur_urls)

    new_errors: list[dict] = []
    fixed_errors: list[dict] = []
    changed_titles: list[dict] = []
    changed_canonicals: list[dict] = []
    newly_noindexed: list[str] = []

    for url in sorted(cur_urls & prev_urls):
        cur = cur_pages[url]
        prev = prev_pages[url]

        cur_err = cur.status_code == 0 or cur.status_code >= 400
        prev_err = prev.status_code == 0 or prev.status_code >= 400
        if cur_err and not prev_err:
            new_errors.append(
                {"url": url, "previous_status": prev.status_code, "current_status": cur.status_code}
            )
        elif not cur_err and prev_err:
            fixed_errors.append(
                {"url": url, "previous_status": prev.status_code, "current_status": cur.status_code}
            )

        if (cur.title or "") != (prev.title or ""):
            changed_titles.append({"url": url, "previous": prev.title, "current": cur.title})
        if (cur.canonical_url or "") != (prev.canonical_url or ""):
            changed_canonicals.append(
                {"url": url, "previous": prev.canonical_url, "current": cur.canonical_url}
            )
        if cur.is_noindex and not prev.is_noindex:
            newly_noindexed.append(url)

    for url in new_urls:
        cur = cur_pages[url]
        if cur.status_code == 0 or cur.status_code >= 400:
            new_errors.append(
                {"url": url, "previous_status": None, "current_status": cur.status_code}
            )

    return {
        "crawl_id": str(current_job.id),
        "baseline_crawl_id": str(baseline_job.id),
        "has_baseline": True,
        "summary": {
            "new_urls": len(new_urls),
            "removed_urls": len(removed_urls),
            "new_4xx_5xx": len(new_errors),
            "fixed_4xx_5xx": len(fixed_errors),
            "changed_titles": len(changed_titles),
            "changed_canonicals": len(changed_canonicals),
            "newly_noindexed": len(newly_noindexed),
        },
        "new_urls": new_urls[:100],
        "removed_urls": removed_urls[:100],
        "new_4xx_5xx": new_errors[:100],
        "fixed_4xx_5xx": fixed_errors[:100],
        "changed_titles": changed_titles[:100],
        "changed_canonicals": changed_canonicals[:100],
        "newly_noindexed": newly_noindexed[:100],
    }
