from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timezone
from typing import Optional
from fastapi import Cookie, Depends, Header, HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import ApiKey, User
from fastapi.responses import RedirectResponse


SESSION_COOKIE_NAME = "ulm_session"
SESSION_MAX_AGE = 60 * 60 * 24  # 24 hours
serializer = URLSafeTimedSerializer(settings.SECRET_KEY, salt="ulm-session-salt")


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, expected_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return hmac.compare_digest(actual, expected)


def create_session_token(user_id: int, role: str) -> str:
    return serializer.dumps({"uid": user_id, "role": role})


def parse_session_token(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    try:
        return serializer.loads(token, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(f"{settings.SECRET_KEY}:{raw_key}".encode("utf-8")).hexdigest()


def generate_api_key_pair() -> tuple[str, str, str]:
    raw_secret = secrets.token_urlsafe(24)
    raw_key = f"ulm_live_{raw_secret}"
    prefix = raw_key[:16]
    return raw_key, prefix, hash_api_key(raw_key)


def get_optional_current_user(
    request: Request,
    db: Session = Depends(get_db),
    session_cookie: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
) -> Optional[User]:
    if x_api_key:
        key_hash = hash_api_key(x_api_key.strip())
        api_key_obj = db.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active.is_(True)))
        if api_key_obj:
            user = db.scalar(select(User).where(User.id == api_key_obj.user_id, User.is_active.is_(True)))
            if user:
                api_key_obj.last_used_at = datetime.now(timezone.utc)
                db.commit()
                request.state.auth_method = "api_key"
                return user

    payload = parse_session_token(session_cookie)
    if payload and "uid" in payload:
        user = db.scalar(select(User).where(User.id == payload["uid"], User.is_active.is_(True)))
        if user:
            request.state.auth_method = "session"
            return user

    return None


def get_current_user(user: Optional[User] = Depends(get_optional_current_user)) -> User:
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user


def require_roles(*allowed_roles: str):
    def _role_guard(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return _role_guard


def require_page_roles(*allowed_roles: str):
    def _page_guard(user: Optional[User] = Depends(get_optional_current_user)):
        if not user:
            return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
        if user.role not in allowed_roles:
            target = (
                "/dashboard/owner"
                if user.role == "owner"
                else "/dashboard/developer"
                if user.role == "developer"
                else "/portal/client"
            )
            return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
        return user

    return _page_guard