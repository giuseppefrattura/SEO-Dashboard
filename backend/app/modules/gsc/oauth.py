from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_value, encrypt_value
from app.core.settings_store import get_decrypted_settings
from app.models.gsc import GscConnection

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GSC_SITES_ENDPOINT = "https://www.googleapis.com/webmasters/v3/sites"
GSC_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"


class GscOAuthError(RuntimeError):
    """Raised when Google OAuth configuration or token exchange fails."""


async def build_oauth_url(
    db: AsyncSession,
    state: str,
    redirect_uri_override: str | None = None,
) -> str:
    """Build the Google OAuth 2.0 authorization URL for Search Console."""
    settings = await get_decrypted_settings(db)
    client_id = settings.get("google_client_id", "").strip()
    redirect_uri = (
        redirect_uri_override
        or settings.get("google_redirect_uri", "").strip()
        or "http://localhost:8000/api/v1/gsc/oauth/callback"
    )
    if not client_id:
        raise GscOAuthError("Google OAuth Client ID non configurato in Impostazioni")

    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GSC_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"


async def exchange_code_for_tokens(
    db: AsyncSession,
    code: str,
    redirect_uri_override: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    """Exchange an authorization code for access and refresh tokens."""
    settings = await get_decrypted_settings(db)
    client_id = settings.get("google_client_id", "").strip()
    client_secret = settings.get("google_client_secret", "").strip()
    redirect_uri = (
        redirect_uri_override
        or settings.get("google_redirect_uri", "").strip()
        or "http://localhost:8000/api/v1/gsc/oauth/callback"
    )
    if not client_id or not client_secret:
        raise GscOAuthError("Google OAuth Client ID o Client Secret mancanti in Impostazioni")

    client_kwargs: dict = {"timeout": httpx.Timeout(30.0)}
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        resp = await client.post(
            GOOGLE_TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        resp.raise_for_status()
        return resp.json()


async def refresh_access_token(
    db: AsyncSession,
    connection: GscConnection,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """Return a valid access token for the connection, refreshing if expired."""
    now = datetime.now(UTC)
    if connection.encrypted_access_token and connection.token_expires_at:
        expires_at = connection.token_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at > now + timedelta(minutes=2):
            return decrypt_value(connection.encrypted_access_token)

    if not connection.encrypted_refresh_token:
        raise GscOAuthError("Refresh token GSC mancante; ricollegare l'account Google")

    settings = await get_decrypted_settings(db)
    client_id = settings.get("google_client_id", "").strip()
    client_secret = settings.get("google_client_secret", "").strip()
    if not client_id or not client_secret:
        raise GscOAuthError("Google OAuth Client ID o Client Secret mancanti in Impostazioni")

    refresh_token = decrypt_value(connection.encrypted_refresh_token)
    client_kwargs: dict = {"timeout": httpx.Timeout(30.0)}
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        resp = await client.post(
            GOOGLE_TOKEN_ENDPOINT,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        resp.raise_for_status()
        data = resp.json()

    access_token = data["access_token"]
    expires_in = int(data.get("expires_in", 3600))
    connection.encrypted_access_token = encrypt_value(access_token)
    connection.token_expires_at = now + timedelta(seconds=expires_in)
    await db.commit()
    return access_token


async def list_gsc_properties(
    access_token: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[dict]:
    """Fetch verified properties (sc-domain: and URL-prefix) from Search Console."""
    client_kwargs: dict = {"timeout": httpx.Timeout(30.0)}
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        resp = await client.get(
            GSC_SITES_ENDPOINT,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        resp.raise_for_status()
        entries = resp.json().get("siteEntry") or []
    return [
        {
            "site_url": item.get("siteUrl", ""),
            "permission_level": item.get("permissionLevel", ""),
        }
        for item in entries
        if item.get("siteUrl")
    ]
