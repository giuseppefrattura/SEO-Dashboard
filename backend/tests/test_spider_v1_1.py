import uuid

import httpx
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.crawl import CrawledPage, CrawlJob
from app.modules.spider.crawler import AsyncSpider, CrawlConfig
from app.modules.spider.diff import compute_crawl_diff


async def test_spider_optional_js_renderer_and_fallback() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        html = "<html><head><title>SSR Shell</title></head><body><div id='app'></div></body></html>"
        return httpx.Response(200, headers={"content-type": "text/html"}, text=html)

    async def fake_renderer(url: str, wait_ms: int = 1500) -> str:
        return (
            "<html><head><title>Hydrated SPA Title</title></head>"
            "<body><h1>Rendered Heading</h1><p>Dynamic SPA content loaded.</p></body></html>"
        )

    spider = AsyncSpider(
        "https://spa.example.com/",
        config=CrawlConfig(max_urls=5, render_js=True, js_wait_ms=100),
        transport=httpx.MockTransport(handler),
        js_renderer=fake_renderer,
    )
    pages = await spider.crawl()

    assert len(pages) == 1
    assert pages[0].rendered_with_js is True
    assert pages[0].parsed.title == "Hydrated SPA Title"

    # Graceful fallback to raw HTML if JS renderer fails
    async def failing_renderer(url: str, wait_ms: int = 1500) -> str:
        raise RuntimeError("Playwright not installed")

    spider_fallback = AsyncSpider(
        "https://spa.example.com/",
        config=CrawlConfig(max_urls=5, render_js=True),
        transport=httpx.MockTransport(handler),
        js_renderer=failing_renderer,
    )
    fallback_pages = await spider_fallback.crawl()

    assert fallback_pages[0].rendered_with_js is False
    assert fallback_pages[0].parsed.title == "SSR Shell"


async def test_crawl_diff_endpoint_and_deltas(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    c_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Diff Client"},
    )
    client_id = uuid.UUID(c_resp.json()["id"])

    baseline = CrawlJob(
        client_id=client_id,
        start_url="https://diff.test/",
        status="completed",
        urls_crawled=2,
    )
    db_session.add(baseline)
    await db_session.flush()
    db_session.add_all(
        [
            CrawledPage(
                crawl_id=baseline.id,
                url="https://diff.test/",
                final_url="https://diff.test/",
                status_code=200,
                title="Home V1",
            ),
            CrawledPage(
                crawl_id=baseline.id,
                url="https://diff.test/old",
                final_url="https://diff.test/old",
                status_code=200,
            ),
        ]
    )

    current = CrawlJob(
        client_id=baseline.client_id,
        start_url="https://diff.test/",
        status="completed",
        urls_crawled=2,
    )
    db_session.add(current)
    await db_session.flush()
    db_session.add_all(
        [
            CrawledPage(
                crawl_id=current.id,
                url="https://diff.test/",
                final_url="https://diff.test/",
                status_code=404,
                title="Home V2",
                is_noindex=True,
            ),
            CrawledPage(
                crawl_id=current.id,
                url="https://diff.test/new",
                final_url="https://diff.test/new",
                status_code=200,
                rendered_with_js=True,
            ),
        ]
    )
    await db_session.commit()

    diff = await compute_crawl_diff(db_session, current.id)
    assert diff["baseline_crawl_id"] == str(baseline.id)
    assert diff["has_baseline"] is True
    assert diff["new_urls"] == ["https://diff.test/new"]
    assert diff["removed_urls"] == ["https://diff.test/old"]
    assert diff["new_4xx_5xx"] == [
        {"url": "https://diff.test/", "previous_status": 200, "current_status": 404}
    ]
    assert diff["changed_titles"] == [
        {"url": "https://diff.test/", "previous": "Home V1", "current": "Home V2"}
    ]
    assert diff["newly_noindexed"] == ["https://diff.test/"]

    api_resp = await client.get(
        f"/api/v1/spider/crawls/{current.id}/diff?baseline_crawl_id={baseline.id}",
        headers=auth_headers,
    )
    assert api_resp.status_code == 200
    assert api_resp.json()["summary"]["new_urls"] == 1
    assert api_resp.json()["summary"]["new_4xx_5xx"] == 1
