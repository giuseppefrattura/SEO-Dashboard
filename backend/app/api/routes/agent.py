import asyncio
import json
import uuid
from collections.abc import AsyncGenerator
from typing import Annotated

import httpx
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status,
)
from fastapi.responses import StreamingResponse
from redis.asyncio import from_url as redis_from_url
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_access_token, encrypt_value, get_current_user
from app.models.agent import (
    AgentRun,
    CardTemplate,
    ContentCard,
    DiscoverySource,
    PublishConnector,
)
from app.models.client import Client
from app.modules.agent.pipeline import _markdown_to_html, run_agent_pipeline
from app.modules.agent.publisher import PublishError, build_markdown_frontmatter, publish_card
from app.schemas.agent import (
    AgentRunCreate,
    AgentRunResponse,
    CardTemplateCreate,
    CardTemplateResponse,
    ContentCardResponse,
    ContentCardUpdate,
    DiscoverySourceCreate,
    DiscoverySourceResponse,
    DiscoverySourceUpdate,
    PublishCardRequest,
    PublishConnectorCreate,
    PublishConnectorResponse,
)

DbSession = Annotated[AsyncSession, Depends(get_db)]

router = APIRouter(prefix="/agent", tags=["agent"])


async def _get_client_or_404(client_id: uuid.UUID, db: AsyncSession) -> Client:
    client = await db.get(Client, client_id)
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return client


async def _enqueue_agent_run(
    run_id: uuid.UUID,
    max_cards: int,
    background_tasks: BackgroundTasks,
) -> None:
    settings = get_settings()
    try:
        pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await pool.enqueue_job("execute_agent_run_job", str(run_id), max_cards)
            return
        finally:
            await pool.aclose()
    except Exception:
        background_tasks.add_task(run_agent_pipeline, run_id, max_cards)


# --- Discovery Sources ---


@router.get("/sources", response_model=list[DiscoverySourceResponse])
async def list_sources(
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    client_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[DiscoverySource]:
    stmt = select(DiscoverySource).order_by(DiscoverySource.created_at.desc())
    if client_id is not None:
        stmt = stmt.where(DiscoverySource.client_id == client_id)
    return list((await db.execute(stmt)).scalars().all())


@router.post(
    "/sources", response_model=DiscoverySourceResponse, status_code=status.HTTP_201_CREATED
)
async def create_source(
    payload: DiscoverySourceCreate,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> DiscoverySource:
    await _get_client_or_404(payload.client_id, db)
    source = DiscoverySource(**payload.model_dump())
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


@router.patch("/sources/{source_id}", response_model=DiscoverySourceResponse)
async def update_source(
    source_id: uuid.UUID,
    payload: DiscoverySourceUpdate,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> DiscoverySource:
    source = await db.get(DiscoverySource, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    for field_name, val in payload.model_dump(exclude_unset=True).items():
        setattr(source, field_name, val)
    await db.commit()
    await db.refresh(source)
    return source


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    source_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> Response:
    source = await db.get(DiscoverySource, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    await db.delete(source)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Card Templates ---


@router.get("/templates", response_model=list[CardTemplateResponse])
async def list_templates(
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    client_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[CardTemplate]:
    stmt = select(CardTemplate).order_by(CardTemplate.created_at.desc())
    if client_id is not None:
        stmt = stmt.where(
            (CardTemplate.client_id == client_id) | (CardTemplate.client_id.is_(None))
        )
    return list((await db.execute(stmt)).scalars().all())


@router.post("/templates", response_model=CardTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: CardTemplateCreate,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> CardTemplate:
    if payload.client_id is not None:
        await _get_client_or_404(payload.client_id, db)
    template = CardTemplate(**payload.model_dump())
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return template


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> Response:
    template = await db.get(CardTemplate, template_id)
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    await db.delete(template)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Agent Runs & SSE Stream ---


@router.post("/runs", response_model=AgentRunResponse, status_code=status.HTTP_201_CREATED)
async def start_agent_run(
    payload: AgentRunCreate,
    background_tasks: BackgroundTasks,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> AgentRun:
    await _get_client_or_404(payload.client_id, db)
    run = AgentRun(
        client_id=payload.client_id,
        source_id=payload.source_id,
        template_id=payload.template_id,
        status="pending",
        current_step="queued",
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    await _enqueue_agent_run(run.id, payload.max_cards, background_tasks)
    return run


@router.get("/runs", response_model=list[AgentRunResponse])
async def list_agent_runs(
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    client_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[AgentRun]:
    stmt = select(AgentRun).order_by(AgentRun.created_at.desc())
    if client_id is not None:
        stmt = stmt.where(AgentRun.client_id == client_id)
    return list((await db.execute(stmt)).scalars().all())


@router.get("/runs/{run_id}", response_model=AgentRunResponse)
async def get_agent_run(
    run_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> AgentRun:
    run = await db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found")
    return run


@router.get("/runs/{run_id}/stream")
async def stream_agent_run(
    run_id: uuid.UUID,
    db: DbSession,
    token: Annotated[str | None, Query()] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    raw_token = token
    if not raw_token and authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
        )
    decode_access_token(raw_token)
    run = await db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found")

    async def event_generator() -> AsyncGenerator[str, None]:
        initial = {
            "status": run.status,
            "current_step": run.current_step,
            "items_discovered": run.items_discovered,
            "cards_created": run.cards_created,
            "logs": run.logs,
        }
        yield f"data: {json.dumps(initial)}\n\n"
        if run.status in ("completed", "failed"):
            return

        settings = get_settings()
        pubsub = None
        redis_client = None
        try:
            redis_client = redis_from_url(settings.redis_url, socket_connect_timeout=1)
            await redis_client.ping()
            pubsub = redis_client.pubsub()
            await pubsub.subscribe(f"agent:progress:{run_id}")
        except Exception:
            pubsub = None

        try:
            if pubsub is not None:
                for _ in range(120):
                    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    if msg and msg.get("data"):
                        data_str = (
                            msg["data"].decode("utf-8")
                            if isinstance(msg["data"], bytes)
                            else str(msg["data"])
                        )
                        yield f"data: {data_str}\n\n"
                        if json.loads(data_str).get("status") in ("completed", "failed"):
                            return
                    else:
                        await asyncio.sleep(0.2)
            else:
                for _ in range(60):
                    await asyncio.sleep(0.5)
                    await db.refresh(run)
                    payload = {
                        "status": run.status,
                        "current_step": run.current_step,
                        "items_discovered": run.items_discovered,
                        "cards_created": run.cards_created,
                        "logs": run.logs,
                    }
                    yield f"data: {json.dumps(payload)}\n\n"
                    if run.status in ("completed", "failed"):
                        return
        finally:
            if pubsub is not None:
                await pubsub.unsubscribe(f"agent:progress:{run_id}")
                await pubsub.aclose()
            if redis_client is not None:
                await redis_client.aclose()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- Content Cards Editorial Queue ---


@router.get("/cards", response_model=list[ContentCardResponse])
async def list_cards(
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    client_id: Annotated[uuid.UUID | None, Query()] = None,
    card_status: Annotated[str | None, Query(alias="status")] = None,
) -> list[ContentCard]:
    stmt = select(ContentCard).order_by(ContentCard.created_at.desc())
    if client_id is not None:
        stmt = stmt.where(ContentCard.client_id == client_id)
    if card_status:
        stmt = stmt.where(ContentCard.status == card_status)
    return list((await db.execute(stmt)).scalars().all())


@router.get("/cards/{card_id}", response_model=ContentCardResponse)
async def get_card(
    card_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> ContentCard:
    card = await db.get(ContentCard, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content card not found")
    return card


@router.patch("/cards/{card_id}", response_model=ContentCardResponse)
async def update_card(
    card_id: uuid.UUID,
    payload: ContentCardUpdate,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> ContentCard:
    card = await db.get(ContentCard, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content card not found")
    updates = payload.model_dump(exclude_unset=True)
    for field_name, val in updates.items():
        setattr(card, field_name, val)
    if "markdown_body" in updates:
        card.html_body = _markdown_to_html(card.markdown_body)
    await db.commit()
    await db.refresh(card)
    return card


@router.delete("/cards/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_card(
    card_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> Response:
    card = await db.get(ContentCard, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content card not found")
    await db.delete(card)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/cards/{card_id}/export-markdown")
async def export_card_markdown(
    card_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> Response:
    card = await db.get(ContentCard, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content card not found")
    content = build_markdown_frontmatter(card)
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{card.slug}.md"'},
    )


@router.post("/cards/{card_id}/publish")
async def publish_content_card(
    card_id: uuid.UUID,
    payload: PublishCardRequest,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> dict:
    card = await db.get(ContentCard, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content card not found")
    connector = await db.get(PublishConnector, payload.connector_id)
    if connector is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Publish connector not found"
        )
    try:
        return await publish_card(db, card, connector)
    except PublishError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Errore pubblicazione verso {connector.connector_type}: {exc}",
        ) from exc


# --- Publish Connectors ---


@router.get("/connectors", response_model=list[PublishConnectorResponse])
async def list_connectors(
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
    client_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[PublishConnector]:
    stmt = select(PublishConnector).order_by(PublishConnector.created_at.desc())
    if client_id is not None:
        stmt = stmt.where(PublishConnector.client_id == client_id)
    return list((await db.execute(stmt)).scalars().all())


@router.post(
    "/connectors",
    response_model=PublishConnectorResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_connector(
    payload: PublishConnectorCreate,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> PublishConnector:
    await _get_client_or_404(payload.client_id, db)
    encrypted_creds = encrypt_value(json.dumps(payload.credentials)) if payload.credentials else ""
    connector = PublishConnector(
        client_id=payload.client_id,
        name=payload.name,
        connector_type=payload.connector_type,
        endpoint_url=payload.endpoint_url,
        config=payload.config,
        encrypted_credentials=encrypted_creds,
        is_active=payload.is_active,
    )
    db.add(connector)
    await db.commit()
    await db.refresh(connector)
    return connector


@router.delete("/connectors/{connector_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connector(
    connector_id: uuid.UUID,
    db: DbSession,
    _: Annotated[str, Depends(get_current_user)],
) -> Response:
    connector = await db.get(PublishConnector, connector_id)
    if connector is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Publish connector not found"
        )
    await db.delete(connector)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
