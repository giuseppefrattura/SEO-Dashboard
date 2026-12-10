import logging
import uuid

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from arq.connections import RedisSettings

from app.core.config import get_settings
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


async def on_startup(ctx: dict) -> None:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.start()
    ctx["scheduler"] = scheduler
    logger.info("ARQ worker and APScheduler started")


async def on_shutdown(ctx: dict) -> None:
    scheduler: AsyncIOScheduler | None = ctx.get("scheduler")
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
    logger.info("ARQ worker and APScheduler stopped")


class WorkerSettings:
    functions = [ping_job, execute_crawl_job]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
