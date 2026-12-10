"""Full integration client for Umami (self-hosted & Umami Cloud API)."""

from __future__ import annotations

import contextlib
import json
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_value, encrypt_value
from app.models.monitoring import AnalyticsConnection


class UmamiAPIError(RuntimeError):
    """Raised when authenticating or querying Umami fails."""


def _normalize_page_path(raw: str) -> str:
    value = (raw or "").strip()
    if not value:
        return "/"
    if value.startswith(("http://", "https://")):
        path = urlparse(value).path or "/"
    else:
        path = value.split("?", 1)[0]
    if not path.startswith("/"):
        path = "/" + path
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path[:1024]


def resolve_umami_api_base(base_url: str, auth_mode: str = "") -> str:
    """Return Umami API base URL handling Cloud (/v1) and Self-Hosted (/api)."""
    cleaned = (base_url or "").strip().rstrip("/")
    if not cleaned:
        if auth_mode == "cloud":
            return "https://api.umami.is/v1"
        return "https://api.umami.is/api"

    if "api.umami.is" in cleaned:
        if auth_mode == "cloud" and not cleaned.endswith("/v1"):
            return cleaned.removesuffix("/api") + "/v1"
        if cleaned.endswith(("/v1", "/api")):
            return cleaned
        return f"{cleaned}/api"

    if cleaned.endswith(("/api", "/v1")):
        return cleaned
    return f"{cleaned}/api"


def _parse_credentials(encrypted: str) -> dict:
    raw = decrypt_value(encrypted) if encrypted else ""
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"token": raw}
    except json.JSONDecodeError:
        return {"token": raw}


async def authenticate_umami_self_hosted(
    client: httpx.AsyncClient,
    api_base: str,
    username: str,
    password: str,
) -> str:
    """Authenticate against Umami self-hosted POST /api/auth/login and return JWT token."""
    resp = await client.post(
        f"{api_base}/auth/login",
        json={"username": username, "password": password},
    )
    if resp.status_code >= 400:
        raise UmamiAPIError(f"Login Umami fallito (HTTP {resp.status_code}): {resp.text[:250]}")
    data = resp.json()
    token = str(data.get("token") or "")
    if not token:
        raise UmamiAPIError("Risposta /auth/login priva di token JWT")
    return token


async def umami_request(
    client: httpx.AsyncClient,
    api_base: str,
    creds: dict,
    method: str,
    path: str,
    params: dict | None = None,
) -> tuple[httpx.Response, dict]:
    """Execute an Umami API request supporting Cloud API key or Self-Hosted JWT + 401 refresh."""
    updated_creds = dict(creds)
    auth_mode = str(updated_creds.get("auth_mode") or "").lower()
    api_key = str(updated_creds.get("api_key") or "").strip()
    username = str(updated_creds.get("username") or "").strip()
    password = str(updated_creds.get("password") or "").strip()

    async def _do_call(auth_headers: dict[str, str]) -> httpx.Response:
        return await client.request(
            method,
            f"{api_base}{path}",
            headers=auth_headers,
            params=params,
        )

    if auth_mode == "cloud" or (api_key and not (username and password)):
        token_val = api_key or str(updated_creds.get("token") or "")
        resp = await _do_call(
            {"x-umami-api-key": token_val, "Authorization": f"Bearer {token_val}"}
        )
        if resp.status_code >= 400:
            raise UmamiAPIError(f"Umami Cloud API {resp.status_code} su {path}: {resp.text[:250]}")
        return resp, updated_creds

    # Self-hosted mode (username + password -> cached_token or direct token)
    jwt_token = str(updated_creds.get("cached_token") or updated_creds.get("token") or "").strip()
    if not jwt_token and username and password:
        jwt_token = await authenticate_umami_self_hosted(client, api_base, username, password)
        updated_creds["cached_token"] = jwt_token

    headers = {"Authorization": f"Bearer {jwt_token}", "x-umami-api-key": jwt_token}
    resp = await _do_call(headers)

    if resp.status_code == 401 and username and password:
        jwt_token = await authenticate_umami_self_hosted(client, api_base, username, password)
        updated_creds["cached_token"] = jwt_token
        resp = await _do_call(
            {"Authorization": f"Bearer {jwt_token}", "x-umami-api-key": jwt_token}
        )

    if resp.status_code >= 400:
        raise UmamiAPIError(f"Umami API {resp.status_code} su {path}: {resp.text[:250]}")
    return resp, updated_creds


async def discover_umami_websites(
    base_url: str,
    creds: dict,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[dict]:
    """Discover websites accessible on a self-hosted or Cloud Umami instance."""
    auth_mode = str(creds.get("auth_mode") or "")
    api_base = resolve_umami_api_base(base_url, auth_mode=auth_mode)
    kwargs: dict = {"timeout": 20.0}
    if transport is not None:
        kwargs["transport"] = transport

    async with httpx.AsyncClient(**kwargs) as client:
        resp, _ = await umami_request(
            client,
            api_base,
            creds,
            "GET",
            "/websites",
            params={"pageSize": 100},
        )

    payload = resp.json()
    items = payload if isinstance(payload, list) else payload.get("data", [])
    websites: list[dict] = []
    for item in items:
        site_id = str(item.get("id") or "")
        if not site_id:
            continue
        websites.append(
            {
                "id": site_id,
                "name": str(item.get("name") or item.get("domain") or site_id),
                "domain": str(item.get("domain") or ""),
                "share_id": item.get("shareId"),
            }
        )
    return websites


async def fetch_umami_page_metrics(
    client: httpx.AsyncClient,
    conn: AnalyticsConnection,
    creds: dict,
    start_date: date,
    end_date: date,
) -> tuple[list[dict], dict]:
    """Fetch page URL metrics for AnalyticsMetric sync, returning (rows, updated_creds)."""
    auth_mode = str(creds.get("auth_mode") or "")
    api_base = resolve_umami_api_base(conn.base_url, auth_mode=auth_mode)
    start_ms = int(datetime.combine(start_date, datetime.min.time(), tzinfo=UTC).timestamp() * 1000)
    end_ms = int(datetime.combine(end_date, datetime.max.time(), tzinfo=UTC).timestamp() * 1000)

    resp, updated_creds = await umami_request(
        client,
        api_base,
        creds,
        "GET",
        f"/websites/{conn.site_identifier}/metrics",
        params={"startAt": start_ms, "endAt": end_ms, "type": "url", "limit": 100},
    )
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
    return rows, updated_creds


def _extract_stat(raw: object) -> tuple[int, int]:
    if isinstance(raw, dict):
        return int(float(raw.get("value") or 0)), int(float(raw.get("prev") or 0))
    if isinstance(raw, int | float):
        return int(raw), 0
    return 0, 0


def _normalize_metrics_list(payload: object) -> list[dict]:
    items = payload if isinstance(payload, list) else (payload or {}).get("data", [])
    out: list[dict] = []
    for item in items[:15]:
        name = str(item.get("x") or "(direct)")
        out.append({"name": name or "(direct)", "value": int(item.get("y") or 0)})
    return out


async def fetch_umami_dashboard(
    db: AsyncSession,
    connection: AnalyticsConnection,
    days: int = 28,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    """Fetch complete Umami analytics overview (active, stats, timeseries, breakdowns)."""
    creds = _parse_credentials(connection.encrypted_credentials)
    auth_mode = str(creds.get("auth_mode") or "")
    api_base = resolve_umami_api_base(connection.base_url, auth_mode=auth_mode)

    end_dt = datetime.now(UTC)
    start_dt = end_dt - timedelta(days=max(days, 1))
    start_ms = int(start_dt.timestamp() * 1000)
    end_ms = int(end_dt.timestamp() * 1000)
    unit = "hour" if days <= 1 else "day"

    kwargs: dict = {"timeout": 25.0}
    if transport is not None:
        kwargs["transport"] = transport

    async with httpx.AsyncClient(**kwargs) as client:
        stats_resp, creds = await umami_request(
            client,
            api_base,
            creds,
            "GET",
            f"/websites/{connection.site_identifier}/stats",
            params={"startAt": start_ms, "endAt": end_ms},
        )

        active_visitors = 0
        with contextlib.suppress(UmamiAPIError):
            act_resp, creds = await umami_request(
                client,
                api_base,
                creds,
                "GET",
                f"/websites/{connection.site_identifier}/active",
            )
            act_data = act_resp.json()
            if isinstance(act_data, list) and act_data:
                active_visitors = int(act_data[0].get("x") or act_data[0].get("visitors") or 0)
            elif isinstance(act_data, dict):
                active_visitors = int(act_data.get("visitors") or act_data.get("x") or 0)

        pv_series: dict[str, dict[str, int]] = {}
        with contextlib.suppress(UmamiAPIError):
            pv_resp, creds = await umami_request(
                client,
                api_base,
                creds,
                "GET",
                f"/websites/{connection.site_identifier}/pageviews",
                params={"startAt": start_ms, "endAt": end_ms, "unit": unit},
            )
            pv_json = pv_resp.json()
            for pt in pv_json.get("pageviews", []):
                dt_key = str(pt.get("x") or "")[: 13 if unit == "hour" else 10]
                if dt_key:
                    pv_series.setdefault(dt_key, {"pageviews": 0, "sessions": 0})
                    pv_series[dt_key]["pageviews"] = int(pt.get("y") or 0)
            for pt in pv_json.get("sessions", []):
                dt_key = str(pt.get("x") or "")[: 13 if unit == "hour" else 10]
                if dt_key:
                    pv_series.setdefault(dt_key, {"pageviews": 0, "sessions": 0})
                    pv_series[dt_key]["sessions"] = int(pt.get("y") or 0)

        breakdowns: dict[str, list[dict]] = {}
        for metric_type in ("url", "referrer", "country", "device", "browser"):
            items: list[dict] = []
            with contextlib.suppress(UmamiAPIError):
                m_resp, creds = await umami_request(
                    client,
                    api_base,
                    creds,
                    "GET",
                    f"/websites/{connection.site_identifier}/metrics",
                    params={
                        "startAt": start_ms,
                        "endAt": end_ms,
                        "type": metric_type,
                        "limit": 12,
                    },
                )
                items = _normalize_metrics_list(m_resp.json())
            breakdowns[metric_type] = items

    # Persist refreshed JWT token back to DB if updated
    if creds.get("cached_token"):
        connection.encrypted_credentials = encrypt_value(json.dumps(creds))
        await db.commit()

    stats_raw = stats_resp.json()
    pageviews, pageviews_prev = _extract_stat(stats_raw.get("pageviews"))
    visitors, visitors_prev = _extract_stat(stats_raw.get("visitors"))
    visits, visits_prev = _extract_stat(stats_raw.get("visits"))
    bounces, _ = _extract_stat(stats_raw.get("bounces"))
    totaltime, _ = _extract_stat(stats_raw.get("totaltime"))

    bounce_rate = round((bounces / visits) * 100, 1) if visits > 0 else 0.0
    avg_visit_seconds = round(totaltime / visits, 1) if visits > 0 else 0.0

    timeseries = [
        {"date": key, "pageviews": vals["pageviews"], "sessions": vals["sessions"]}
        for key, vals in sorted(pv_series.items())
    ]

    return {
        "connection_id": str(connection.id),
        "website_id": connection.site_identifier,
        "days": days,
        "active_visitors": active_visitors,
        "stats": {
            "pageviews": pageviews,
            "pageviews_prev": pageviews_prev,
            "visitors": visitors,
            "visitors_prev": visitors_prev,
            "visits": visits,
            "visits_prev": visits_prev,
            "bounces": bounces,
            "bounce_rate_pct": bounce_rate,
            "avg_visit_seconds": avg_visit_seconds,
        },
        "timeseries": timeseries,
        "top_pages": breakdowns.get("url", []),
        "top_referrers": breakdowns.get("referrer", []),
        "top_countries": breakdowns.get("country", []),
        "top_devices": breakdowns.get("device", []),
        "top_browsers": breakdowns.get("browser", []),
    }
