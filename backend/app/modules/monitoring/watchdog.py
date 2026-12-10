import contextlib
import hashlib
import uuid
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings_store import get_decrypted_settings
from app.models.monitoring import WatchdogAlert, WatchdogSnapshot
from app.modules.spider.parser import parse_html


def _normalize_origin(domain: str) -> str:
    raw = domain.strip()
    if not raw.startswith(("http://", "https://")):
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


async def _send_watchdog_notifications(
    db: AsyncSession,
    domain: str,
    alerts: list[WatchdogAlert],
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    if not alerts:
        return
    settings = await get_decrypted_settings(db)
    summary = "\n".join(f"- [{a.severity.upper()}] {a.message}" for a in alerts)
    text = f"*Watchdog Alert — {domain}*\n{summary}"

    client_kwargs: dict = {"timeout": httpx.Timeout(15.0)}
    if transport is not None:
        client_kwargs["transport"] = transport

    bot_token = settings.get("telegram_bot_token", "").strip()
    chat_id = settings.get("telegram_chat_id", "").strip()
    webhook_url = settings.get("webhook_url", "").strip()

    async with httpx.AsyncClient(**client_kwargs) as client:
        if bot_token and chat_id:
            with contextlib.suppress(Exception):
                await client.post(
                    f"https://api.telegram.org/bot{bot_token}/sendMessage",
                    json={"chat_id": chat_id, "text": text[:4000], "parse_mode": "Markdown"},
                )
        if webhook_url:
            with contextlib.suppress(Exception):
                await client.post(
                    webhook_url,
                    json={"title": f"Watchdog Alert — {domain}", "text": text},
                )


async def run_watchdog_check(
    db: AsyncSession,
    client_id: uuid.UUID,
    domain: str,
    notify: bool = True,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[WatchdogSnapshot, list[WatchdogAlert]]:
    """Check robots.txt, sitemap.xml, and homepage meta against the previous snapshot."""
    origin = _normalize_origin(domain)
    previous = (
        await db.execute(
            select(WatchdogSnapshot)
            .where(WatchdogSnapshot.client_id == client_id, WatchdogSnapshot.domain == origin)
            .order_by(WatchdogSnapshot.checked_at.desc())
        )
    ).scalar_one_or_none()

    client_kwargs: dict = {"timeout": httpx.Timeout(20.0), "follow_redirects": True}
    if transport is not None:
        client_kwargs["transport"] = transport

    robots_status = 0
    robots_hash = ""
    sitemap_status = 0
    sitemap_count = 0
    home_status = 0
    home_title = ""
    home_noindex = False

    async with httpx.AsyncClient(**client_kwargs) as client:
        try:
            r_resp = await client.get(f"{origin}/robots.txt")
            robots_status = r_resp.status_code
            if r_resp.status_code == 200:
                robots_hash = hashlib.sha256(r_resp.text.encode("utf-8")).hexdigest()
        except Exception:
            robots_status = 0

        try:
            s_resp = await client.get(f"{origin}/sitemap.xml")
            sitemap_status = s_resp.status_code
            if s_resp.status_code == 200:
                root = ET.fromstring(s_resp.text)
                sitemap_count = sum(1 for el in root.iter() if el.tag.lower().endswith("loc"))
        except Exception:
            sitemap_status = 0

        try:
            h_resp = await client.get(f"{origin}/")
            home_status = h_resp.status_code
            if h_resp.status_code < 400:
                parsed = parse_html(
                    h_resp.text,
                    str(h_resp.url),
                    headers={k.lower(): v for k, v in h_resp.headers.items()},
                )
                home_title = (parsed.title or "")[:512]
                home_noindex = parsed.is_noindex
        except Exception:
            home_status = 0

    snapshot = WatchdogSnapshot(
        client_id=client_id,
        domain=origin,
        robots_hash=robots_hash,
        robots_status=robots_status,
        sitemap_status=sitemap_status,
        sitemap_url_count=sitemap_count,
        home_status=home_status,
        home_title=home_title,
        home_noindex=home_noindex,
    )
    db.add(snapshot)

    alerts: list[WatchdogAlert] = []
    if home_status == 0 or home_status >= 400:
        alerts.append(
            WatchdogAlert(
                client_id=client_id,
                domain=origin,
                alert_type="home_down",
                severity="critical",
                message=f"Homepage irraggiungibile o in errore (HTTP {home_status}).",
                details={"home_status": home_status},
            )
        )
    if home_noindex:
        alerts.append(
            WatchdogAlert(
                client_id=client_id,
                domain=origin,
                alert_type="home_noindex",
                severity="critical",
                message="La homepage contiene direttiva noindex!",
                details={"home_noindex": True},
            )
        )
    if sitemap_status >= 400 or (sitemap_status == 200 and sitemap_count == 0):
        alerts.append(
            WatchdogAlert(
                client_id=client_id,
                domain=origin,
                alert_type="sitemap_broken",
                severity="warning",
                message=f"Sitemap anomala (HTTP {sitemap_status}, {sitemap_count} URL).",
                details={"sitemap_status": sitemap_status, "sitemap_url_count": sitemap_count},
            )
        )

    if previous is not None:
        if previous.robots_hash and robots_hash and previous.robots_hash != robots_hash:
            alerts.append(
                WatchdogAlert(
                    client_id=client_id,
                    domain=origin,
                    alert_type="robots_changed",
                    severity="warning",
                    message=(
                        "Il contenuto di /robots.txt è cambiato rispetto al controllo precedente."
                    ),
                    details={"previous_hash": previous.robots_hash, "current_hash": robots_hash},
                )
            )
        if previous.home_title and home_title and previous.home_title != home_title:
            alerts.append(
                WatchdogAlert(
                    client_id=client_id,
                    domain=origin,
                    alert_type="home_title_changed",
                    severity="warning",
                    message=(
                        f"Il <title> della homepage è cambiato ('{previous.home_title}' -> "
                        f"'{home_title}')."
                    ),
                    details={"previous_title": previous.home_title, "current_title": home_title},
                )
            )

    for alert in alerts:
        db.add(alert)

    await db.commit()
    await db.refresh(snapshot)
    for alert in alerts:
        await db.refresh(alert)

    if notify and alerts:
        await _send_watchdog_notifications(db, origin, alerts, transport=transport)

    return snapshot, alerts
