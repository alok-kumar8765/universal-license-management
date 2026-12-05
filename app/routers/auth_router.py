
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ApiKey, AuditLog, User
from app.schemas import (
    ApiKeyCreateRequest,
    ApiKeyCreatedResponse,
    ApiKeyItemResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)
from app.security import (
    SESSION_COOKIE_NAME,
    create_session_token,
    generate_api_key_pair,
    get_current_user,
    verify_password,
)
from app.database import get_db


router = APIRouter(prefix="/auth", tags=["Authentication"])


def _record_audit(
    db: Session,
    user_id: Optional[int],
    action: str,
    detail: str,
    request: Request,
) -> None:

    ip = request.client.host if request.client else "unknown"

    db.add(
        AuditLog(
            actor_user_id=user_id,
            action=action,
            detail=detail,
            ip_address=ip,
        )
    )

    db.commit()

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    clean_email = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == clean_email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    from app.security import hash_password

    new_user = User(
        email=clean_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        region=payload.region.strip().upper(),
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    _record_audit(db, new_user.id, "USER_REGISTERED", f"Email={clean_email} Role={new_user.role}", request)
    return new_user

@router.post("/login", response_model=UserResponse)
def login_json(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):

    user = db.scalar(
        select(User).where(
            User.email == payload.email.lower().strip()
        )
    )

    if (
        not user
        or not verify_password(payload.password, user.password_hash)
        or not user.is_active
    ):
        _record_audit(
            db,
            user.id if user else None,
            "LOGIN_FAILED",
            f"Failed login for {payload.email}",
            request,
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_session_token(user.id, user.role)

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
    )

    _record_audit(
        db,
        user.id,
        "LOGIN_SUCCESS",
        f"Role={user.role}",
        request,
    )

    return user


@router.post("/login-form")
def login_form(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):

    user = db.scalar(
        select(User).where(
            User.email == email.lower().strip()
        )
    )

    if (
        not user
        or not verify_password(password, user.password_hash)
        or not user.is_active
    ):
        return RedirectResponse(
            url="/login?error=Invalid+credentials",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    token = create_session_token(user.id, user.role)

    target = (
        "/dashboard/owner"
        if user.role == "owner"
        else "/dashboard/developer"
        if user.role == "developer"
        else "/portal/client"
    )

    resp = RedirectResponse(
        url=target,
        status_code=status.HTTP_303_SEE_OTHER,
    )

    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
    )

    _record_audit(
        db,
        user.id,
        "LOGIN_FORM_SUCCESS",
        f"Role={user.role}",
        request,
    )

    return resp


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
    )

    _record_audit(
        db,
        user.id,
        "LOGOUT",
        "Session cleared",
        request,
    )

    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
def me(
    user: User = Depends(get_current_user),
):
    return user


@router.get("/api-keys", response_model=list[ApiKeyItemResponse])
def list_api_keys(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    rows = db.scalars(
        select(ApiKey)
        .where(ApiKey.user_id == user.id)
        .order_by(ApiKey.id.desc())
    ).all()

    return list(rows)


@router.post(
    "/api-keys",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_api_key(
    payload: ApiKeyCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    raw_key, prefix, key_hash = generate_api_key_pair()

    record = ApiKey(
        user_id=user.id,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        is_active=True,
    )

    db.add(record)
    db.commit()
    db.refresh(record)

    _record_audit(
        db,
        user.id,
        "API_KEY_CREATED",
        f"Prefix={prefix} Name={payload.name}",
        request,
    )

    return ApiKeyCreatedResponse(
        id=record.id,
        name=record.name,
        key_prefix=record.key_prefix,
        api_key=raw_key,
        created_at=record.created_at,
    )
