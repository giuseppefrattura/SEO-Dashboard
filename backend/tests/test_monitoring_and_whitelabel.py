import uuid
from datetime import date

import httpx
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gsc import WeeklyReport
from app.modules.monitoring.ai_visibility import run_ai_visibility_audit
from app.modules.monitoring.pagespeed import run_pagespeed_check
from app.modules.monitoring.watchdog import run_watchdog_check


async def test_pagespeed_ai_visibility_watchdog_and_whitelabel_share(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    c_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Monitor Co", "domain": "https://monitor.test"},
    )
    assert c_resp.status_code == 201
    client_id = uuid.UUID(c_resp.json()["id"])

    # 1. CWV / PageSpeed Insights
    psi_payload = {
        "lighthouseResult": {
            "lighthouseVersion": "12.0.0",
            "finalUrl": "https://monitor.test/",
            "categories": {
                "performance": {"score": 0.91},
                "seo": {"score": 0.98},
                "accessibility": {"score": 0.89},
            },
            "audits": {
                "largest-contentful-paint": {"numericValue": 1850.0},
                "interaction-to-next-paint": {"numericValue": 110.0},
                "cumulative-layout-shift": {"numericValue": 0.04},
                "first-contentful-paint": {"numericValue": 900.0},
                "server-response-time": {"numericValue": 180.0},
            },
        }
    }
    snap = await run_pagespeed_check(
        db_session,
        client_id,
        "https://monitor.test/",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=psi_payload)),
    )
    assert snap.performance_score == 91
    assert snap.lcp_ms == 1850.0
    assert snap.cls == 0.04

    psi_hist = await client.get(
        f"/api/v1/monitoring/pagespeed/history?client_id={client_id}",
        headers=auth_headers,
    )
    assert psi_hist.status_code == 200
    assert len(psi_hist.json()) == 1

    # 2. AI Visibility / GEO Audit
    def ai_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200,
                text="User-agent: GPTBot\nAllow: /\nUser-agent: ClaudeBot\nDisallow: /\n",
            )
        if request.url.path == "/llms.txt":
            return httpx.Response(
                200,
                text=(
                    "# Monitor Co Documentation\n\n"
                    "## Key Resources\n"
                    "- https://monitor.test/docs\n"
                    "- Comprehensive technical SEO & telemetry handbook for developers.\n"
                ),
            )
        return httpx.Response(404)

    audit = await run_ai_visibility_audit(
        db_session,
        client_id=client_id,
        domain="https://monitor.test",
        brand_name="Monitor Co",
        transport=httpx.MockTransport(ai_handler),
    )
    assert audit.robots_found is True
    assert audit.ai_bot_rules["GPTBot"] == "allowed"
    assert audit.ai_bot_rules["ClaudeBot"] == "blocked"
    assert audit.llms_txt_found is True
    assert audit.llms_txt_valid is True
    assert audit.geo_score >= 70

    # 3. Watchdog baseline + regression detection + acknowledge
    state = {"v": 1}

    def watchdog_handler(request: httpx.Request) -> httpx.Response:
        if state["v"] == 1:
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /\n")
            if request.url.path == "/sitemap.xml":
                return httpx.Response(
                    200, text="<urlset><url><loc>https://monitor.test/</loc></url></urlset>"
                )
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text="<html><head><title>Home V1</title></head><body>OK</body></html>",
            )
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        if request.url.path == "/sitemap.xml":
            return httpx.Response(200, text="<urlset></urlset>")
        return httpx.Response(
            200,
            headers={"content-type": "text/html", "x-robots-tag": "noindex"},
            text="<html><head><title>Home Hacked</title></head><body>Down</body></html>",
        )

    transport_wd = httpx.MockTransport(watchdog_handler)
    _, first_alerts = await run_watchdog_check(
        db_session, client_id, "https://monitor.test", notify=False, transport=transport_wd
    )
    assert first_alerts == []

    state["v"] = 2
    _, second_alerts = await run_watchdog_check(
        db_session, client_id, "https://monitor.test", notify=False, transport=transport_wd
    )
    alert_types = {a.alert_type for a in second_alerts}
    assert {"home_noindex", "sitemap_broken", "robots_changed", "home_title_changed"} <= alert_types

    ack_resp = await client.post(
        f"/api/v1/monitoring/watchdog/alerts/{second_alerts[0].id}/ack",
        headers=auth_headers,
    )
    assert ack_resp.status_code == 200
    assert ack_resp.json()["acknowledged"] is True

    # 4. White-Label branding & public shareable report + PDF
    await client.put(
        "/api/v1/settings",
        headers=auth_headers,
        json={
            "values": {
                "brand_name": "Acme Agency SEO",
                "brand_primary_color": "#0F172A",
            }
        },
    )
    report = WeeklyReport(
        client_id=client_id,
        period_start=date(2026, 12, 1),
        period_end=date(2026, 12, 7),
        previous_start=date(2026, 11, 24),
        previous_end=date(2026, 11, 30),
        summary_data={"clicks": 1200, "impressions": 24000, "ctr": 5.0, "avg_position": 8.4},
        problems=[{"severity": "warning", "entity": "/pricing", "message": "Calano i click"}],
        opportunities=[
            {
                "query": "audit seo",
                "position": 6.2,
                "impressions": 900,
                "recommendation": "Migliora H1 e meta description",
            }
        ],
        ai_executive_summary="Settimana stabile con margine su keyword transazionali.",
        action_items=[{"title": "Ottimizza title /pricing", "priority": "high"}],
    )
    db_session.add(report)
    await db_session.commit()
    await db_session.refresh(report)

    share_resp = await client.post(
        f"/api/v1/gsc/reports/{report.id}/share",
        headers=auth_headers,
        json={"enabled": True},
    )
    assert share_resp.status_code == 200
    token = share_resp.json()["share_token"]
    assert token

    # Public endpoint works WITHOUT auth headers
    pub_resp = await client.get(f"/api/v1/public/reports/{token}")
    assert pub_resp.status_code == 200
    pub_data = pub_resp.json()
    assert pub_data["branding"]["brand_name"] == "Acme Agency SEO"
    assert pub_data["client_name"] == "Monitor Co"

    pdf_resp = await client.get(f"/api/v1/public/reports/{token}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")
