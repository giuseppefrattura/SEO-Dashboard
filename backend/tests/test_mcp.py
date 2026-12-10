import json
import uuid
from datetime import date

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_value
from app.models.agent import ContentCard
from app.models.crawl import CrawlIssue, CrawlJob, DuplicateCluster, KeywordGapAnalysis
from app.models.gsc import GscConnection, GscMetric, WeeklyReport
from app.models.setting import AppSetting


async def test_mcp_toggle_auth_and_tools(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    # 1. MCP is disabled by default -> 503 Service Unavailable
    disabled_resp = await client.post(
        "/api/v1/mcp",
        headers=auth_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert disabled_resp.status_code == 503

    disabled_get = await client.get("/api/v1/mcp", headers=auth_headers)
    assert disabled_get.status_code == 503

    # 2. Admin can check status, enable MCP, and rotate MCP API key
    status_resp = await client.get("/api/v1/mcp/status", headers=auth_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["enabled"] is False
    assert len(status_resp.json()["tools"]) == 18

    toggle_resp = await client.put(
        "/api/v1/mcp/toggle",
        headers=auth_headers,
        json={"enabled": True},
    )
    assert toggle_resp.status_code == 200
    assert toggle_resp.json()["enabled"] is True

    key_resp = await client.post("/api/v1/mcp/api-key/rotate", headers=auth_headers)
    assert key_resp.status_code == 200
    mcp_key = key_resp.json()["api_key"]
    assert mcp_key.startswith("seomcp_")

    # Verify stored API key is encrypted in DB
    stored_row = await db_session.get(AppSetting, "mcp_api_key")
    assert stored_row is not None
    assert stored_row.value != mcp_key
    assert decrypt_value(stored_row.value) == mcp_key

    # 3. Missing or invalid key -> 401
    unauth_resp = await client.post(
        "/api/v1/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert unauth_resp.status_code == 401

    bad_key_resp = await client.post(
        "/api/v1/mcp",
        headers={"X-MCP-API-Key": "wrong-key"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert bad_key_resp.status_code == 401

    # 4. Seed client, crawl, GSC, report, and content card data
    c_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "MCP Client"},
    )
    assert c_resp.status_code == 201
    client_id = uuid.UUID(c_resp.json()["id"])

    crawl = CrawlJob(
        client_id=client_id,
        start_url="https://mcp.test/",
        status="completed",
        urls_crawled=5,
        issues_critical=1,
        duplicate_clusters_count=1,
    )
    db_session.add(crawl)
    await db_session.flush()
    db_session.add(
        CrawlIssue(
            crawl_id=crawl.id,
            url="https://mcp.test/404",
            code="HTTP_4XX",
            severity="critical",
            message="Not found",
        )
    )
    db_session.add(
        DuplicateCluster(
            crawl_id=crawl.id,
            cluster_type="exact",
            similarity=1.0,
            canonical_candidate_url="https://mcp.test/a",
            urls=["https://mcp.test/a", "https://mcp.test/b"],
            size=2,
        )
    )
    db_session.add(
        KeywordGapAnalysis(
            crawl_id=crawl.id,
            client_id=client_id,
            competitor_domains=["https://rival.test/"],
            gap_matrix=[{"keyword": "seo mcp", "gap_status": "missing"}],
        )
    )

    conn = GscConnection(client_id=client_id, property_url="sc-domain:mcp.test")
    db_session.add(conn)
    await db_session.flush()
    db_session.add(
        GscMetric(
            connection_id=conn.id,
            client_id=client_id,
            metric_date=date(2026, 12, 8),
            query="seo mcp server",
            page="https://mcp.test/",
            device="DESKTOP",
            country="ita",
            clicks=12,
            impressions=200,
            ctr=0.06,
            position=7.5,
        )
    )
    db_session.add(
        WeeklyReport(
            client_id=client_id,
            period_start=date(2026, 12, 2),
            period_end=date(2026, 12, 8),
            previous_start=date(2026, 11, 25),
            previous_end=date(2026, 12, 1),
            ai_executive_summary="Ottima crescita settimanale.",
            action_items=["Ottimizzare title"],
        )
    )
    db_session.add(
        ContentCard(
            client_id=client_id,
            status="draft",
            title="Scheda MCP Test",
            slug="scheda-mcp-test",
            meta_title="Scheda MCP",
            meta_description="Descrizione scheda MCP",
            markdown_body="# Scheda MCP",
        )
    )
    await db_session.commit()

    mcp_headers = {"X-MCP-API-Key": mcp_key}

    # 5. Initialize, ping, tools/list, and notification 202
    init_resp = await client.post(
        "/api/v1/mcp",
        headers=mcp_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
    )
    assert init_resp.status_code == 200
    assert init_resp.json()["result"]["serverInfo"]["name"] == "seo-dashboard-mcp"

    notif_resp = await client.post(
        "/api/v1/mcp",
        headers=mcp_headers,
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert notif_resp.status_code == 202

    # Test Bearer auth with MCP API key as well
    list_resp = await client.post(
        "/api/v1/mcp",
        headers={"Authorization": f"Bearer {mcp_key}"},
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    )
    assert list_resp.status_code == 200
    tool_names = {t["name"] for t in list_resp.json()["result"]["tools"]}
    assert "list_clients" in tool_names
    assert "get_crawl_summary" in tool_names
    assert "get_gsc_dashboard" in tool_names
    assert "list_content_cards" in tool_names

    # 6. Call MCP tools across all modules
    calls = [
        ("list_clients", {}),
        ("list_crawls", {"client_id": str(client_id)}),
        ("get_crawl_summary", {"crawl_id": str(crawl.id)}),
        ("get_crawl_issues", {"crawl_id": str(crawl.id)}),
        ("get_duplicate_clusters", {"crawl_id": str(crawl.id)}),
        ("get_keyword_gap", {"crawl_id": str(crawl.id)}),
        ("get_gsc_dashboard", {"client_id": str(client_id), "days": 28}),
        ("get_gsc_opportunities", {"client_id": str(client_id), "days": 28}),
        ("get_gsc_problems", {"client_id": str(client_id), "days": 28}),
        ("list_weekly_reports", {"client_id": str(client_id)}),
        ("list_content_cards", {"client_id": str(client_id), "status": "draft"}),
        ("get_crawl_diff", {"crawl_id": str(crawl.id)}),
        ("get_ai_visibility", {"client_id": str(client_id)}),
        ("get_watchdog_alerts", {"client_id": str(client_id)}),
        ("get_pagespeed_history", {"client_id": str(client_id)}),
        ("get_rank_tracker_summary", {"client_id": str(client_id)}),
        ("list_autofix_jobs", {"client_id": str(client_id)}),
    ]
    for idx, (tool_name, args) in enumerate(calls, 10):
        resp = await client.post(
            "/api/v1/mcp",
            headers=mcp_headers,
            json={
                "jsonrpc": "2.0",
                "id": idx,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": args},
            },
        )
        assert resp.status_code == 200
        res = resp.json()["result"]
        assert res["isError"] is False
        parsed_text = json.loads(res["content"][0]["text"])
        assert isinstance(parsed_text, dict)

    # Verify SSE endpoint works when enabled
    sse_resp = await client.get("/api/v1/mcp", headers=mcp_headers)
    assert sse_resp.status_code == 200
    assert "text/event-stream" in sse_resp.headers["content-type"]
    assert "seo-dashboard-mcp" in sse_resp.text

    # 7. Disabling MCP blocks requests immediately
    disable_resp = await client.put(
        "/api/v1/mcp/toggle",
        headers=auth_headers,
        json={"enabled": False},
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["enabled"] is False

    blocked_again = await client.post(
        "/api/v1/mcp",
        headers=mcp_headers,
        json={"jsonrpc": "2.0", "id": 99, "method": "tools/list"},
    )
    assert blocked_again.status_code == 503
