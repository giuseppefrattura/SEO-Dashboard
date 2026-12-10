import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import AuthUser, assert_client_access, get_current_auth_user
from app.models.client import Client, Competitor, Site
from app.models.user import UserClientAccess
from app.schemas.client import (
    ClientCreate,
    ClientResponse,
    ClientUpdate,
    CompetitorCreate,
    CompetitorResponse,
    SiteCreate,
    SiteResponse,
)

router = APIRouter(prefix="/clients", tags=["clients"])

DbSession = Annotated[AsyncSession, Depends(get_db)]
CurrentAuthUser = Annotated[AuthUser, Depends(get_current_auth_user)]


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or f"client-{uuid.uuid4().hex[:8]}"


async def _get_client_or_404(client_id: uuid.UUID, db: AsyncSession) -> Client:
    result = await db.execute(select(Client).where(Client.id == client_id))
    client = result.scalar_one_or_none()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return client


@router.get("", response_model=list[ClientResponse])
async def list_clients(db: DbSession, auth_user: CurrentAuthUser) -> list[Client]:
    if auth_user.role == "admin":
        result = await db.execute(select(Client).order_by(Client.created_at.desc()))
        return list(result.scalars().all())
    if auth_user.user_id is None:
        return []
    result = await db.execute(
        select(Client)
        .join(UserClientAccess, UserClientAccess.client_id == Client.id)
        .where(UserClientAccess.user_id == auth_user.user_id)
        .order_by(Client.created_at.desc())
    )
    return list(result.scalars().all())


@router.post("", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
async def create_client(
    payload: ClientCreate,
    db: DbSession,
    auth_user: CurrentAuthUser,
) -> Client:
    if auth_user.role not in ("admin", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admin or editor users can create clients",
        )
    slug = _slugify(payload.slug or payload.name)
    existing = await db.execute(select(Client).where(Client.slug == slug))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Client with slug '{slug}' already exists",
        )

    client = Client(name=payload.name.strip(), slug=slug, notes=payload.notes)
    db.add(client)
    await db.flush()
    if auth_user.user_id is not None and auth_user.role != "admin":
        db.add(UserClientAccess(user_id=auth_user.user_id, client_id=client.id, role="editor"))
    await db.commit()
    await db.refresh(client)
    return client


@router.get("/{client_id}", response_model=ClientResponse)
async def get_client(
    client_id: uuid.UUID,
    db: DbSession,
    auth_user: CurrentAuthUser,
) -> Client:
    await assert_client_access(db, auth_user, client_id, write=False)
    return await _get_client_or_404(client_id, db)


@router.patch("/{client_id}", response_model=ClientResponse)
async def update_client(
    client_id: uuid.UUID,
    payload: ClientUpdate,
    db: DbSession,
    auth_user: CurrentAuthUser,
) -> Client:
    await assert_client_access(db, auth_user, client_id, write=True)
    client = await _get_client_or_404(client_id, db)
    if payload.name is not None:
        client.name = payload.name.strip()
    if payload.notes is not None:
        client.notes = payload.notes
    await db.commit()
    await db.refresh(client)
    return client


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_client(
    client_id: uuid.UUID,
    db: DbSession,
    auth_user: CurrentAuthUser,
) -> Response:
    await assert_client_access(db, auth_user, client_id, write=True)
    client = await _get_client_or_404(client_id, db)
    await db.delete(client)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{client_id}/sites", response_model=SiteResponse, status_code=status.HTTP_201_CREATED)
async def add_site(
    client_id: uuid.UUID,
    payload: SiteCreate,
    db: DbSession,
    auth_user: CurrentAuthUser,
) -> Site:
    await assert_client_access(db, auth_user, client_id, write=True)
    await _get_client_or_404(client_id, db)
    site = Site(
        client_id=client_id,
        domain=payload.domain.strip(),
        gsc_property=payload.gsc_property.strip() if payload.gsc_property else None,
    )
    db.add(site)
    await db.commit()
    await db.refresh(site)
    return site


@router.delete("/{client_id}/sites/{site_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_site(
    client_id: uuid.UUID,
    site_id: uuid.UUID,
    db: DbSession,
    auth_user: CurrentAuthUser,
) -> Response:
    await assert_client_access(db, auth_user, client_id, write=True)
    result = await db.execute(select(Site).where(Site.id == site_id, Site.client_id == client_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
    await db.delete(site)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{client_id}/competitors",
    response_model=CompetitorResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_competitor(
    client_id: uuid.UUID,
    payload: CompetitorCreate,
    db: DbSession,
    auth_user: CurrentAuthUser,
) -> Competitor:
    await assert_client_access(db, auth_user, client_id, write=True)
    await _get_client_or_404(client_id, db)
    competitor = Competitor(
        client_id=client_id,
        domain=payload.domain.strip(),
        notes=payload.notes,
    )
    db.add(competitor)
    await db.commit()
    await db.refresh(competitor)
    return competitor


@router.delete("/{client_id}/competitors/{competitor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_competitor(
    client_id: uuid.UUID,
    competitor_id: uuid.UUID,
    db: DbSession,
    auth_user: CurrentAuthUser,
) -> Response:
    await assert_client_access(db, auth_user, client_id, write=True)
    result = await db.execute(
        select(Competitor).where(Competitor.id == competitor_id, Competitor.client_id == client_id)
    )
    competitor = result.scalar_one_or_none()
    if competitor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Competitor not found")
    await db.delete(competitor)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
