import base64
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_value
from app.models.agent import ContentCard, PublishConnector


class PublishError(RuntimeError):
    """Raised when publishing a ContentCard to a connector fails."""


def build_markdown_frontmatter(card: ContentCard) -> str:
    """Serialize a ContentCard into Markdown with YAML frontmatter for static sites / Git."""
    frontmatter = [
        "---",
        f'title: "{card.title.replace(chr(34), chr(39))}"',
        f'slug: "{card.slug}"',
        f'meta_title: "{card.meta_title.replace(chr(34), chr(39))}"',
        f'meta_description: "{card.meta_description.replace(chr(34), chr(39))}"',
        f"tags: {json.dumps(card.tags, ensure_ascii=False)}",
        f"categories: {json.dumps(card.categories, ensure_ascii=False)}",
        f"status: {card.status}",
        f'date: "{datetime.now(UTC).isoformat()}"',
        "---",
        "",
    ]
    return "\n".join(frontmatter) + card.markdown_body


async def publish_card(
    db: AsyncSession,
    card: ContentCard,
    connector: PublishConnector,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    """Publish an approved ContentCard to WordPress REST API, Webhook, or Markdown/Git export."""
    creds: dict = {}
    if connector.encrypted_credentials:
        creds = json.loads(decrypt_value(connector.encrypted_credentials))

    client_kwargs: dict = {"timeout": httpx.Timeout(30.0)}
    if transport is not None:
        client_kwargs["transport"] = transport

    published_url = card.published_url or ""

    if connector.connector_type == "wordpress":
        endpoint = connector.endpoint_url.rstrip("/")
        if not endpoint:
            raise PublishError("Endpoint WordPress non configurato")
        wp_user = creds.get("username", "")
        wp_pass = creds.get("application_password", "")
        auth_token = base64.b64encode(f"{wp_user}:{wp_pass}".encode()).decode("ascii")
        wp_status = (connector.config or {}).get("post_status", "publish")

        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.post(
                f"{endpoint}/wp-json/wp/v2/posts",
                headers={"Authorization": f"Basic {auth_token}"},
                json={
                    "title": card.title,
                    "slug": card.slug,
                    "content": card.html_body or card.markdown_body,
                    "excerpt": card.meta_description,
                    "status": wp_status,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        published_url = data.get("link") or f"{endpoint}/{card.slug}"

    elif connector.connector_type == "webhook":
        endpoint = connector.endpoint_url.strip()
        if not endpoint:
            raise PublishError("Webhook URL non configurato")
        headers = {}
        bearer = creds.get("bearer_token", "").strip()
        if bearer:
            headers["Authorization"] = f"Bearer {bearer}"

        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.post(
                endpoint,
                headers=headers,
                json={
                    "id": str(card.id),
                    "title": card.title,
                    "slug": card.slug,
                    "meta_title": card.meta_title,
                    "meta_description": card.meta_description,
                    "structured_fields": card.structured_fields,
                    "markdown_body": card.markdown_body,
                    "html_body": card.html_body,
                    "json_ld": card.json_ld,
                    "tags": card.tags,
                    "categories": card.categories,
                    "citations": card.citations,
                },
            )
            resp.raise_for_status()
            try:
                data = resp.json()
                published_url = data.get("url") or endpoint
            except ValueError:
                published_url = endpoint

    elif connector.connector_type == "markdown_git":
        content = build_markdown_frontmatter(card)
        output_dir = (connector.config or {}).get("output_dir", "").strip()
        if output_dir:
            target_dir = Path(output_dir)
            target_dir.mkdir(parents=True, exist_ok=True)
            file_path = target_dir / f"{card.slug}.md"
            file_path.write_text(content, encoding="utf-8")
            published_url = str(file_path)
        else:
            published_url = f"markdown://{card.slug}.md"
    else:
        raise PublishError(f"Tipo connettore non supportato: {connector.connector_type}")

    card.status = "published"
    card.published_url = published_url
    card.published_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(card)
    return {"status": "published", "published_url": published_url}
