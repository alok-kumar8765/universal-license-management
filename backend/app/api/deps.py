import uuid
from typing import List

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.database.session import get_db_session
from app.models.user import User
from app.security.tokens import decode_access_token


async def get_current_user(
    authorization: str = Header(default=""),
    session: AsyncSession = Depends(get_db_session),
) -> User:
    """Resolve and validate the current authenticated user from Bearer JWT."""

    if not authorization.startswith("Bearer "):
        raise AuthenticationError("Missing or malformed Bearer authorization header")

    token = authorization.removeprefix("Bearer ").strip()
    payload = decode_access_token(token)
    raw_sub = payload.get("sub")
    if not raw_sub:
        raise AuthenticationError("Token subject missing")

    try:
        user_uuid = uuid.UUID(str(raw_sub))
    except ValueError as exc:
        raise AuthenticationError("Invalid token subject format") from exc

    stmt = (
        select(User)
        .options(selectinload(User.roles), selectinload(User.developer_profile))
        .where(User.id == user_uuid, User.deleted_at.is_(None))
    )
    user = (await session.execute(stmt)).scalar_one_or_none()
    if not user or not user.is_active:
        raise AuthenticationError("User account is inactive or not found")

    return user


def require_roles(allowed_roles: List[str]):
    """Enforce role-based access control across Admin, Developer, and Customer routes."""

    async def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        user_role_names = {r.name.lower() for r in current_user.roles}
        if not user_role_names.intersection({r.lower() for r in allowed_roles}):
            raise PermissionDeniedError(
                message="You do not have permission to perform this action",
                details={"required_roles": allowed_roles},
            )
        return current_user

    return _role_guard