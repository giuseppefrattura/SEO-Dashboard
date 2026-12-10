import asyncio
import time
import xml.etree.ElementTree as ET
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.modules.spider.parser import ParsedPage, normalize_url, parse_html
from app.modules.spider.renderer import render_page_js

USER_AGENT = "SEODashboardSpider/1.0 (+https://github.com/giuseppefrattura/SEO-Dashboard)"


@dataclass
class CrawlConfig:
    max_urls: int = 100
    max_depth: int = 4
    rate_limit_rps: float = 5.0
    respect_robots: bool = True
    use_sitemap: bool = True
    similarity_threshold: float = 0.85
    timeout_seconds: float = 15.0
    render_js: bool = False
    js_wait_ms: int = 1500


@dataclass
class RawCrawledPage:
    url: str
    final_url: str
    depth: int
    discovered_from: str
    status_code: int
    ttfb_ms: float
    redirect_chain: list[dict] = field(default_factory=list)
    parsed: ParsedPage = field(default_factory=ParsedPage)
    rendered_with_js: bool = False


ProgressCallback = Callable[[int, int, str], Awaitable[None]]
JsRenderer = Callable[[str, int], Awaitable[str]]


class AsyncSpider:
    """Asynchronous breadth-first technical SEO crawler built on httpx + selectolax."""

    def __init__(
        self,
        start_url: str,
        config: CrawlConfig | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        js_renderer: JsRenderer | None = None,
    ) -> None:
        normalized_seed = normalize_url(start_url)
        if normalized_seed is None:
            raise ValueError(f"Invalid start URL: {start_url}")
        self.start_url = normalized_seed
        self.base_host = urlparse(normalized_seed).netloc.lower()
        self.base_origin = f"{urlparse(normalized_seed).scheme}://{self.base_host}"
        self.config = config or CrawlConfig()
        self.transport = transport
        self.js_renderer = js_renderer
        self._last_request_ts = 0.0

    async def _throttle(self) -> None:
        if self.config.rate_limit_rps <= 0:
            return
        min_interval = 1.0 / self.config.rate_limit_rps
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < min_interval:
            await asyncio.sleep(min_interval - elapsed)
        self._last_request_ts = time.monotonic()

    async def _fetch_robots(self, client: httpx.AsyncClient) -> RobotFileParser | None:
        if not self.config.respect_robots:
            return None
        robots_url = f"{self.base_origin}/robots.txt"
        try:
            resp = await client.get(robots_url)
            if resp.status_code == 200:
                parser = RobotFileParser()
                parser.parse(resp.text.splitlines())
                return parser
        except Exception:
            return None
        return None

    async def _fetch_sitemap_urls(self, client: httpx.AsyncClient) -> list[str]:
        if not self.config.use_sitemap:
            return []
        sitemap_url = f"{self.base_origin}/sitemap.xml"
        discovered: list[str] = []
        await self._collect_sitemap(client, sitemap_url, discovered, depth=0)
        return discovered

    async def _collect_sitemap(
        self,
        client: httpx.AsyncClient,
        sitemap_url: str,
        discovered: list[str],
        depth: int,
    ) -> None:
        if depth > 1 or len(discovered) >= self.config.max_urls:
            return
        try:
            resp = await client.get(sitemap_url)
            if resp.status_code != 200:
                return
            root = ET.fromstring(resp.text)
        except Exception:
            return

        tag_lower = root.tag.lower()
        if tag_lower.endswith("sitemapindex"):
            for loc in root.iter():
                if loc.tag.lower().endswith("loc") and loc.text:
                    await self._collect_sitemap(client, loc.text.strip(), discovered, depth + 1)
        else:
            for loc in root.iter():
                if loc.tag.lower().endswith("loc") and loc.text:
                    norm = normalize_url(loc.text.strip())
                    if norm and urlparse(norm).netloc.lower() == self.base_host:
                        discovered.append(norm)
                        if len(discovered) >= self.config.max_urls:
                            break

    async def _fetch_with_redirects(
        self,
        client: httpx.AsyncClient,
        url: str,
    ) -> tuple[httpx.Response | None, list[dict], float]:
        chain: list[dict] = []
        current_url = url
        start_ts = time.perf_counter()
        first_ttfb_ms = 0.0

        for hop in range(10):
            await self._throttle()
            hop_start = time.perf_counter()
            response = await client.get(current_url, follow_redirects=False)
            if hop == 0:
                first_ttfb_ms = round((time.perf_counter() - hop_start) * 1000, 2)

            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location")
                if not location:
                    return response, chain, first_ttfb_ms
                next_url = normalize_url(location, current_url)
                chain.append(
                    {
                        "url": current_url,
                        "status_code": response.status_code,
                        "location": next_url or location,
                    }
                )
                if not next_url:
                    return response, chain, first_ttfb_ms
                current_url = next_url
                continue

            total_ms = first_ttfb_ms or round((time.perf_counter() - start_ts) * 1000, 2)
            return response, chain, total_ms

        return None, chain, round((time.perf_counter() - start_ts) * 1000, 2)

    async def crawl(self, on_progress: ProgressCallback | None = None) -> list[RawCrawledPage]:
        client_kwargs: dict = {
            "headers": {"User-Agent": USER_AGENT},
            "timeout": httpx.Timeout(self.config.timeout_seconds),
        }
        if self.transport is not None:
            client_kwargs["transport"] = self.transport

        results: list[RawCrawledPage] = []
        visited: set[str] = set()
        queued: set[str] = {self.start_url}
        queue: deque[tuple[str, int, str]] = deque([(self.start_url, 0, "seed")])

        async with httpx.AsyncClient(**client_kwargs) as client:
            robots = await self._fetch_robots(client)
            sitemap_urls = await self._fetch_sitemap_urls(client)
            for sm_url in sitemap_urls:
                if sm_url not in queued:
                    queued.add(sm_url)
                    queue.append((sm_url, 1, "sitemap"))

            while queue and len(results) < self.config.max_urls:
                url, depth, discovered_from = queue.popleft()
                if url in visited:
                    continue
                if robots is not None and not robots.can_fetch(USER_AGENT, url):
                    continue
                visited.add(url)

                try:
                    response, redirect_chain, ttfb_ms = await self._fetch_with_redirects(
                        client, url
                    )
                except Exception:
                    results.append(
                        RawCrawledPage(
                            url=url,
                            final_url=url,
                            depth=depth,
                            discovered_from=discovered_from,
                            status_code=0,
                            ttfb_ms=0.0,
                        )
                    )
                    if on_progress:
                        await on_progress(len(results), len(queued), url)
                    continue

                if response is None:
                    results.append(
                        RawCrawledPage(
                            url=url,
                            final_url=url,
                            depth=depth,
                            discovered_from=discovered_from,
                            status_code=0,
                            ttfb_ms=ttfb_ms,
                            redirect_chain=redirect_chain,
                        )
                    )
                    if on_progress:
                        await on_progress(len(results), len(queued), url)
                    continue

                final_url = str(response.url)
                content_type = (response.headers.get("content-type") or "").lower()
                is_html = "text/html" in content_type or "application/xhtml+xml" in content_type
                html_body = response.text
                rendered_js = False

                if self.config.render_js and is_html and response.status_code < 400:
                    renderer_fn = self.js_renderer or render_page_js
                    try:
                        html_body = await renderer_fn(final_url, self.config.js_wait_ms)
                        rendered_js = True
                    except Exception:
                        html_body = response.text
                        rendered_js = False

                parsed = (
                    parse_html(
                        html_body,
                        final_url,
                        headers={k.lower(): v for k, v in response.headers.items()},
                    )
                    if is_html and response.status_code < 400
                    else ParsedPage()
                )

                results.append(
                    RawCrawledPage(
                        url=url,
                        final_url=final_url,
                        depth=depth,
                        discovered_from=discovered_from,
                        status_code=response.status_code,
                        ttfb_ms=ttfb_ms,
                        redirect_chain=redirect_chain,
                        parsed=parsed,
                        rendered_with_js=rendered_js,
                    )
                )

                if depth < self.config.max_depth and not parsed.is_nofollow:
                    for link in parsed.internal_links:
                        if link not in visited and link not in queued:
                            queued.add(link)
                            queue.append((link, depth + 1, "crawl"))

                if on_progress:
                    await on_progress(len(results), len(queued), url)

        return results
