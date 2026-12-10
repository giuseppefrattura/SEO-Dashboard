import json
import uuid

import httpx
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.agent import ContentCard, DiscoverySource, PublishConnector
from app.models.crawl import CrawledPage, CrawlJob, KeywordGapAnalysis
from app.modules.agent.discovery import discover_from_source
from app.modules.agent.pipeline import run_agent_pipeline
from app.modules.agent.publisher import publish_card


def _build_agent_mock_transport() -> httpx.MockTransport:
    rss_xml = """<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0">
      <channel>
        <title>SEO News Feed</title>
        <item>
          <title>Novita Core Web Vitals 2026 per Ecommerce</title>
          <link>https://news.example.test/core-web-vitals-2026</link>
          <description>Come ottimizzare INP e LCP nei cataloghi ecommerce.</description>
        </item>
      </channel>
    </rss>"""

    article_html = """
    <html>
      <head><title>Novita Core Web Vitals 2026</title></head>
      <body>
        <h1>Novita Core Web Vitals 2026</h1>
        <p>Approfondimento tecnico sull ottimizzazione di INP e LCP nei siti ecommerce moderni.</p>
      </body>
    </html>"""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/feed.xml"):
            return httpx.Response(200, headers={"content-type": "application/xml"}, text=rss_xml)
        if url.endswith("/core-web-vitals-2026"):
            return httpx.Response(200, headers={"content-type": "text/html"}, text=article_html)
        if "/api/chat" in url:
            draft_payload = {
                "title": "Guida Core Web Vitals 2026 per Ecommerce",
                "slug": "guida-core-web-vitals-2026-ecommerce",
                "meta_title": "Core Web Vitals 2026 Ecommerce",
                "meta_description": "Scopri come migliorare INP e LCP sul tuo ecommerce.",
                "structured_fields": {"reading_time": "5 min", "target": "Ecommerce"},
                "markdown_body": (
                    "# Guida Core Web Vitals 2026\n\nOttimizza INP e LCP.\n\n- Misura i dati reali"
                ),
                "tags": ["core web vitals", "ecommerce"],
                "categories": ["Technical SEO"],
                "json_ld": {"@context": "https://schema.org", "@type": "Article"},
            }
            return httpx.Response(
                200,
                json={
                    "message": {"content": json.dumps(draft_payload)},
                    "prompt_eval_count": 210,
                    "eval_count": 140,
                },
            )
        if "/wp-json/wp/v2/posts" in url:
            return httpx.Response(
                201,
                json={
                    "id": 99,
                    "link": "https://blog.acme.test/guida-core-web-vitals-2026-ecommerce",
                },
            )
        if "hooks.agent.test" in url:
            return httpx.Response(200, json={"url": "https://cms.acme.test/cards/1"})
        return httpx.Response(404, text="Not mocked")

    return httpx.MockTransport(handler)


async def test_agent_discovery_pipeline_editorial_queue_and_publishers(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    tmp_path,
    monkeypatch,
) -> None:
    transport = _build_agent_mock_transport()

    # Configure Ollama local LLM in settings
    await client.put(
        "/api/v1/settings",
        headers=auth_headers,
        json={
            "values": {
                "default_llm_provider": "ollama",
                "ollama_base_url": "http://ollama.local:11434",
            }
        },
    )

    # Create client
    c_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Agent Client"},
    )
    assert c_resp.status_code == 201
    client_id = uuid.UUID(c_resp.json()["id"])

    # Seed completed CrawlJob + CrawledPage + KeywordGapAnalysis for internal links & discovery
    crawl = CrawlJob(
        client_id=client_id,
        start_url="https://acme.test/",
        status="completed",
        urls_crawled=1,
    )
    db_session.add(crawl)
    await db_session.flush()
    db_session.add(
        CrawledPage(
            crawl_id=crawl.id,
            url="https://acme.test/ottimizzazione-ecommerce",
            final_url="https://acme.test/ottimizzazione-ecommerce",
            status_code=200,
            title="Ottimizzazione Ecommerce e Performance",
        )
    )
    db_session.add(
        KeywordGapAnalysis(
            crawl_id=crawl.id,
            client_id=client_id,
            competitor_domains=["https://rival.test/"],
            gap_matrix=[
                {
                    "keyword": "schema markup ecommerce",
                    "gap_status": "missing",
                    "competitor_max_score": 0.9,
                    "search_volume": 800,
                    "opportunity_score": 2.4,
                }
            ],
        )
    )
    await db_session.commit()

    # Create RSS source & Spider Gap source & Template
    rss_resp = await client.post(
        "/api/v1/agent/sources",
        headers=auth_headers,
        json={
            "client_id": str(client_id),
            "name": "SEO Feed",
            "source_type": "rss",
            "url_or_query": "https://news.example.test/feed.xml",
            "auto_publish": False,
        },
    )
    assert rss_resp.status_code == 201
    rss_source_id = uuid.UUID(rss_resp.json()["id"])

    gap_src_resp = await client.post(
        "/api/v1/agent/sources",
        headers=auth_headers,
        json={
            "client_id": str(client_id),
            "name": "Spider Gap Signals",
            "source_type": "spider_gap",
            "url_or_query": "",
        },
    )
    assert gap_src_resp.status_code == 201
    gap_source = await db_session.get(DiscoverySource, uuid.UUID(gap_src_resp.json()["id"]))
    assert gap_source is not None
    gap_items = await discover_from_source(db_session, gap_source, transport=transport)
    assert any("Schema Markup Ecommerce" in item.title for item in gap_items)

    tpl_resp = await client.post(
        "/api/v1/agent/templates",
        headers=auth_headers,
        json={
            "client_id": str(client_id),
            "name": "Scheda Guida Ecommerce",
            "schema_type": "Article",
            "fields_schema": [{"name": "reading_time", "type": "string"}],
            "prompt_instructions": "Tono pratico e orientato alla conversione.",
        },
    )
    assert tpl_resp.status_code == 201
    template_id = uuid.UUID(tpl_resp.json()["id"])

    # Create run (prevent background task execution so we drive it explicitly with MockTransport)
    async def _noop(*_args, **_kwargs) -> None:
        return None

    monkeypatch.setattr("app.api.routes.agent._enqueue_agent_run", _noop)
    run_resp = await client.post(
        "/api/v1/agent/runs",
        headers=auth_headers,
        json={
            "client_id": str(client_id),
            "source_id": str(rss_source_id),
            "template_id": str(template_id),
            "max_cards": 2,
        },
    )
    assert run_resp.status_code == 201
    run_id = uuid.UUID(run_resp.json()["id"])

    session_factory = async_sessionmaker(
        bind=db_session.bind,
        expire_on_commit=False,
        class_=AsyncSession,
    )
    await run_agent_pipeline(
        run_id,
        max_cards=2,
        session_factory=session_factory,
        transport=transport,
    )

    # Verify run logs & tokens
    run_detail = await client.get(f"/api/v1/agent/runs/{run_id}", headers=auth_headers)
    assert run_detail.status_code == 200
    run_data = run_detail.json()
    assert run_data["status"] == "completed"
    assert run_data["cards_created"] == 1
    assert run_data["tokens_used"] == 350
    assert len(run_data["logs"]) >= 4

    # Verify SSE run stream
    token = auth_headers["Authorization"].split(" ", 1)[1]
    sse_resp = await client.get(f"/api/v1/agent/runs/{run_id}/stream?token={token}")
    assert sse_resp.status_code == 200
    assert '"status": "completed"' in sse_resp.text

    # Verify deduplication on a second RSS discovery run
    rss_source = await db_session.get(DiscoverySource, rss_source_id)
    assert rss_source is not None
    second_discovery = await discover_from_source(db_session, rss_source, transport=transport)
    assert len(second_discovery) == 0

    # Verify ContentCard in editorial queue + internal link suggestion + editorial transition
    cards_resp = await client.get(
        f"/api/v1/agent/cards?client_id={client_id}", headers=auth_headers
    )
    assert cards_resp.status_code == 200
    cards = cards_resp.json()
    assert len(cards) == 1
    card = cards[0]
    card_id = uuid.UUID(card["id"])
    assert card["status"] == "draft"
    assert card["slug"] == "guida-core-web-vitals-2026-ecommerce"
    assert len(card["internal_links"]) == 1
    assert card["internal_links"][0]["url"] == "https://acme.test/ottimizzazione-ecommerce"

    # Update card status & markdown
    patch_resp = await client.patch(
        f"/api/v1/agent/cards/{card_id}",
        headers=auth_headers,
        json={"status": "approved", "meta_title": "Core Web Vitals 2026 Guida"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "approved"

    # Export Markdown with YAML frontmatter
    md_resp = await client.get(
        f"/api/v1/agent/cards/{card_id}/export-markdown",
        headers=auth_headers,
    )
    assert md_resp.status_code == 200
    assert 'slug: "guida-core-web-vitals-2026-ecommerce"' in md_resp.text

    # Create WordPress, Webhook, and Markdown/Git connectors & test publishing
    wp_resp = await client.post(
        "/api/v1/agent/connectors",
        headers=auth_headers,
        json={
            "client_id": str(client_id),
            "name": "WP Blog",
            "connector_type": "wordpress",
            "endpoint_url": "https://blog.acme.test",
            "credentials": {"username": "editor", "application_password": "app-password"},
        },
    )
    assert wp_resp.status_code == 201
    wp_conn = await db_session.get(PublishConnector, uuid.UUID(wp_resp.json()["id"]))
    card_row = (
        await db_session.execute(select(ContentCard).where(ContentCard.id == card_id))
    ).scalar_one()
    assert wp_conn is not None
    wp_pub = await publish_card(db_session, card_row, wp_conn, transport=transport)
    assert wp_pub["status"] == "published"
    assert wp_pub["published_url"].startswith("https://blog.acme.test/")

    git_resp = await client.post(
        "/api/v1/agent/connectors",
        headers=auth_headers,
        json={
            "client_id": str(client_id),
            "name": "Static Repo",
            "connector_type": "markdown_git",
            "config": {"output_dir": str(tmp_path / "posts")},
        },
    )
    assert git_resp.status_code == 201
    git_conn = await db_session.get(PublishConnector, uuid.UUID(git_resp.json()["id"]))
    assert git_conn is not None
    git_pub = await publish_card(db_session, card_row, git_conn, transport=transport)
    assert (tmp_path / "posts" / f"{card_row.slug}.md").exists()
    assert git_pub["published_url"].endswith(f"{card_row.slug}.md")
