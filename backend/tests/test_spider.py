import uuid

import httpx
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.crawl import CrawlJob
from app.modules.spider.service import run_crawl_job, run_keyword_gap

LONG_ARTICLE_A = (
    "ottimizzazione tecnica seo per siti web aziendali e ecommerce moderni "
    "analisi struttura url canonical sitemap xml velocita caricamento ttfb "
    "struttura intestazioni h1 h2 link interni e dati strutturati json ld "
    "monitoraggio continuo search console per scoprire nuove opportunita organiche "
    "strategie avanzate di content marketing e architettura informativa efficace "
    "per aumentare il traffico organico qualificato sui motori di ricerca nel tempo"
)

LONG_ARTICLE_NEAR = (
    "ottimizzazione tecnica seo per siti web aziendali e ecommerce moderni "
    "analisi struttura url canonical sitemap xml velocita caricamento ttfb "
    "struttura intestazioni h1 h2 link interni e dati strutturati json ld "
    "monitoraggio continuo search console per scoprire nuove opportunita organiche "
    "strategie avanzate di content marketing e architettura informativa digitale "
    "per aumentare il traffico organico qualificato sui motori di ricerca nel tempo"
)

CANNIBAL_BODY_1 = " ".join(
    ["guida completa audit tecnico seo e checklist crawl siti ecommerce"] * 35
)
CANNIBAL_BODY_2 = " ".join(
    ["audit tecnico seo avanzato strumenti analisi crawler ecommerce"] * 35
)

COMPETITOR_HOME = f"""
<html>
  <head>
    <title>Guida Core Web Vitals e Schema Markup Avanzato</title>
    <meta name="description" content="Approfondimento su Core Web Vitals e dati strutturati." />
  </head>
  <body>
    <h1>Core Web Vitals e Schema Markup</h1>
    <p>{"core web vitals lcp inp cls schema markup dati strutturati " * 40}</p>
    <a href="/ottimizzazione-immagini">Immagini</a>
  </body>
</html>
"""

COMPETITOR_IMAGES = f"""
<html>
  <head><title>Ottimizzazione Immagini WebP AVIF</title></head>
  <body>
    <h1>Ottimizzazione Immagini WebP AVIF</h1>
    <p>{"compressione immagini webp avif lazy loading performance seo " * 40}</p>
  </body>
</html>
"""


def _build_mock_transport() -> httpx.MockTransport:
    pages: dict[str, tuple[int, dict[str, str], str]] = {
        "https://example.test/robots.txt": (
            200,
            {"content-type": "text/plain"},
            "User-agent: *\nDisallow: /private\n",
        ),
        "https://example.test/sitemap.xml": (
            200,
            {"content-type": "application/xml"},
            """<?xml version="1.0" encoding="UTF-8"?>
            <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
              <url><loc>https://example.test/</loc></url>
              <url><loc>https://example.test/orphan</loc></url>
            </urlset>""",
        ),
        "https://example.test/": (
            200,
            {"content-type": "text/html"},
            """
            <html>
              <head>
                <title>Home Example SEO Dashboard Test</title>
                <meta name="description" content="Descrizione home page di test." />
                <link rel="canonical" href="https://example.test/" />
                <script type="application/ld+json">{"@type": "Organization"}</script>
              </head>
              <body>
                <h1>Home Principale</h1>
                <p>Benvenuti nel portale principale dedicato alla consulenza e analisi digitale.</p>
                <img src="/logo.png" alt="Logo" />
                <img src="/banner.png" />
                <a href="/dup-1">Dup 1</a>
                <a href="/dup-2">Dup 2</a>
                <a href="/near-dup">Near Dup</a>
                <a href="/broken-link">Broken</a>
                <a href="/old-chain">Redirect Chain</a>
                <a href="/thin-page">Thin</a>
                <a href="/cannibal-1">Cannibal 1</a>
                <a href="/cannibal-2">Cannibal 2</a>
                <a href="/private">Private Blocked</a>
                <a href="https://external.test/partner">External</a>
              </body>
            </html>
            """,
        ),
        "https://example.test/dup-1": (
            200,
            {"content-type": "text/html"},
            f"""
            <html>
              <head>
                <title>Articolo Duplicato</title>
                <meta name="description" content="Meta duplicata." />
              </head>
              <body><h1>Titolo Identico</h1><p>{LONG_ARTICLE_A}</p></body>
            </html>
            """,
        ),
        "https://example.test/dup-2": (
            200,
            {"content-type": "text/html"},
            f"""
            <html>
              <head>
                <title>Articolo Duplicato</title>
                <meta name="description" content="Meta duplicata." />
              </head>
              <body><h1>Titolo Identico</h1><p>{LONG_ARTICLE_A}</p></body>
            </html>
            """,
        ),
        "https://example.test/near-dup": (
            200,
            {"content-type": "text/html"},
            f"""
            <html>
              <head><title>Quasi Duplicato</title></head>
              <body><h1>Titolo Identico</h1><p>{LONG_ARTICLE_NEAR}</p></body>
            </html>
            """,
        ),
        "https://example.test/orphan": (
            200,
            {"content-type": "text/html"},
            """
            <html>
              <head><title>Pagina Orfana dalla Sitemap</title></head>
              <body><h1>Orfana</h1><h1>Secondo H1</h1><p>Testo breve orfano.</p></body>
            </html>
            """,
        ),
        "https://example.test/thin-page": (
            200,
            {"content-type": "text/html"},
            """
            <html>
              <head><meta name="robots" content="index,follow" /></head>
              <body><p>Contenuto molto corto senza title e senza h1.</p></body>
            </html>
            """,
        ),
        "https://example.test/cannibal-1": (
            200,
            {"content-type": "text/html"},
            f"""
            <html>
              <head><title>Audit Tecnico SEO</title></head>
              <body><h1>Audit Tecnico SEO</h1><p>{CANNIBAL_BODY_1}</p></body>
            </html>
            """,
        ),
        "https://example.test/cannibal-2": (
            200,
            {"content-type": "text/html"},
            f"""
            <html>
              <head><title>Audit Tecnico SEO Guida</title></head>
              <body><h1>Audit Tecnico SEO</h1><p>{CANNIBAL_BODY_2}</p></body>
            </html>
            """,
        ),
        "https://example.test/broken-link": (404, {"content-type": "text/html"}, "Not Found"),
        "https://example.test/old-chain": (
            301,
            {"location": "https://example.test/mid-chain"},
            "",
        ),
        "https://example.test/mid-chain": (
            302,
            {"location": "https://example.test/final-target"},
            "",
        ),
        "https://example.test/final-target": (
            200,
            {"content-type": "text/html", "x-robots-tag": "noindex"},
            "<html><head><title>Final</title></head><body><h1>Final</h1></body></html>",
        ),
        "https://example.test/private": (
            200,
            {"content-type": "text/html"},
            "<html><head><title>Private</title></head><body>Private</body></html>",
        ),
        # Mock competitor site
        "https://competitor.test/robots.txt": (404, {"content-type": "text/plain"}, ""),
        "https://competitor.test/": (200, {"content-type": "text/html"}, COMPETITOR_HOME),
        "https://competitor.test/ottimizzazione-immagini": (
            200,
            {"content-type": "text/html"},
            COMPETITOR_IMAGES,
        ),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in pages:
            status_code, headers, body = pages[url]
            return httpx.Response(status_code, headers=headers, text=body, request=request)
        return httpx.Response(404, headers={"content-type": "text/html"}, text="Missing")

    return httpx.MockTransport(handler)


async def test_full_spider_crawl_duplicates_keyword_gap_and_api(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    monkeypatch,
) -> None:
    # 1. Create a client
    client_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Spider Test Client"},
    )
    assert client_resp.status_code == 201
    client_id = uuid.UUID(client_resp.json()["id"])

    # 2. Avoid actually spawning background worker during POST /crawls; test job creation
    monkeypatch.setattr("app.api.routes.spider._enqueue_crawl", lambda *_args, **_kwargs: _noop())

    create_resp = await client.post(
        "/api/v1/spider/crawls",
        headers=auth_headers,
        json={
            "client_id": str(client_id),
            "start_url": "https://example.test/",
            "config": {
                "max_urls": 50,
                "max_depth": 3,
                "rate_limit_rps": 50.0,
                "respect_robots": True,
                "use_sitemap": True,
                "similarity_threshold": 0.80,
            },
        },
    )
    assert create_resp.status_code == 201
    crawl_id = uuid.UUID(create_resp.json()["id"])

    # 3. Execute crawl job using MockTransport and a session factory bound to db_session's engine
    session_factory = async_sessionmaker(
        bind=db_session.bind,
        expire_on_commit=False,
        class_=AsyncSession,
    )
    transport = _build_mock_transport()
    await run_crawl_job(crawl_id, session_factory=session_factory, transport=transport)

    # 4. Verify crawl job summary
    job_resp = await client.get(f"/api/v1/spider/crawls/{crawl_id}", headers=auth_headers)
    assert job_resp.status_code == 200
    job_data = job_resp.json()
    assert job_data["status"] == "completed"
    assert job_data["urls_crawled"] >= 10
    assert job_data["issues_critical"] > 0
    assert job_data["issues_warning"] > 0
    assert job_data["duplicate_clusters_count"] >= 2

    # 5. Verify robots.txt blocked /private
    pages_resp = await client.get(f"/api/v1/spider/crawls/{crawl_id}/pages", headers=auth_headers)
    assert pages_resp.status_code == 200
    urls = {p["url"] for p in pages_resp.json()["items"]}
    assert "https://example.test/private" not in urls
    assert "https://example.test/orphan" in urls

    # Filter orphan pages
    orphan_resp = await client.get(
        f"/api/v1/spider/crawls/{crawl_id}/pages?only_orphan=true",
        headers=auth_headers,
    )
    orphan_urls = {p["url"] for p in orphan_resp.json()["items"]}
    assert "https://example.test/orphan" in orphan_urls

    # Filter noindex pages (via X-Robots-Tag)
    noindex_resp = await client.get(
        f"/api/v1/spider/crawls/{crawl_id}/pages?only_noindex=true",
        headers=auth_headers,
    )
    noindex_urls = {p["url"] for p in noindex_resp.json()["items"]}
    assert "https://example.test/old-chain" in noindex_urls

    # 6. Verify technical issues
    issues_resp = await client.get(f"/api/v1/spider/crawls/{crawl_id}/issues", headers=auth_headers)
    assert issues_resp.status_code == 200
    counts_by_code = issues_resp.json()["counts_by_code"]
    assert "HTTP_4XX" in counts_by_code
    assert "BROKEN_INTERNAL_LINK" in counts_by_code
    assert "MISSING_TITLE" in counts_by_code
    assert "REDIRECT_CHAIN" in counts_by_code
    assert "MULTIPLE_H1" in counts_by_code
    assert "ORPHAN_PAGE" in counts_by_code
    assert "EXACT_DUPLICATE" in counts_by_code
    assert "KEYWORD_CANNIBALIZATION" in counts_by_code

    # 7. Verify exact & near duplicate clusters
    dup_resp = await client.get(
        f"/api/v1/spider/crawls/{crawl_id}/duplicates",
        headers=auth_headers,
    )
    assert dup_resp.status_code == 200
    clusters = dup_resp.json()
    cluster_types = {c["cluster_type"] for c in clusters}
    assert "exact" in cluster_types
    assert "near" in cluster_types

    # 8. Verify Keyword Gap against mock competitor + CSV import
    crawl_row = await db_session.get(CrawlJob, crawl_id)
    assert crawl_row is not None
    gap_record = await run_keyword_gap(
        db=db_session,
        crawl=crawl_row,
        competitor_domains=["https://competitor.test/"],
        csv_text="keyword,competitor,volume\nseo locale milano,csv-export,1200\n",
        transport=transport,
    )
    assert gap_record.id is not None

    gap_resp = await client.get(
        f"/api/v1/spider/crawls/{crawl_id}/keyword-gap",
        headers=auth_headers,
    )
    assert gap_resp.status_code == 200
    gap_data = gap_resp.json()
    missing_kws = {
        row["keyword"] for row in gap_data["gap_matrix"] if row["gap_status"] == "missing"
    }
    assert "seo locale milano" in missing_kws
    assert any("core web vitals" in kw or "webp" in kw for kw in missing_kws)
    assert any(
        "audit" in c["keyword"]
        and {"https://example.test/cannibal-1", "https://example.test/cannibal-2"}.issubset(
            set(c["urls"])
        )
        for c in gap_data["cannibalization"]
    )
    assert len(gap_data["thin_content_opportunities"]) >= 1

    # 9. Verify SSE stream emits completed event
    token = auth_headers["Authorization"].split(" ", 1)[1]
    sse_resp = await client.get(f"/api/v1/spider/crawls/{crawl_id}/stream?token={token}")
    assert sse_resp.status_code == 200
    assert "text/event-stream" in sse_resp.headers["content-type"]
    assert '"status": "completed"' in sse_resp.text

    # 10. Verify CSV and JSON export
    csv_export = await client.get(
        f"/api/v1/spider/crawls/{crawl_id}/export?format=csv&section=pages",
        headers=auth_headers,
    )
    assert csv_export.status_code == 200
    assert "text/csv" in csv_export.headers["content-type"]
    assert "https://example.test/" in csv_export.text

    json_export = await client.get(
        f"/api/v1/spider/crawls/{crawl_id}/export?format=json&section=issues",
        headers=auth_headers,
    )
    assert json_export.status_code == 200
    assert "application/json" in json_export.headers["content-type"]
    assert "HTTP_4XX" in json_export.text


async def _noop() -> None:
    return None
