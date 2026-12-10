import os


class PlaywrightUnavailableError(RuntimeError):
    """Raised when Playwright JS rendering is requested but not installed."""


async def render_page_js(
    url: str,
    wait_ms: int = 1500,
    timeout_ms: int = 20000,
) -> str:
    """Render a URL in headless Chromium via Playwright and return final HTML."""
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise PlaywrightUnavailableError(
            "Playwright non installato. Installa `pip install '.[js]'` e chromium."
        ) from exc

    ws_url = os.environ.get("PLAYWRIGHT_WS_URL", "").strip()
    async with async_playwright() as p:
        if ws_url:
            browser = await p.chromium.connect(ws_url)
        else:
            browser = await p.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            if wait_ms > 0:
                await page.wait_for_timeout(wait_ms)
            return await page.content()
        finally:
            await browser.close()
