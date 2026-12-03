from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ConflictError
from app.database.session import get_db_session
from app.models.enums import RoleName
from app.models.user import DeveloperProfile, RefreshToken, Role, User
from app.schemas.auth import (
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.security.passwords import hash_password, verify_password
from app.security.tokens import (
    create_access_token,
    generate_refresh_token,
    hash_opaque_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


async def _get_or_create_role(session: AsyncSession, role_name: str) -> Role:
    stmt = select(Role).where(Role.name == role_name)
    role = (await session.execute(stmt)).scalar_one_or_none()
    if not role:
        role = Role(name=role_name, description=f"{role_name.capitalize()} role")
        session.add(role)
        await session.flush()
    return role


@router.post("/register", response_model=UserResponse, status_code=201)
async def register_user(
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db_session),
) -> UserResponse:
    email_norm = payload.email.lower().strip()
    existing = (await session.execute(select(User).where(User.email == email_norm))).scalar_one_or_none()
    if existing:
        raise ConflictError("An account with this email already exists")

    role_enum = RoleName.DEVELOPER if payload.role == "developer" else RoleName.CUSTOMER
    role = await _get_or_create_role(session, role_enum.value)

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
        is_verified=True,
        roles=[role],
    )
    session.add(user)
    await session.flush()

    if role_enum == RoleName.DEVELOPER:
        org_name = payload.organization_name or f"{payload.full_name.strip()} Studio"
        dev_profile = DeveloperProfile(
            user_id=user.id,
            organization_name=org_name,
            support_email=email_norm,
            is_approved=True,
        )
        session.add(dev_profile)

    await session.commit()
    refreshed = (
        await session.execute(
            select(User).options(selectinload(User.roles)).where(User.id == user.id)
        )
    ).scalar_one()

    return UserResponse(
        id=refreshed.id,
        email=refreshed.email,
        full_name=refreshed.full_name,
        is_active=refreshed.is_active,
        is_verified=refreshed.is_verified,
        roles=[r.name for r in refreshed.roles],
        created_at=refreshed.created_at,
        last_login_at=refreshed.last_login_at,
    )


@router.post("/login", response_model=TokenResponse)
async def login_user(
    payload: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    email_norm = payload.email.lower().strip()
    stmt = select(User).options(selectinload(User.roles)).where(User.email == email_norm, User.deleted_at.is_(None))
    user = (await session.execute(stmt)).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise AuthenticationError("Invalid email or password")
    if not user.is_active:
        raise AuthenticationError("Account is disabled")

    now = datetime.now(timezone.utc)
    user.last_login_at = now
    role_names = [r.name for r in user.roles]
    access_token, _ = create_access_token(subject=str(user.id), roles=role_names)

    raw_refresh, refresh_hash, refresh_exp = generate_refresh_token()
    rt_record = RefreshToken(
        user_id=user.id,
        token_hash=refresh_hash,
        expires_at=refresh_exp,
        user_agent=request.headers.get("User-Agent"),
        ip_address=request.client.host if request.client else None,
    )
    session.add(rt_record)
    await session.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        token_type="bearer",
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    payload: RefreshTokenRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    token_hash = hash_opaque_token(payload.refresh_token)
    stmt = (
        select(RefreshToken)
        .options(selectinload(RefreshToken.user).selectinload(User.roles))
        .where(RefreshToken.token_hash == token_hash)
    )
    rt = (await session.execute(stmt)).scalar_one_or_none()
    now = datetime.now(timezone.utc)

    if not rt or rt.revoked_at is not None or rt.expires_at <= now:
        raise AuthenticationError("Invalid or expired refresh token")

    rt.revoked_at = now
    raw_new_refresh, new_hash, new_exp = generate_refresh_token()
    rt.replaced_by_hash = new_hash

    new_rt = RefreshToken(
        user_id=rt.user_id,
        token_hash=new_hash,
        expires_at=new_exp,
        user_agent=request.headers.get("User-Agent"),
        ip_address=request.client.host if request.client else None,
    )
    session.add(new_rt)

    role_names = [r.name for r in rt.user.roles]
    access_token, _ = create_access_token(subject=str(rt.user_id), roles=role_names)
    await session.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_new_refresh,
        token_type="bearer",
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/logout", status_code=204)
async def logout_user(
    payload: RefreshTokenRequest,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    token_hash = hash_opaque_token(payload.refresh_token)
    stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    rt = (await session.execute(stmt)).scalar_one_or_none()
    if rt and rt.revoked_at is None:
        rt.revoked_at = datetime.now(timezone.utc)
        await session.commit()