from datetime import UTC, date, datetime, timedelta
from urllib.parse import quote

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gsc import GscConnection, GscMetric
from app.modules.gsc.oauth import GscOAuthError, refresh_access_token

GSC_QUERY_ENDPOINT = (
    "https://www.googleapis.com/webmasters/v3/sites/{site_url}/searchAnalytics/query"
)


async def sync_gsc_metrics(
    db: AsyncSession,
    connection: GscConnection,
    days: int = 28,
    end_date: date | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Fetch Search Analytics metrics and upsert idempotently into PostgreSQL."""
    if not connection.property_url:
        raise GscOAuthError("Nessuna proprietà GSC selezionata per questo cliente")

    access_token = await refresh_access_token(db, connection, transport=transport)
    target_end = end_date or (datetime.now(UTC).date() - timedelta(days=1))
    target_start = target_end - timedelta(days=max(1, days) - 1)

    encoded_site = quote(connection.property_url, safe="")
    endpoint = GSC_QUERY_ENDPOINT.format(site_url=encoded_site)

    client_kwargs: dict = {"timeout": httpx.Timeout(45.0)}
    if transport is not None:
        client_kwargs["transport"] = transport

    all_rows: list[dict] = []
    start_row = 0
    row_limit = 5000

    async with httpx.AsyncClient(**client_kwargs) as client:
        while True:
            payload = {
                "startDate": target_start.isoformat(),
                "endDate": target_end.isoformat(),
                "dimensions": ["date", "query", "page", "device", "country"],
                "rowLimit": row_limit,
                "startRow": start_row,
            }
            resp = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {access_token}"},
                json=payload,
            )
            resp.raise_for_status()
            rows = resp.json().get("rows") or []
            all_rows.extend(rows)
            if len(rows) < row_limit:
                break
            start_row += row_limit

    # Load existing rows in the date window for idempotent upsert.
    existing_rows = (
        (
            await db.execute(
                select(GscMetric).where(
                    GscMetric.connection_id == connection.id,
                    GscMetric.metric_date >= target_start,
                    GscMetric.metric_date <= target_end,
                )
            )
        )
        .scalars()
        .all()
    )
    existing_by_key = {
        (r.metric_date, r.query, r.page, r.device, r.country): r for r in existing_rows
    }

    upserted = 0
    for row in all_rows:
        keys = row.get("keys") or []
        if len(keys) < 5:
            continue
        m_date = date.fromisoformat(keys[0])
        query_val = str(keys[1])[:512]
        page_val = str(keys[2])[:1024]
        device_val = str(keys[3])[:32]
        country_val = str(keys[4])[:16]
        clicks = int(round(row.get("clicks", 0)))
        impressions = int(round(row.get("impressions", 0)))
        ctr = float(row.get("ctr", 0.0))
        position = float(row.get("position", 0.0))

        dim_key = (m_date, query_val, page_val, device_val, country_val)
        existing = existing_by_key.get(dim_key)
        if existing is not None:
            existing.clicks = clicks
            existing.impressions = impressions
            existing.ctr = ctr
            existing.position = position
        else:
            metric = GscMetric(
                connection_id=connection.id,
                client_id=connection.client_id,
                metric_date=m_date,
                query=query_val,
                page=page_val,
                device=device_val,
                country=country_val,
                clicks=clicks,
                impressions=impressions,
                ctr=ctr,
                position=position,
            )
            db.add(metric)
            existing_by_key[dim_key] = metric
        upserted += 1

    connection.last_synced_at = datetime.now(UTC)
    await db.commit()
    return upserted
