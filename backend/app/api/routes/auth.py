from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import (
    AuthUser,
    create_access_token,
    get_current_auth_user,
    verify_admin_credentials,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    if verify_admin_credentials(payload.username, payload.password):
        token, expires_in = create_access_token(payload.username, role="admin")
        return TokenResponse(access_token=token, expires_in=expires_in)

    db_user = (
        await db.execute(select(User).where(User.username == payload.username))
    ).scalar_one_or_none()
    if (
        db_user is None
        or not db_user.is_active
        or not verify_password(payload.password, db_user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    token, expires_in = create_access_token(
        db_user.username,
        role=db_user.role,
        user_id=str(db_user.id),
    )
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.get("/me", response_model=UserResponse)
async def get_me(auth_user: Annotated[AuthUser, Depends(get_current_auth_user)]) -> UserResponse:
    return UserResponse(username=auth_user.username, role=auth_user.role)
