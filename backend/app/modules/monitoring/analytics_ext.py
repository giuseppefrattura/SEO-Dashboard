"""External analytics integration (GA4, Plausible, Umami) and GSC blended view."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlparse

import httpx
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_value
from app.models.gsc import GscMetric
from app.models.monitoring import AnalyticsConnection, AnalyticsMetric


def _normalize_page_path(raw: str) -> str:
    """Normalize a URL or path into a leading-slash path for cross-source joining."""
    raw = (raw or "").strip()
    if not raw:
        return "/"
    if raw.startswith("http://") or raw.startswith("https://"):
        parsed = urlparse(raw)
        path = parsed.path or "/"
    else:
        path = raw.split("?", 1)[0]
    if not path.startswith("/"):
        path = "/" + path
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path[:1024]


def _parse_credentials(encrypted: str) -> dict:
    """Decrypt JSON credentials stored on AnalyticsConnection."""
    raw = decrypt_value(encrypted) if encrypted else ""
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {"token": raw}
    except json.JSONDecodeError:
        return {"token": raw}


async def _fetch_plausible_rows(
    client: httpx.AsyncClient,
    conn: AnalyticsConnection,
    creds: dict,
    start_date: date,
    end_date: date,
) -> list[dict]:
    """Fetch daily page metrics from Plausible Stats API v1/v2."""
    base_url = (conn.base_url or "https://plausible.io").rstrip("/")
    token = creds.get("api_key") or creds.get("token") or ""
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    # Try v2 query API first; fall back to v1 breakdown on 404/405.
    v2_payload = {
        "site_id": conn.site_identifier,
        "metrics": ["visits", "pageviews", "bounce_rate"],
        "date_range": [start_date.isoformat(), end_date.isoformat()],
        "dimensions": ["time:day", "event:page"],
    }
    resp = await client.post(f"{base_url}/api/v2/query", headers=headers, json=v2_payload)
    if resp.status_code == 200:
        data = resp.json()
        rows: list[dict] = []
        for item in data.get("results", []):
            dims = item.get("dimensions", [])
            metrics = item.get("metrics", [])
            if len(dims) < 2 or len(metrics) < 3:
                continue
            rows.append(
                {
                    "date": date.fromisoformat(str(dims[0])[:10]),
                    "page": _normalize_page_path(str(dims[1])),
                    "sessions": int(metrics[0] or 0),
                    "pageviews": int(metrics[1] or 0),
                    "conversions": 0,
                    "bounce_rate": float(metrics[2] or 0.0),
                }
            )
        return rows

    # Plausible v1 breakdown endpoint
    v1_resp = await client.get(
        f"{base_url}/api/v1/stats/breakdown",
        headers=headers,
        params={
            "site_id": conn.site_identifier,
            "period": "custom",
            "date": f"{start_date.isoformat()},{end_date.isoformat()}",
            "property": "event:page",
            "metrics": "visitors,pageviews,bounce_rate",
            "limit": 100,
        },
    )
    v1_resp.raise_for_status()
    rows = []
    for item in v1_resp.json().get("results", []):
        rows.append(
            {
                "date": end_date,
                "page": _normalize_page_path(str(item.get("page", "/"))),
                "sessions": int(item.get("visitors", 0) or 0),
                "pageviews": int(item.get("pageviews", 0) or 0),
                "conversions": int(item.get("events", 0) or 0),
                "bounce_rate": float(item.get("bounce_rate", 0.0) or 0.0),
            }
        )
    return rows


async def _fetch_umami_rows(
    client: httpx.AsyncClient,
    conn: AnalyticsConnection,
    creds: dict,
    start_date: date,
    end_date: date,
) -> list[dict]:
    """Fetch page metrics from Umami REST API (/api/websites/{id}/metrics)."""
    base_url = (conn.base_url or "https://api.umami.is").rstrip("/")
    token = creds.get("api_key") or creds.get("token") or ""
    headers = {"Authorization": f"Bearer {token}", "x-umami-api-key": token}
    start_ms = int(datetime.combine(start_date, datetime.min.time(), tzinfo=UTC).timestamp() * 1000)
    end_ms = int(datetime.combine(end_date, datetime.max.time(), tzinfo=UTC).timestamp() * 1000)

    resp = await client.get(
        f"{base_url}/api/websites/{conn.site_identifier}/metrics",
        headers=headers,
        params={"startAt": start_ms, "endAt": end_ms, "type": "url", "limit": 100},
    )
    resp.raise_for_status()
    payload = resp.json()
    items = payload if isinstance(payload, list) else payload.get("data", [])
    rows: list[dict] = []
    for item in items:
        page = str(item.get("x") or item.get("url") or "/")
        visits = int(item.get("y") or item.get("visitors") or 0)
        pageviews = int(item.get("pageviews") or visits)
        rows.append(
            {
                "date": end_date,
                "page": _normalize_page_path(page),
                "sessions": visits,
                "pageviews": pageviews,
                "conversions": int(item.get("conversions", 0) or 0),
                "bounce_rate": float(item.get("bounceRate", 0.0) or 0.0),
            }
        )
    return rows


async def _fetch_ga4_rows(
    client: httpx.AsyncClient,
    conn: AnalyticsConnection,
    creds: dict,
    start_date: date,
    end_date: date,
) -> list[dict]:
    """Fetch page & session metrics via Google Analytics Data API v1beta."""
    access_token = creds.get("access_token") or creds.get("token") or creds.get("api_key") or ""
    if not access_token:
        raise ValueError("Missing access_token in GA4 connection credentials")
    property_id = conn.site_identifier.removeprefix("properties/")
    url = f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport"
    body = {
        "dateRanges": [{"startDate": start_date.isoformat(), "endDate": end_date.isoformat()}],
        "dimensions": [{"name": "date"}, {"name": "pagePath"}],
        "metrics": [
            {"name": "sessions"},
            {"name": "screenPageViews"},
            {"name": "conversions"},
            {"name": "bounceRate"},
        ],
        "limit": 250,
    }
    resp = await client.post(url, headers={"Authorization": f"Bearer {access_token}"}, json=body)
    resp.raise_for_status()
    rows: list[dict] = []
    for row in resp.json().get("rows", []):
        dims = row.get("dimensionValues", [])
        mets = row.get("metricValues", [])
        if len(dims) < 2 or len(mets) < 4:
            continue
        raw_date = str(dims[0].get("value", ""))
        parsed_date = (
            date(int(raw_date[:4]), int(raw_date[4:6]), int(raw_date[6:8]))
            if len(raw_date) == 8 and raw_date.isdigit()
            else end_date
        )
        rows.append(
            {
                "date": parsed_date,
                "page": _normalize_page_path(str(dims[1].get("value", "/"))),
                "sessions": int(float(mets[0].get("value", 0) or 0)),
                "pageviews": int(float(mets[1].get("value", 0) or 0)),
                "conversions": int(float(mets[2].get("value", 0) or 0)),
                "bounce_rate": round(float(mets[3].get("value", 0) or 0.0) * 100, 2)
                if float(mets[3].get("value", 0) or 0.0) <= 1.0
                else float(mets[3].get("value", 0) or 0.0),
            }
        )
    return rows


async def sync_analytics_connection(
    db: AsyncSession,
    connection: AnalyticsConnection,
    days: int = 28,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Sync daily page metrics from an external analytics provider into Postgres."""
    end_date = datetime.now(UTC).date()
    start_date = end_date - timedelta(days=max(days, 1) - 1)
    creds = _parse_credentials(connection.encrypted_credentials)

    client_kwargs: dict = {"timeout": 25.0}
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        if connection.provider == "plausible":
            rows = await _fetch_plausible_rows(client, connection, creds, start_date, end_date)
        elif connection.provider == "umami":
            rows = await _fetch_umami_rows(client, connection, creds, start_date, end_date)
        elif connection.provider == "ga4":
            rows = await _fetch_ga4_rows(client, connection, creds, start_date, end_date)
        else:
            raise ValueError(f"Unsupported analytics provider: {connection.provider}")

    upserted = 0
    for row in rows:
        stmt = select(AnalyticsMetric).where(
            and_(
                AnalyticsMetric.connection_id == connection.id,
                AnalyticsMetric.metric_date == row["date"],
                AnalyticsMetric.page == row["page"],
            )
        )
        existing = (await db.execute(stmt)).scalar_one_or_none()
        if existing is None:
            db.add(
                AnalyticsMetric(
                    connection_id=connection.id,
                    client_id=connection.client_id,
                    metric_date=row["date"],
                    page=row["page"],
                    sessions=row["sessions"],
                    pageviews=row["pageviews"],
                    conversions=row["conversions"],
                    bounce_rate=row["bounce_rate"],
                )
            )
        else:
            existing.sessions = row["sessions"]
            existing.pageviews = row["pageviews"]
            existing.conversions = row["conversions"]
            existing.bounce_rate = row["bounce_rate"]
        upserted += 1

    connection.last_synced_at = datetime.now(UTC)
    await db.flush()
    return upserted


async def compute_blended_analytics(
    db: AsyncSession,
    client_id: uuid.UUID,
    days: int = 28,
) -> dict:
    """Join GSC Search Performance with External Analytics page metrics by normalized path."""
    cutoff = datetime.now(UTC).date() - timedelta(days=max(days, 1) - 1)

    gsc_rows = (
        (
            await db.execute(
                select(GscMetric).where(
                    and_(GscMetric.client_id == client_id, GscMetric.metric_date >= cutoff)
                )
            )
        )
        .scalars()
        .all()
    )

    ext_rows = (
        (
            await db.execute(
                select(AnalyticsMetric).where(
                    and_(
                        AnalyticsMetric.client_id == client_id,
                        AnalyticsMetric.metric_date >= cutoff,
                    )
                )
            )
        )
        .scalars()
        .all()
    )

    pages: dict[str, dict] = {}

    def _slot(path: str) -> dict:
        if path not in pages:
            pages[path] = {
                "page": path,
                "clicks": 0,
                "impressions": 0,
                "pos_weighted_sum": 0.0,
                "sessions": 0,
                "pageviews": 0,
                "conversions": 0,
                "bounce_sum": 0.0,
                "bounce_count": 0,
            }
        return pages[path]

    for row in gsc_rows:
        if not row.page:
            continue
        slot = _slot(_normalize_page_path(row.page))
        slot["clicks"] += int(row.clicks or 0)
        slot["impressions"] += int(row.impressions or 0)
        slot["pos_weighted_sum"] += float(row.position or 0.0) * max(int(row.impressions or 0), 1)

    for row in ext_rows:
        slot = _slot(_normalize_page_path(row.page))
        slot["sessions"] += int(row.sessions or 0)
        slot["pageviews"] += int(row.pageviews or 0)
        slot["conversions"] += int(row.conversions or 0)
        slot["bounce_sum"] += float(row.bounce_rate or 0.0)
        slot["bounce_count"] += 1

    formatted_pages: list[dict] = []
    total_clicks = 0
    total_impressions = 0
    total_sessions = 0
    total_pageviews = 0
    total_conversions = 0

    for item in pages.values():
        impr = item["impressions"]
        avg_position = round(item["pos_weighted_sum"] / max(impr, 1), 2) if impr > 0 else 0.0
        avg_bounce = (
            round(item["bounce_sum"] / item["bounce_count"], 2) if item["bounce_count"] > 0 else 0.0
        )
        total_clicks += item["clicks"]
        total_impressions += impr
        total_sessions += item["sessions"]
        total_pageviews += item["pageviews"]
        total_conversions += item["conversions"]
        formatted_pages.append(
            {
                "page": item["page"],
                "clicks": item["clicks"],
                "impressions": impr,
                "avg_position": avg_position,
                "sessions": item["sessions"],
                "pageviews": item["pageviews"],
                "conversions": item["conversions"],
                "bounce_rate": avg_bounce,
            }
        )

    formatted_pages.sort(key=lambda r: (r["sessions"] + r["clicks"], r["pageviews"]), reverse=True)
    return {
        "days": days,
        "summary": {
            "total_clicks": total_clicks,
            "total_impressions": total_impressions,
            "total_sessions": total_sessions,
            "total_pageviews": total_pageviews,
            "total_conversions": total_conversions,
        },
        "pages": formatted_pages[:100],
    }
