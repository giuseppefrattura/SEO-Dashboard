from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import encrypt_value, get_current_user
from app.models.setting import AppSetting
from app.schemas.setting import SettingItemResponse, SettingsListResponse, SettingsUpdateRequest

MASKED_PLACEHOLDER = "••••••••"

router = APIRouter(
    prefix="/settings",
    tags=["settings"],
    dependencies=[Depends(get_current_user)],
)


@dataclass(frozen=True)
class SettingDefinition:
    key: str
    category: str
    label: str
    description: str
    is_secret: bool
    default: str = ""


SETTING_DEFINITIONS: tuple[SettingDefinition, ...] = (
    # LLM Providers
    SettingDefinition(
        key="default_llm_provider",
        category="llm",
        label="Provider LLM predefinito",
        description="Provider attivo per report e agente AI (openai, gemini, anthropic, ollama)",
        is_secret=False,
        default="ollama",
    ),
    SettingDefinition(
        key="ollama_base_url",
        category="llm",
        label="Ollama Base URL",
        description="Endpoint del server Ollama locale nell'homelab (es. http://host.docker.internal:11434)",
        is_secret=False,
        default="http://localhost:11434",
    ),
    SettingDefinition(
        key="openai_api_key",
        category="llm",
        label="OpenAI API Key",
        description="Chiave API OpenAI per modelli GPT",
        is_secret=True,
    ),
    SettingDefinition(
        key="gemini_api_key",
        category="llm",
        label="Google Gemini API Key",
        description="Chiave API Google Gemini",
        is_secret=True,
    ),
    SettingDefinition(
        key="anthropic_api_key",
        category="llm",
        label="Anthropic API Key",
        description="Chiave API Anthropic Claude",
        is_secret=True,
    ),
    # Google Search Console OAuth
    SettingDefinition(
        key="google_client_id",
        category="google_oauth",
        label="Google OAuth Client ID",
        description="Client ID OAuth 2.0 per Google Search Console",
        is_secret=False,
    ),
    SettingDefinition(
        key="google_client_secret",
        category="google_oauth",
        label="Google OAuth Client Secret",
        description="Client Secret OAuth 2.0 per Google Search Console",
        is_secret=True,
    ),
    SettingDefinition(
        key="google_redirect_uri",
        category="google_oauth",
        label="Google OAuth Redirect URI",
        description="URI di callback autorizzato nella Google Cloud Console",
        is_secret=False,
        default="http://localhost:8000/api/v1/gsc/oauth/callback",
    ),
    # Notifications
    SettingDefinition(
        key="smtp_host",
        category="notifications",
        label="SMTP Host",
        description="Server SMTP per invio report settimanali via email",
        is_secret=False,
    ),
    SettingDefinition(
        key="smtp_port",
        category="notifications",
        label="SMTP Port",
        description="Porta server SMTP (es. 587 o 465)",
        is_secret=False,
        default="587",
    ),
    SettingDefinition(
        key="smtp_user",
        category="notifications",
        label="SMTP Username",
        description="Utente autenticazione SMTP",
        is_secret=False,
    ),
    SettingDefinition(
        key="smtp_password",
        category="notifications",
        label="SMTP Password",
        description="Password o App Password SMTP",
        is_secret=True,
    ),
    SettingDefinition(
        key="smtp_from",
        category="notifications",
        label="Email Mittente",
        description="Indirizzo mittente dei report email",
        is_secret=False,
    ),
    SettingDefinition(
        key="telegram_bot_token",
        category="notifications",
        label="Telegram Bot Token",
        description="Token del bot Telegram per invio notifiche e report",
        is_secret=True,
    ),
    SettingDefinition(
        key="telegram_chat_id",
        category="notifications",
        label="Telegram Chat ID",
        description="ID chat o canale Telegram destinatario",
        is_secret=False,
    ),
    SettingDefinition(
        key="webhook_url",
        category="notifications",
        label="Webhook URL (Discord / Slack / n8n)",
        description="Endpoint webhook per alert e notifiche automatiche",
        is_secret=True,
    ),
    # MCP Server
    SettingDefinition(
        key="mcp_enabled",
        category="mcp",
        label="Server MCP Attivo",
        description="Abilita o disabilita l'endpoint JSON-RPC/SSE /api/v1/mcp",
        is_secret=False,
        default="false",
    ),
    SettingDefinition(
        key="mcp_api_key",
        category="mcp",
        label="MCP API Key",
        description="Chiave segreta per autenticare i client MCP esterni",
        is_secret=True,
    ),
    # White-Label Branding
    SettingDefinition(
        key="brand_name",
        category="branding",
        label="Nome Brand / Agenzia",
        description="Nome visualizzato nei report condivisi e nei PDF white-label",
        is_secret=False,
        default="SEO Dashboard",
    ),
    SettingDefinition(
        key="brand_logo_url",
        category="branding",
        label="Logo URL White-Label",
        description="URL pubblico del logo aziendale per i report condivisibili",
        is_secret=False,
    ),
    SettingDefinition(
        key="brand_primary_color",
        category="branding",
        label="Colore Primario (#HEX)",
        description="Colore accento esadecimale per intestazioni report (es. #4f46e5)",
        is_secret=False,
        default="#4f46e5",
    ),
    # Monitoring & SERP APIs
    SettingDefinition(
        key="pagespeed_api_key",
        category="monitoring",
        label="Google PageSpeed Insights API Key",
        description="Chiave API opzionale per limiti estesi su PageSpeed Insights v5",
        is_secret=True,
    ),
    SettingDefinition(
        key="serp_api_provider",
        category="monitoring",
        label="Provider SERP Rank Tracker",
        description="Provider per controlli posizioni SERP (searxng, serper, brave)",
        is_secret=False,
        default="searxng",
    ),
    SettingDefinition(
        key="serp_api_key",
        category="monitoring",
        label="SERP API Key (Serper / Brave)",
        description="Chiave API per Serper.dev o Brave Search",
        is_secret=True,
    ),
    SettingDefinition(
        key="serp_searxng_url",
        category="monitoring",
        label="SearXNG Search Endpoint",
        description="URL ricerca JSON SearXNG self-hosted",
        is_secret=False,
        default="http://localhost:8080/search",
    ),
)

DEFINITION_MAP: dict[str, SettingDefinition] = {d.key: d for d in SETTING_DEFINITIONS}


def _build_response(stored: dict[str, AppSetting]) -> SettingsListResponse:
    items: list[SettingItemResponse] = []
    for defn in SETTING_DEFINITIONS:
        row = stored.get(defn.key)
        raw_val = row.value if row is not None else defn.default
        has_value = bool(raw_val)
        display_value = MASKED_PLACEHOLDER if (defn.is_secret and has_value) else raw_val
        items.append(
            SettingItemResponse(
                key=defn.key,
                category=defn.category,
                label=defn.label,
                description=defn.description,
                is_secret=defn.is_secret,
                has_value=has_value,
                value=display_value,
                updated_at=row.updated_at if row is not None else None,
            )
        )
    return SettingsListResponse(items=items)


@router.get("", response_model=SettingsListResponse)
async def list_settings(db: Annotated[AsyncSession, Depends(get_db)]) -> SettingsListResponse:
    result = await db.execute(select(AppSetting))
    stored = {row.key: row for row in result.scalars().all()}
    return _build_response(stored)


@router.put("", response_model=SettingsListResponse)
async def update_settings(
    payload: SettingsUpdateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SettingsListResponse:
    unknown_keys = [key for key in payload.values if key not in DEFINITION_MAP]
    if unknown_keys:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown setting keys: {', '.join(unknown_keys)}",
        )

    result = await db.execute(select(AppSetting))
    stored = {row.key: row for row in result.scalars().all()}

    for key, incoming_val in payload.values.items():
        defn = DEFINITION_MAP[key]
        existing = stored.get(key)

        if defn.is_secret and incoming_val in ("", MASKED_PLACEHOLDER):
            # Preserve existing encrypted secret unless explicitly replaced.
            continue

        stored_val = encrypt_value(incoming_val) if defn.is_secret else incoming_val
        if existing is None:
            row = AppSetting(
                key=key,
                category=defn.category,
                value=stored_val,
                is_secret=defn.is_secret,
            )
            db.add(row)
            stored[key] = row
        else:
            existing.value = stored_val
            existing.is_secret = defn.is_secret

    await db.commit()
    for row in stored.values():
        await db.refresh(row)
    return _build_response(stored)
