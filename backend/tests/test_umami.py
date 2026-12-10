import json
import uuid

import httpx
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_value, encrypt_value
from app.models.monitoring import AnalyticsConnection
from app.modules.monitoring.analytics_ext import sync_analytics_connection
from app.modules.monitoring.umami import (
    discover_umami_websites,
    fetch_umami_dashboard,
)


async def test_umami_self_hosted_auth_refresh_discover_and_dashboard(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    c_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Umami Site"},
    )
    assert c_resp.status_code == 201
    client_id = uuid.UUID(c_resp.json()["id"])

    state = {"logins": 0, "active_calls": 0}

    def umami_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path == "/api/auth/login":
            state["logins"] += 1
            body = json.loads(request.content.decode("utf-8"))
            assert body["username"] == "admin"
            assert body["password"] == "umami-pass"
            return httpx.Response(200, json={"token": f"jwt_v{state['logins']}"})

        if path == "/api/websites":
            assert request.headers["authorization"] == f"Bearer jwt_v{state['logins']}"
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "web-uuid-1",
                            "name": "Blog Homelab",
                            "domain": "blog.homelab.local",
                            "shareId": None,
                        }
                    ]
                },
            )

        if path == "/api/websites/web-uuid-1/active":
            state["active_calls"] += 1
            # Simulate expired cached_token on very first call -> auto-relogin & retry!
            if (
                state["active_calls"] == 1
                and request.headers["authorization"] == "Bearer stale_jwt"
            ):
                return httpx.Response(401, json={"error": "Unauthorized"})
            return httpx.Response(200, json=[{"x": 7}])

        if path == "/api/websites/web-uuid-1/stats":
            return httpx.Response(
                200,
                json={
                    "pageviews": {"value": 1500, "prev": 1200},
                    "visitors": {"value": 800, "prev": 700},
                    "visits": {"value": 900, "prev": 850},
                    "bounces": {"value": 270, "prev": 300},
                    "totaltime": {"value": 81000, "prev": 70000},
                },
            )

        if path == "/api/websites/web-uuid-1/pageviews":
            return httpx.Response(
                200,
                json={
                    "pageviews": [{"x": "2026-12-09T00:00:00Z", "y": 210}],
                    "sessions": [{"x": "2026-12-09T00:00:00Z", "y": 130}],
                },
            )

        if path == "/api/websites/web-uuid-1/metrics":
            mtype = request.url.params.get("type")
            if mtype == "url":
                return httpx.Response(200, json=[{"x": "/guida-seo", "y": 320}])
            if mtype == "referrer":
                return httpx.Response(200, json=[{"x": "google.com", "y": 410}])
            if mtype == "country":
                return httpx.Response(200, json=[{"x": "IT", "y": 720}])
            if mtype == "device":
                return httpx.Response(200, json=[{"x": "desktop", "y": 540}])
            if mtype == "browser":
                return httpx.Response(200, json=[{"x": "Chrome", "y": 600}])

        return httpx.Response(404)

    transport = httpx.MockTransport(umami_handler)

    # 1. Website autodiscovery via self-hosted username + password
    sites = await discover_umami_websites(
        "https://umami.homelab.local",
        {"auth_mode": "self_hosted", "username": "admin", "password": "umami-pass"},
        transport=transport,
    )
    assert len(sites) == 1
    assert sites[0]["id"] == "web-uuid-1"
    assert sites[0]["domain"] == "blog.homelab.local"
    assert state["logins"] == 1

    # 2. Seed connection with stale cached JWT -> verify automatic 401 refresh + DB persistence
    conn = AnalyticsConnection(
        client_id=client_id,
        provider="umami",
        site_identifier="web-uuid-1",
        base_url="https://umami.homelab.local",
        encrypted_credentials=encrypt_value(
            json.dumps(
                {
                    "auth_mode": "self_hosted",
                    "username": "admin",
                    "password": "umami-pass",
                    "cached_token": "stale_jwt",
                }
            )
        ),
    )
    db_session.add(conn)
    await db_session.commit()
    await db_session.refresh(conn)

    # Sync page metrics for GSC blended table
    upserted = await sync_analytics_connection(db_session, conn, days=28, transport=transport)
    assert upserted == 1

    dash = await fetch_umami_dashboard(db_session, conn, days=28, transport=transport)
    assert dash["active_visitors"] == 7
    assert dash["stats"]["pageviews"] == 1500
    assert dash["stats"]["bounce_rate_pct"] == 30.0
    assert dash["stats"]["avg_visit_seconds"] == 90.0
    assert dash["timeseries"] == [{"date": "2026-12-09", "pageviews": 210, "sessions": 130}]
    assert dash["top_pages"] == [{"name": "/guida-seo", "value": 320}]
    assert dash["top_referrers"] == [{"name": "google.com", "value": 410}]
    assert dash["top_countries"] == [{"name": "IT", "value": 720}]

    # Verify refreshed JWT token was saved encrypted back onto connection
    await db_session.refresh(conn)
    saved_creds = json.loads(decrypt_value(conn.encrypted_credentials))
    assert saved_creds["cached_token"].startswith("jwt_v")
