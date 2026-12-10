import json
import uuid
from datetime import date

import httpx
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import encrypt_value
from app.models.gsc import GscConnection, GscMetric
from app.models.monitoring import AnalyticsConnection, TrackedKeyword
from app.modules.monitoring.analytics_ext import (
    compute_blended_analytics,
    sync_analytics_connection,
)
from app.modules.monitoring.rank_tracker import check_keyword_rank, get_rank_history_with_delta


async def test_external_analytics_sync_and_blended_gsc(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    c_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Analytics Co", "domain": "https://analytics.test"},
    )
    client_id = uuid.UUID(c_resp.json()["id"])

    # Seed GSC metric on /blog/seo-guide
    gsc_conn = GscConnection(client_id=client_id, property_url="https://analytics.test/")
    db_session.add(gsc_conn)
    await db_session.flush()
    db_session.add(
        GscMetric(
            connection_id=gsc_conn.id,
            client_id=client_id,
            metric_date=date.today(),
            query="guida seo",
            page="https://analytics.test/blog/seo-guide/",
            clicks=80,
            impressions=1000,
            ctr=8.0,
            position=4.5,
        )
    )

    # Plausible sync
    plausible_conn = AnalyticsConnection(
        client_id=client_id,
        provider="plausible",
        site_identifier="analytics.test",
        base_url="https://plausible.test",
        encrypted_credentials=encrypt_value(json.dumps({"api_key": "plausible-secret"})),
    )
    db_session.add(plausible_conn)
    await db_session.flush()

    def plausible_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v2/query":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "dimensions": [date.today().isoformat(), "/blog/seo-guide"],
                            "metrics": [140, 210, 42.5],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    count_p = await sync_analytics_connection(
        db_session, plausible_conn, days=7, transport=httpx.MockTransport(plausible_handler)
    )
    assert count_p == 1

    # Umami sync
    umami_conn = AnalyticsConnection(
        client_id=client_id,
        provider="umami",
        site_identifier="site-123",
        base_url="https://umami.test",
        encrypted_credentials=encrypt_value(json.dumps({"api_key": "umami-secret"})),
    )
    db_session.add(umami_conn)
    await db_session.flush()

    count_u = await sync_analytics_connection(
        db_session,
        umami_conn,
        days=7,
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json=[{"x": "/pricing", "y": 55}])
        ),
    )
    assert count_u == 1

    # GA4 sync
    ga4_conn = AnalyticsConnection(
        client_id=client_id,
        provider="ga4",
        site_identifier="properties/999999",
        encrypted_credentials=encrypt_value(json.dumps({"access_token": "ya29.test"})),
    )
    db_session.add(ga4_conn)
    await db_session.flush()

    ga4_payload = {
        "rows": [
            {
                "dimensionValues": [
                    {"value": date.today().strftime("%Y%m%d")},
                    {"value": "/docs"},
                ],
                "metricValues": [
                    {"value": "30"},
                    {"value": "48"},
                    {"value": "4"},
                    {"value": "0.35"},
                ],
            }
        ]
    }
    count_g = await sync_analytics_connection(
        db_session,
        ga4_conn,
        days=7,
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=ga4_payload)),
    )
    assert count_g == 1
    await db_session.commit()

    blended = await compute_blended_analytics(db_session, client_id, days=28)
    assert blended["summary"]["total_clicks"] == 80
    assert blended["summary"]["total_sessions"] == 225
    assert blended["summary"]["total_conversions"] == 4
    guide_row = next(p for p in blended["pages"] if p["page"] == "/blog/seo-guide")
    assert guide_row["clicks"] == 80
    assert guide_row["sessions"] == 140

    api_resp = await client.get(
        f"/api/v1/analytics/blended?client_id={client_id}&days=28",
        headers=auth_headers,
    )
    assert api_resp.status_code == 200
    assert api_resp.json()["summary"]["total_sessions"] == 225


async def test_serp_rank_tracker_searxng_serper_and_deltas(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    c_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Rank Co", "domain": "https://rankme.test"},
    )
    client_id = uuid.UUID(c_resp.json()["id"])

    kw_resp = await client.post(
        "/api/v1/rank-tracker/keywords",
        headers=auth_headers,
        json={
            "client_id": str(client_id),
            "keyword": "seo homelab",
            "target_domain": "https://rankme.test",
            "location": "Italy",
        },
    )
    assert kw_resp.status_code == 201
    kw_id = uuid.UUID(kw_resp.json()["id"])
    kw_obj = await db_session.get(TrackedKeyword, kw_id)
    assert kw_obj is not None

    # Check #1 via SearXNG -> position 3
    searx_payload = {
        "results": [
            {"title": "Comp A", "url": "https://compa.test/1"},
            {"title": "Comp B", "url": "https://compb.test/2"},
            {"title": "Our Guide", "url": "https://www.rankme.test/homelab-seo"},
        ],
        "infoboxes": [{"infobox": "SEO"}],
    }
    snap1 = await check_keyword_rank(
        db_session,
        kw_obj,
        provider="searxng",
        searxng_url="http://searxng.local",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=searx_payload)),
    )
    assert snap1.position == 3
    assert snap1.matched_url == "https://www.rankme.test/homelab-seo"
    assert "knowledge_graph" in snap1.serp_features

    # Check #2 via Serper -> moved up to position 1
    serper_payload = {
        "organic": [
            {"position": 1, "title": "Our Guide", "link": "https://rankme.test/homelab-seo"},
            {"position": 2, "title": "Comp A", "link": "https://compa.test/1"},
        ],
        "answerBox": {"snippet": "Fast setup"},
    }
    snap2 = await check_keyword_rank(
        db_session,
        kw_obj,
        provider="serper",
        api_key="serper-key",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=serper_payload)),
    )
    await db_session.commit()
    assert snap2.position == 1
    assert "featured_snippet" in snap2.serp_features

    hist = await get_rank_history_with_delta(db_session, kw_id)
    assert hist["latest_position"] == 1
    assert hist["previous_position"] == 3
    assert hist["delta"] == 2

    summary_resp = await client.get(
        f"/api/v1/rank-tracker/summary?client_id={client_id}",
        headers=auth_headers,
    )
    assert summary_resp.status_code == 200
    assert summary_resp.json()[0]["latest_position"] == 1
    assert summary_resp.json()[0]["delta"] == 2
