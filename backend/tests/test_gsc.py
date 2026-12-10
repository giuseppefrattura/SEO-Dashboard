import json
import uuid
from datetime import UTC, date, datetime, timedelta

import httpx
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_value, encrypt_value
from app.models.client import Client
from app.models.gsc import GscConnection, GscMetric
from app.modules.gsc.notifications import dispatch_report_notifications
from app.modules.gsc.oauth import build_oauth_url, exchange_code_for_tokens, list_gsc_properties
from app.modules.gsc.reports import generate_weekly_report, render_report_pdf
from app.modules.gsc.sync import sync_gsc_metrics


def _build_gsc_mock_transport() -> httpx.MockTransport:
    today = date(2026, 12, 9)
    rows: list[dict] = []

    # Previous 7 days (days -13 .. -7): strong traffic
    for offset in range(7, 14):
        d = (today - timedelta(days=offset)).isoformat()
        rows.append(
            {
                "keys": [d, "audit seo gratis", "https://acme.test/audit", "DESKTOP", "ita"],
                "clicks": 25,
                "impressions": 300,
                "ctr": 25 / 300,
                "position": 4.2,
            }
        )
        rows.append(
            {
                "keys": [d, "guida schede prodotto", "https://acme.test/schede", "MOBILE", "ita"],
                "clicks": 15,
                "impressions": 200,
                "ctr": 15 / 200,
                "position": 5.0,
            }
        )

    # Current 7 days (days -6 .. 0): /schede drops to 0 clicks, striking distance & low-CTR query
    for offset in range(0, 7):
        d = (today - timedelta(days=offset)).isoformat()
        rows.append(
            {
                "keys": [d, "audit seo gratis", "https://acme.test/audit", "DESKTOP", "ita"],
                "clicks": 30,
                "impressions": 350,
                "ctr": 30 / 350,
                "position": 3.5,
            }
        )
        rows.append(
            {
                "keys": [d, "guida schede prodotto", "https://acme.test/schede", "MOBILE", "ita"],
                "clicks": 0,
                "impressions": 80,
                "ctr": 0.0,
                "position": 12.4,
            }
        )
        rows.append(
            {
                "keys": [d, "consulenza seo milano", "https://acme.test/milano", "DESKTOP", "ita"],
                "clicks": 2,
                "impressions": 400,
                "ctr": 0.005,
                "position": 2.1,
            }
        )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(
                200,
                json={
                    "access_token": "mock-access-token",
                    "refresh_token": "mock-refresh-token",
                    "expires_in": 3600,
                },
            )
        if url.endswith("/webmasters/v3/sites"):
            return httpx.Response(
                200,
                json={
                    "siteEntry": [
                        {"siteUrl": "sc-domain:acme.test", "permissionLevel": "siteOwner"}
                    ]
                },
            )
        if "searchAnalytics/query" in url:
            return httpx.Response(200, json={"rows": rows})
        if "generativelanguage.googleapis.com" in url:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "summary": (
                                                    "Traffico stabile con opportunità su milano."
                                                ),
                                                "actions": [
                                                    "Ripristinare ranking su /schede",
                                                    "Migliorare title per consulenza seo milano",
                                                ],
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 40},
                },
            )
        if "api.telegram.org" in url:
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 42}})
        if "hooks.example.test" in url:
            return httpx.Response(200, json={"received": True})
        return httpx.Response(404, json={"error": "not mocked"})

    return httpx.MockTransport(handler)


async def test_gsc_oauth_sync_dashboard_reports_pdf_and_notifications(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    transport = _build_gsc_mock_transport()

    # Configure Google OAuth, Gemini, Telegram, and Webhook in Settings
    settings_resp = await client.put(
        "/api/v1/settings",
        headers=auth_headers,
        json={
            "values": {
                "google_client_id": "mock-google-client-id",
                "google_client_secret": "mock-google-secret",
                "default_llm_provider": "gemini",
                "gemini_api_key": "mock-gemini-key",
                "telegram_bot_token": "mock-tg-token",
                "telegram_chat_id": "123456",
                "webhook_url": "https://hooks.example.test/seo",
            }
        },
    )
    assert settings_resp.status_code == 200

    # Create client
    c_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "GSC Client"},
    )
    assert c_resp.status_code == 201
    client_id = uuid.UUID(c_resp.json()["id"])

    # Verify OAuth URL generation
    url_resp = await client.get(
        f"/api/v1/gsc/oauth/url?client_id={client_id}", headers=auth_headers
    )
    assert url_resp.status_code == 200
    assert "accounts.google.com" in url_resp.json()["auth_url"]

    built_url = await build_oauth_url(db_session, state=str(client_id))
    assert "mock-google-client-id" in built_url

    tokens = await exchange_code_for_tokens(db_session, code="auth-code", transport=transport)
    assert tokens["refresh_token"] == "mock-refresh-token"
    props = await list_gsc_properties(tokens["access_token"], transport=transport)
    assert props[0]["site_url"] == "sc-domain:acme.test"

    # Persist encrypted GscConnection
    conn = GscConnection(
        client_id=client_id,
        property_url="sc-domain:acme.test",
        encrypted_refresh_token=encrypt_value(tokens["refresh_token"]),
        encrypted_access_token=encrypt_value(tokens["access_token"]),
        token_expires_at=datetime.now(UTC) + timedelta(hours=1),
        available_properties=props,
    )
    db_session.add(conn)
    await db_session.commit()
    await db_session.refresh(conn)
    assert decrypt_value(conn.encrypted_refresh_token) == "mock-refresh-token"

    # Idempotent sync (run twice, verify no duplicates)
    end_ref = date(2026, 12, 9)
    first_count = await sync_gsc_metrics(
        db_session, conn, days=14, end_date=end_ref, transport=transport
    )
    second_count = await sync_gsc_metrics(
        db_session, conn, days=14, end_date=end_ref, transport=transport
    )
    assert first_count == second_count
    stored_metrics = (
        (await db_session.execute(select(GscMetric).where(GscMetric.client_id == client_id)))
        .scalars()
        .all()
    )
    assert len(stored_metrics) == first_count

    # Verify dashboard, opportunities, and problems endpoints
    dash_resp = await client.get(
        f"/api/v1/gsc/dashboard?client_id={client_id}&days=28",
        headers=auth_headers,
    )
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["wow"]["current"]["clicks"] > 0
    assert len(dash["trend"]) == 14
    assert any(o["opportunity_type"] == "striking_distance" for o in dash["opportunities"])
    assert any(o["opportunity_type"] == "low_ctr" for o in dash["opportunities"])
    assert any(p["problem_type"] == "zero_clicks" for p in dash["problems"])

    # Generate weekly report with mocked AI summary
    client_row = await db_session.get(Client, client_id)
    assert client_row is not None
    report = await generate_weekly_report(
        db_session,
        client_row,
        end_date=end_ref,
        use_ai=True,
        transport=transport,
    )
    assert "opportunità su milano" in report.ai_executive_summary
    assert len(report.action_items) == 2

    # Verify Markdown & PDF exports
    md_export = await client.get(
        f"/api/v1/gsc/reports/{report.id}/export?format=md",
        headers=auth_headers,
    )
    assert md_export.status_code == 200
    assert "# Report Settimanale SEO" in md_export.text

    pdf_bytes = render_report_pdf(report, client_name=client_row.name)
    assert pdf_bytes.startswith(b"%PDF")

    pdf_export = await client.get(
        f"/api/v1/gsc/reports/{report.id}/export?format=pdf",
        headers=auth_headers,
    )
    assert pdf_export.status_code == 200
    assert pdf_export.content.startswith(b"%PDF")

    # Verify Telegram & Webhook notification dispatch
    notify_res = await dispatch_report_notifications(
        db_session,
        report,
        client_name=client_row.name,
        channels=["telegram", "webhook"],
        transport=transport,
    )
    assert notify_res["telegram"] == "sent"
    assert notify_res["webhook"] == "sent"
    assert set(report.sent_channels) == {"telegram", "webhook"}
