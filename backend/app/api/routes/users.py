import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import AuthUser, hash_password, require_admin
from app.models.user import User, UserClientAccess

DbSession = Annotated[AsyncSession, Depends(get_db)]

router = APIRouter(
    prefix="/users",
    tags=["users"],
    dependencies=[Depends(require_admin)],
)


class ClientAccessEntry(BaseModel):
    client_id: uuid.UUID
    role: str = Field(default="viewer", pattern="^(editor|viewer)$")


class ClientAccessResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    role: str


class AppUserCreate(BaseModel):
    username: str = Field(..., min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=255)
    password: str = Field(..., min_length=6, max_length=200)
    role: str = Field(default="viewer", pattern="^(admin|editor|viewer)$")
    is_active: bool = True


class AppUserUpdate(BaseModel):
    email: str | None = None
    password: str | None = Field(default=None, min_length=6, max_length=200)
    role: str | None = Field(default=None, pattern="^(admin|editor|viewer)$")
    is_active: bool | None = None


class AppUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    email: str | None
    role: str
    is_active: bool
    created_at: datetime
    client_access: list[ClientAccessResponse] = Field(default_factory=list)


@router.get("", response_model=list[AppUserResponse])
async def list_users(db: DbSession) -> list[User]:
    rows = (await db.execute(select(User).order_by(User.created_at.desc()))).scalars().all()
    return list(rows)


@router.post("", response_model=AppUserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: AppUserCreate,
    db: DbSession,
    _: Annotated[AuthUser, Depends(require_admin)],
) -> User:
    existing = (
        await db.execute(select(User).where(User.username == payload.username.strip()))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User '{payload.username}' already exists",
        )
    user = User(
        username=payload.username.strip(),
        email=payload.email.strip() if payload.email else None,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user, attribute_names=["client_access"])
    return user


@router.patch("/{user_id}", response_model=AppUserResponse)
async def update_user(
    user_id: uuid.UUID,
    payload: AppUserUpdate,
    db: DbSession,
) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if payload.email is not None:
        user.email = payload.email.strip() or None
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    await db.commit()
    await db.refresh(user, attribute_names=["client_access"])
    return user


@router.put("/{user_id}/clients", response_model=AppUserResponse)
async def set_user_clients(
    user_id: uuid.UUID,
    assignments: list[ClientAccessEntry],
    db: DbSession,
) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    await db.execute(delete(UserClientAccess).where(UserClientAccess.user_id == user_id))
    for item in assignments:
        db.add(
            UserClientAccess(
                user_id=user_id,
                client_id=item.client_id,
                role=item.role,
            )
        )
    await db.commit()
    await db.refresh(user, attribute_names=["client_access"])
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: uuid.UUID, db: DbSession) -> Response:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    await db.delete(user)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
