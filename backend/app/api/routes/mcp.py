import hmac
import json
import secrets
from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Response, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_access_token, decrypt_value, encrypt_value, get_current_user
from app.models.setting import AppSetting
from app.modules.mcp import MCP_PROTOCOL_VERSION, MCP_TOOLS, handle_jsonrpc_message

DbSession = Annotated[AsyncSession, Depends(get_db)]

router = APIRouter(prefix="/mcp", tags=["mcp"])


class McpToggleRequest(BaseModel):
    enabled: bool


class McpStatusResponse(BaseModel):
    enabled: bool
    env_default: bool
    has_api_key: bool
    endpoint_path: str
    protocol_version: str
    tools: list[dict]


class McpApiKeyRotateResponse(BaseModel):
    api_key: str
    has_api_key: bool


async def is_mcp_enabled(db: AsyncSession) -> bool:
    """Resolve runtime MCP enabled state from DB override or .env default."""
    row = await db.get(AppSetting, "mcp_enabled")
    if row is not None and row.value != "":
        return row.value.strip().lower() in ("true", "1", "yes", "on")
    return get_settings().mcp_enabled


async def _ensure_mcp_enabled(db: AsyncSession) -> None:
    if not await is_mcp_enabled(db):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "MCP server is currently disabled. Enable it in Settings or via MCP_ENABLED=true."
            ),
        )


async def _verify_mcp_auth(
    db: AsyncSession,
    authorization: str | None,
    x_mcp_api_key: str | None,
) -> None:
    bearer_token = ""
    if authorization and authorization.lower().startswith("bearer "):
        bearer_token = authorization.split(" ", 1)[1].strip()

    candidate_key = (x_mcp_api_key or "").strip() or bearer_token
    if not candidate_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing MCP API key or Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    key_row = await db.get(AppSetting, "mcp_api_key")
    if key_row is not None and key_row.value:
        try:
            stored_key = decrypt_value(key_row.value)
        except ValueError:
            stored_key = ""
        if stored_key and hmac.compare_digest(
            candidate_key.encode("utf-8"), stored_key.encode("utf-8")
        ):
            return

    if bearer_token:
        decode_access_token(bearer_token)
        return

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid MCP API key",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def _build_status(db: AsyncSession) -> McpStatusResponse:
    enabled = await is_mcp_enabled(db)
    key_row = await db.get(AppSetting, "mcp_api_key")
    has_key = bool(key_row is not None and key_row.value)
    return McpStatusResponse(
        enabled=enabled,
        env_default=get_settings().mcp_enabled,
        has_api_key=has_key,
        endpoint_path="/api/v1/mcp",
        protocol_version=MCP_PROTOCOL_VERSION,
        tools=MCP_TOOLS,
    )


# --- Admin Management Routes (always available to authenticated admin) ---


@router.get("/status", response_model=McpStatusResponse)
async def get_mcp_status(
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> McpStatusResponse:
    return await _build_status(db)


@router.put("/toggle", response_model=McpStatusResponse)
async def toggle_mcp_server(
    payload: McpToggleRequest,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> McpStatusResponse:
    row = await db.get(AppSetting, "mcp_enabled")
    val_str = "true" if payload.enabled else "false"
    if row is None:
        db.add(AppSetting(key="mcp_enabled", category="mcp", value=val_str, is_secret=False))
    else:
        row.value = val_str
    await db.commit()
    return await _build_status(db)


@router.post("/api-key/rotate", response_model=McpApiKeyRotateResponse)
async def rotate_mcp_api_key(
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> McpApiKeyRotateResponse:
    raw_key = f"seomcp_{secrets.token_urlsafe(32)}"
    encrypted = encrypt_value(raw_key)
    row = await db.get(AppSetting, "mcp_api_key")
    if row is None:
        db.add(AppSetting(key="mcp_api_key", category="mcp", value=encrypted, is_secret=True))
    else:
        row.value = encrypted
        row.is_secret = True
    await db.commit()
    return McpApiKeyRotateResponse(api_key=raw_key, has_api_key=True)


# --- MCP Streamable HTTP / JSON-RPC 2.0 Routes (gated by runtime toggle) ---


@router.post("")
async def mcp_jsonrpc_endpoint(
    db: DbSession,
    payload: Annotated[dict | list, Body()],
    authorization: Annotated[str | None, Header()] = None,
    x_mcp_api_key: Annotated[str | None, Header(alias="X-MCP-API-Key")] = None,
) -> Response:
    await _ensure_mcp_enabled(db)
    await _verify_mcp_auth(db, authorization, x_mcp_api_key)

    if isinstance(payload, list):
        responses = []
        for item in payload:
            res = await handle_jsonrpc_message(db, item)
            if res is not None:
                responses.append(res)
        if not responses:
            return Response(status_code=status.HTTP_202_ACCEPTED)
        return JSONResponse(content=responses)

    result = await handle_jsonrpc_message(db, payload)
    if result is None:
        return Response(status_code=status.HTTP_202_ACCEPTED)
    return JSONResponse(content=result)


@router.get("")
async def mcp_sse_endpoint(
    db: DbSession,
    authorization: Annotated[str | None, Header()] = None,
    x_mcp_api_key: Annotated[str | None, Header(alias="X-MCP-API-Key")] = None,
) -> StreamingResponse:
    await _ensure_mcp_enabled(db)
    await _verify_mcp_auth(db, authorization, x_mcp_api_key)

    async def stream() -> AsyncGenerator[str, None]:
        ready_event = {
            "server": "seo-dashboard-mcp",
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "endpoint": "/api/v1/mcp",
        }
        yield f"event: endpoint\ndata: {json.dumps(ready_event)}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
