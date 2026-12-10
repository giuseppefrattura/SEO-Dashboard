import asyncio
import smtplib
from email.message import EmailMessage

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings_store import get_decrypted_settings
from app.models.gsc import WeeklyReport


def _send_smtp_sync(
    host: str,
    port: int,
    user: str,
    password: str,
    sender: str,
    recipient: str,
    subject: str,
    body: str,
) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender or user
    msg["To"] = recipient
    msg.set_content(body)

    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.ehlo()
        if port in (587, 2525):
            smtp.starttls()
            smtp.ehlo()
        if user and password:
            smtp.login(user, password)
        smtp.send_message(msg)


async def dispatch_report_notifications(
    db: AsyncSession,
    report: WeeklyReport,
    client_name: str,
    channels: list[str],
    email_to: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, str]:
    """Dispatch a weekly report over Email SMTP, Telegram, and/or Webhook."""
    settings = await get_decrypted_settings(db)
    results: dict[str, str] = {}

    client_kwargs: dict = {"timeout": httpx.Timeout(20.0)}
    if transport is not None:
        client_kwargs["transport"] = transport

    subject = (
        f"Report Settimanale SEO - {client_name} ({report.period_start} -> {report.period_end})"
    )
    short_text = (
        f"*{subject}*\n\n"
        f"{report.ai_executive_summary}\n\n"
        f"Problemi rilevati: {len(report.problems)} | Opportunità: {len(report.opportunities)}"
    )

    for channel in channels:
        ch = channel.strip().lower()
        if ch == "email":
            host = settings.get("smtp_host", "").strip()
            port = int(settings.get("smtp_port", "587") or 587)
            user = settings.get("smtp_user", "").strip()
            password = settings.get("smtp_password", "").strip()
            sender = settings.get("smtp_from", "").strip() or user
            recipient = (email_to or sender).strip()
            if not host or not recipient:
                results["email"] = "skipped: SMTP non configurato"
                continue
            await asyncio.to_thread(
                _send_smtp_sync,
                host,
                port,
                user,
                password,
                sender,
                recipient,
                subject,
                report.markdown_body,
            )
            results["email"] = "sent"

        elif ch == "telegram":
            bot_token = settings.get("telegram_bot_token", "").strip()
            chat_id = settings.get("telegram_chat_id", "").strip()
            if not bot_token or not chat_id:
                results["telegram"] = "skipped: Telegram non configurato"
                continue
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.post(
                    f"https://api.telegram.org/bot{bot_token}/sendMessage",
                    json={
                        "chat_id": chat_id,
                        "text": short_text[:4000],
                        "parse_mode": "Markdown",
                    },
                )
                resp.raise_for_status()
            results["telegram"] = "sent"

        elif ch == "webhook":
            webhook_url = settings.get("webhook_url", "").strip()
            if not webhook_url:
                results["webhook"] = "skipped: Webhook URL non configurato"
                continue
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.post(
                    webhook_url,
                    json={
                        "title": subject,
                        "content": short_text,
                        "text": short_text,
                        "client": client_name,
                        "period_start": report.period_start.isoformat(),
                        "period_end": report.period_end.isoformat(),
                        "summary": report.summary_data,
                        "action_items": report.action_items,
                    },
                )
                resp.raise_for_status()
            results["webhook"] = "sent"
        else:
            results[ch] = f"unsupported channel: {ch}"

    sent_list = list(
        dict.fromkeys(
            [*(report.sent_channels or []), *(k for k, v in results.items() if v == "sent")]
        )
    )
    report.sent_channels = sent_list
    await db.commit()
    return results
