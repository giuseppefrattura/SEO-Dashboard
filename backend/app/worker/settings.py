import logging
import uuid

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from arq.connections import RedisSettings
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.models.agent import AgentRun
from app.models.autofix import AutoFixJob
from app.models.client import Client
from app.models.gsc import GscConnection
from app.models.monitoring import TrackedKeyword
from app.modules.agent.pipeline import run_agent_pipeline
from app.modules.autofix.service import refresh_and_maybe_automerge_job, run_autofix_job
from app.modules.gsc.notifications import dispatch_report_notifications
from app.modules.gsc.reports import generate_weekly_report
from app.modules.gsc.sync import sync_gsc_metrics
from app.modules.monitoring.rank_tracker import check_keyword_rank
from app.modules.monitoring.watchdog import run_watchdog_check
from app.modules.spider.service import run_crawl_job

logger = logging.getLogger(__name__)


async def ping_job(ctx: dict) -> str:
    """Health/smoke-test job for the ARQ worker."""
    logger.info("Worker ping_job executed")
    return "pong"


async def execute_crawl_job(ctx: dict, crawl_id: str) -> str:
    """Execute an SEO Spider crawl job asynchronously in the ARQ worker."""
    logger.info("Starting ARQ crawl job %s", crawl_id)
    await run_crawl_job(uuid.UUID(crawl_id))
    return crawl_id


async def execute_agent_run_job(ctx: dict, run_id: str, max_cards: int = 3) -> str:
    """Execute an autonomous discovery & content drafting run in the ARQ worker."""
    logger.info("Starting ARQ agent run %s", run_id)
    await run_agent_pipeline(uuid.UUID(run_id), max_cards=max_cards)
    return run_id


async def sync_all_gsc_job() -> None:
    """Daily scheduled job syncing Google Search Console metrics for active connections."""
    async with async_session_factory() as db:
        conns = (
            (await db.execute(select(GscConnection).where(GscConnection.sync_enabled.is_(True))))
            .scalars()
            .all()
        )
        for conn in conns:
            if not conn.property_url:
                continue
            try:
                rows = await sync_gsc_metrics(db, conn, days=7)
                logger.info("Synced %s GSC rows for client %s", rows, conn.client_id)
            except Exception:
                logger.exception("Failed daily GSC sync for client %s", conn.client_id)


async def generate_weekly_reports_job() -> None:
    """Weekly scheduled job generating reports and dispatching configured notifications."""
    async with async_session_factory() as db:
        clients = (await db.execute(select(Client))).scalars().all()
        for client_obj in clients:
            try:
                report = await generate_weekly_report(db, client_obj, use_ai=True)
                await dispatch_report_notifications(
                    db,
                    report,
                    client_name=client_obj.name,
                    channels=["telegram", "webhook", "email"],
                )
            except Exception:
                logger.exception("Failed weekly report generation for client %s", client_obj.id)


async def run_scheduled_discovery_job() -> None:
    """Periodic job running content discovery across clients with active sources."""
    async with async_session_factory() as db:
        clients = (await db.execute(select(Client))).scalars().all()
        for client_obj in clients:
            run = AgentRun(
                client_id=client_obj.id,
                status="pending",
                current_step="queued",
            )
            db.add(run)
            await db.commit()
            await db.refresh(run)
            try:
                await run_agent_pipeline(run.id, max_cards=2)
            except Exception:
                logger.exception("Scheduled discovery failed for client %s", client_obj.id)


async def run_daily_watchdog_job() -> None:
    """Daily scheduled job checking robots.txt, sitemap.xml, and homepage status per client."""
    async with async_session_factory() as db:
        clients = (await db.execute(select(Client))).scalars().all()
        for client_obj in clients:
            for site in client_obj.sites:
                try:
                    await run_watchdog_check(db, client_obj.id, site.domain, notify=True)
                except Exception:
                    logger.exception("Watchdog check failed for client %s", client_obj.id)


async def run_daily_rank_tracker_job() -> None:
    """Daily scheduled job checking active SERP Rank Tracker keywords."""
    async with async_session_factory() as db:
        keywords = (
            (await db.execute(select(TrackedKeyword).where(TrackedKeyword.is_active.is_(True))))
            .scalars()
            .all()
        )
        for kw in keywords:
            try:
                await check_keyword_rank(db, kw)
                await db.commit()
            except Exception:
                logger.exception("SERP rank check failed for keyword %s", kw.id)


async def execute_autofix_job(ctx: dict, job_id: str) -> str:
    """Execute an AI Auto-Fix GitHub PR job asynchronously in the ARQ worker."""
    logger.info("Starting ARQ autofix job %s", job_id)
    await run_autofix_job(uuid.UUID(job_id))
    return job_id


async def check_autofix_automerge_job() -> None:
    """Periodic job polling open Auto-Fix PRs for CI status & low-risk auto-merge."""
    async with async_session_factory() as db:
        open_jobs = (
            (await db.execute(select(AutoFixJob).where(AutoFixJob.status == "pr_open")))
            .scalars()
            .all()
        )
        for job in open_jobs:
            try:
                await refresh_and_maybe_automerge_job(db, job)
            except Exception:
                logger.exception("AutoFix CI check failed for job %s", job.id)


async def on_startup(ctx: dict) -> None:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(sync_all_gsc_job, "cron", hour=3, minute=0, id="daily_gsc_sync")
    scheduler.add_job(
        generate_weekly_reports_job,
        "cron",
        day_of_week="mon",
        hour=7,
        minute=0,
        id="weekly_gsc_reports",
    )
    scheduler.add_job(
        run_scheduled_discovery_job,
        "cron",
        hour="*/12",
        minute=15,
        id="periodic_agent_discovery",
    )
    scheduler.add_job(
        run_daily_watchdog_job,
        "cron",
        hour=5,
        minute=30,
        id="daily_watchdog_check",
    )
    scheduler.add_job(
        run_daily_rank_tracker_job,
        "cron",
        hour=6,
        minute=0,
        id="daily_rank_tracker",
    )
    scheduler.add_job(
        check_autofix_automerge_job,
        "interval",
        minutes=3,
        id="autofix_ci_automerge",
    )
    scheduler.start()
    ctx["scheduler"] = scheduler
    logger.info("ARQ worker and APScheduler started with GSC & Agent schedules")


async def on_shutdown(ctx: dict) -> None:
    scheduler: AsyncIOScheduler | None = ctx.get("scheduler")
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
    logger.info("ARQ worker and APScheduler stopped")


class WorkerSettings:
    functions = [ping_job, execute_crawl_job, execute_agent_run_job, execute_autofix_job]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
