from __future__ import annotations

import base64
import hashlib
import hmac
import re
from typing import Optional
from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import ApiKey, AuditLog, User
from app.rate_limiter import enforce_auth_rate_limit
from app.schemas import (
    ApiKeyCreateRequest,
    ApiKeyCreatedResponse,
    ApiKeyItemResponse,
    ChangePasswordWithOtpRequest,
    ForgotPasswordOtpRequest,
    LoginRequest,
    ProfileUpdateRequest,
    ResetPasswordWithOtpRequest,
    SendChangePasswordOtpRequest,
    UserResponse,
)
from app.security import (
    SESSION_COOKIE_NAME,
    create_session_token,
    generate_api_key_pair,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


class PublicRegisterRequest(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(default="", max_length=32)
    address: str = Field(default="", max_length=500)
    location: str = Field(default="Lucknow, IN-UP", max_length=120)
    region: str = Field(default="IN-UP", min_length=2, max_length=64)
    role: str = Field(default="developer")
    camera_photo_mime: str = Field(default="image/jpeg", max_length=64)
    camera_photo_b64: str = Field(default="")
    profile_photo_mime: str = Field(default="image/jpeg", max_length=64)
    profile_photo_b64: str = Field(default="")
    gov_id_type: str = Field(default="Passport", max_length=64)
    gov_id_number: str = Field(default="", max_length=100)
    gov_id_filename: str = Field(default="", max_length=255)
    gov_id_mime: str = Field(default="", max_length=100)
    gov_id_b64: str = Field(default="")
    gov_id_1_type: str = Field(default="Passport", max_length=64)
    gov_id_1_number: str = Field(default="", max_length=100)
    gov_id_1_filename: str = Field(default="", max_length=255)
    gov_id_1_mime: str = Field(default="", max_length=100)
    gov_id_1_b64: str = Field(default="")


def _record_audit(db: Session, user_id: Optional[int], action: str, detail: str, request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    db.add(AuditLog(actor_user_id=user_id, action=action, detail=detail, ip_address=ip))
    db.commit()


def _clean_b64_if_present(b64_value: str, label: str) -> str:
    raw = (b64_value or "").strip()
    if not raw:
        return ""
    if "," in raw and raw.startswith("data:"):
        raw = raw.split(",", 1)[1].strip()
    try:
        decoded = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid base64 encoding for {label}",
        ) from exc
    if len(decoded) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{label} exceeds maximum allowed size of 5 MB",
        )
    return raw


def _normalize_phone(phone: str) -> str:
    return re.sub(r"[^0-9]", "", phone or "")


def _compute_phone_otp(purpose: str, identifier: str, phone_digits: str, password_hash: str) -> str:
    msg = f"OTP|{purpose}|{identifier.lower().strip()}|{phone_digits}|{password_hash}".encode("utf-8")
    digest = hmac.new(settings.SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    num = int(digest[:10], 16) % 1000000
    return f"{num:06d}"


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_account(payload: PublicRegisterRequest, request: Request, db: Session = Depends(get_db)):
    clean_email = payload.email.lower().strip()
    clean_username = re.sub(r"[^a-zA-Z0-9_-]", "_", payload.username.strip().lower()) or "user_new"
    role = payload.role.strip().lower() if payload.role.strip().lower() in ("developer", "client") else "developer"

    existing = db.scalar(select(User).where(or_(User.email == clean_email, User.username == clean_username)))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username or email already exists")

    cam_b64 = _clean_b64_if_present(payload.camera_photo_b64 or payload.profile_photo_b64, "Photo")
    id_b64 = _clean_b64_if_present(payload.gov_id_b64 or payload.gov_id_1_b64, "Government ID")

    new_user = User(
        username=clean_username,
        email=clean_email,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        address=payload.address.strip(),
        location=payload.location.strip() or "India",
        region=payload.region.strip().upper() or "IN-UP",
        password_hash=hash_password(payload.password),
        role=role,
        camera_photo_mime=payload.camera_photo_mime or "image/jpeg",
        camera_photo_b64=cam_b64,
        profile_photo_mime=payload.profile_photo_mime or payload.camera_photo_mime or "image/jpeg",
        profile_photo_b64=cam_b64,
        gov_id_type=payload.gov_id_type or payload.gov_id_1_type or "Passport",
        gov_id_number=payload.gov_id_number or payload.gov_id_1_number or "",
        gov_id_filename=payload.gov_id_filename or payload.gov_id_1_filename or "",
        gov_id_mime=payload.gov_id_mime or payload.gov_id_1_mime or "",
        gov_id_b64=id_b64,
        gov_id_1_type=payload.gov_id_1_type or payload.gov_id_type or "Passport",
        gov_id_1_number=payload.gov_id_1_number or payload.gov_id_number or "",
        gov_id_1_filename=payload.gov_id_1_filename or payload.gov_id_filename or "",
        gov_id_1_mime=payload.gov_id_1_mime or payload.gov_id_mime or "",
        gov_id_1_b64=id_b64,
        verification_status="pending_review",
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    _record_audit(db, new_user.id, "USER_REGISTERED", f"Email={clean_email} Role={role}", request)
    return new_user


@router.put("/profile", response_model=UserResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clean_email = payload.email.lower().strip()
    clean_username = re.sub(r"[^a-zA-Z0-9_-]", "_", payload.username.strip().lower())
    if len(clean_username) < 2:
        clean_username = f"user_{user.id}"

    conflict = db.scalar(
        select(User).where(
            and_(
                User.id != user.id,
                or_(User.email == clean_email, User.username == clean_username),
            )
        )
    )
    if conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already used by another account",
        )

    photo_b64 = _clean_b64_if_present(payload.profile_photo_b64, "Profile photo")
    id1_b64 = _clean_b64_if_present(payload.gov_id_1_b64, "Primary Government ID proof")
    id2_b64 = _clean_b64_if_present(payload.gov_id_2_b64, "Secondary Government ID proof")

    final_id1_b64 = id1_b64 or user.gov_id_1_b64
    if not final_id1_b64:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Primary Government ID proof file is compulsory.",
        )

    user.username = clean_username
    user.email = clean_email
    user.full_name = payload.full_name.strip()
    user.phone = payload.phone.strip()
    user.address = payload.address.strip()
    user.location = payload.location.strip()
    user.region = payload.region.strip().upper()

    if photo_b64:
        user.profile_photo_b64 = photo_b64
        user.profile_photo_mime = payload.profile_photo_mime.strip() or "image/jpeg"
        user.camera_photo_b64 = photo_b64
        user.camera_photo_mime = user.profile_photo_mime

    user.gov_id_1_type = payload.gov_id_1_type.strip()
    user.gov_id_1_number = payload.gov_id_1_number.strip()
    user.gov_id_type = user.gov_id_1_type
    user.gov_id_number = user.gov_id_1_number
    if id1_b64:
        user.gov_id_1_b64 = id1_b64
        user.gov_id_1_filename = payload.gov_id_1_filename.strip() or "id_proof_1"
        user.gov_id_1_mime = payload.gov_id_1_mime.strip() or "application/octet-stream"
        user.gov_id_b64 = id1_b64
        user.gov_id_filename = user.gov_id_1_filename
        user.gov_id_mime = user.gov_id_1_mime

    if payload.gov_id_2_type.strip() or payload.gov_id_2_number.strip() or id2_b64:
        user.gov_id_2_type = payload.gov_id_2_type.strip()
        user.gov_id_2_number = payload.gov_id_2_number.strip()
        if id2_b64:
            user.gov_id_2_b64 = id2_b64
            user.gov_id_2_filename = payload.gov_id_2_filename.strip() or "id_proof_2"
            user.gov_id_2_mime = payload.gov_id_2_mime.strip() or "application/octet-stream"

    db.commit()
    db.refresh(user)
    _record_audit(db, user.id, "PROFILE_KYC_UPDATED", f"Username={clean_username} Email={clean_email}", request)
    return user


@router.post("/change-password/send-otp")
def send_change_password_otp(
    payload: SendChangePasswordOtpRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_auth_rate_limit(request, action="otp_send", limit=5)
    req_digits = _normalize_phone(payload.phone)
    user_digits = _normalize_phone(user.phone)
    if not req_digits:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please enter a valid phone number")
    if user_digits and req_digits != user_digits:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Entered phone number does not match your registered profile phone number",
        )

    otp = _compute_phone_otp("CHANGE_PWD", user.email, req_digits, user.password_hash)
    _record_audit(db, user.id, "CHANGE_PASSWORD_OTP_SENT", f"Phone={payload.phone}", request)
    return {"status": "otp_sent", "phone": payload.phone.strip(), "otp_code": otp}


@router.post("/change-password")
def change_password_with_otp(
    payload: ChangePasswordWithOtpRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_auth_rate_limit(request, action="otp_verify", limit=10)
    req_digits = _normalize_phone(payload.phone)
    expected_otp = _compute_phone_otp("CHANGE_PWD", user.email, req_digits, user.password_hash)
    if not hmac.compare_digest(payload.otp_code.strip(), expected_otp):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP code sent to phone")

    user.password_hash = hash_password(payload.new_password)
    if not user.phone:
        user.phone = payload.phone.strip()
    db.commit()
    _record_audit(db, user.id, "PASSWORD_CHANGED_VIA_OTP", f"User={user.email} Phone={payload.phone}", request)
    return {"status": "password_updated"}


@router.post("/forgot-password")
def forgot_password_send_otp(payload: ForgotPasswordOtpRequest, request: Request, db: Session = Depends(get_db)):
    enforce_auth_rate_limit(request, action="forgot_otp", limit=5)
    clean_email = payload.email.lower().strip()
    req_digits = _normalize_phone(payload.phone)
    user = db.scalar(select(User).where(User.email == clean_email))
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No account found with this email")

    stored_digits = _normalize_phone(user.phone)
    if stored_digits and req_digits != stored_digits:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phone number does not match the registered phone number for this account",
        )

    otp = _compute_phone_otp("FORGOT_PWD", user.email, req_digits, user.password_hash)
    _record_audit(db, user.id, "FORGOT_PASSWORD_OTP_SENT", f"Email={clean_email} Phone={payload.phone}", request)
    return {"status": "otp_sent", "email": user.email, "phone": payload.phone.strip(), "otp_code": otp}


@router.post("/reset-password")
def reset_password_with_otp(payload: ResetPasswordWithOtpRequest, request: Request, db: Session = Depends(get_db)):
    enforce_auth_rate_limit(request, action="reset_otp", limit=10)
    clean_email = payload.email.lower().strip()
    req_digits = _normalize_phone(payload.phone)
    user = db.scalar(select(User).where(User.email == clean_email))
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No account found with this email")

    expected_otp = _compute_phone_otp("FORGOT_PWD", user.email, req_digits, user.password_hash)
    if not hmac.compare_digest(payload.otp_code.strip(), expected_otp):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP code")

    user.password_hash = hash_password(payload.new_password)
    db.commit()
    _record_audit(db, user.id, "PASSWORD_RESET_VIA_OTP", f"Email={clean_email} Phone={payload.phone}", request)
    return {"status": "password_reset_success"}


@router.post("/login", response_model=UserResponse)
def login_json(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    enforce_auth_rate_limit(request, action="login", limit=10)
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if not user or not verify_password(payload.password, user.password_hash) or not user.is_active:
        _record_audit(db, user.id if user else None, "LOGIN_FAILED", f"Failed login for {payload.email}", request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    token = create_session_token(user.id, user.role)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
    )
    _record_audit(db, user.id, "LOGIN_SUCCESS", f"Role={user.role}", request)
    return user


@router.post("/login-form")
def login_form(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    enforce_auth_rate_limit(request, action="login_form", limit=10)
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if not user or not verify_password(password, user.password_hash) or not user.is_active:
        return RedirectResponse(url="/login?error=Invalid+credentials", status_code=status.HTTP_303_SEE_OTHER)

    token = create_session_token(user.id, user.role)
    target = (
        "/dashboard/owner"
        if user.role == "owner"
        else "/dashboard/developer"
        if user.role == "developer"
        else "/portal/client"
    )
    resp = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
    resp.set_cookie(key=SESSION_COOKIE_NAME, value=token, httponly=True, samesite="lax", path="/")
    _record_audit(db, user.id, "LOGIN_FORM_SUCCESS", f"Role={user.role}", request)
    return resp


@router.post("/logout")
def logout(request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    _record_audit(db, user.id, "LOGOUT", "Session cleared", request)
    return {"status": "logged_out"}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username or f"user_{user.id}",
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone,
        "address": user.address,
        "location": user.location,
        "region": user.region,
        "role": user.role,
        "camera_photo_mime": user.camera_photo_mime or user.profile_photo_mime,
        "camera_photo_b64": user.camera_photo_b64 or user.profile_photo_b64,
        "profile_photo_mime": user.profile_photo_mime or user.camera_photo_mime,
        "profile_photo_b64": user.profile_photo_b64 or user.camera_photo_b64,
        "gov_id_type": user.gov_id_type or user.gov_id_1_type,
        "gov_id_number": user.gov_id_number or user.gov_id_1_number,
        "gov_id_filename": user.gov_id_filename or user.gov_id_1_filename,
        "gov_id_mime": user.gov_id_mime or user.gov_id_1_mime,
        "gov_id_b64": user.gov_id_b64 or user.gov_id_1_b64,
        "gov_id_1_type": user.gov_id_1_type or user.gov_id_type,
        "gov_id_1_number": user.gov_id_1_number or user.gov_id_number,
        "gov_id_1_filename": user.gov_id_1_filename or user.gov_id_filename,
        "gov_id_1_mime": user.gov_id_1_mime or user.gov_id_mime,
        "gov_id_1_b64": user.gov_id_1_b64 or user.gov_id_b64,
        "gov_id_2_type": user.gov_id_2_type,
        "gov_id_2_number": user.gov_id_2_number,
        "gov_id_2_filename": user.gov_id_2_filename,
        "gov_id_2_mime": user.gov_id_2_mime,
        "gov_id_2_b64": user.gov_id_2_b64,
        "verification_status": user.verification_status,
        "fraud_flag_reason": user.fraud_flag_reason,
        "is_active": user.is_active,
    }


@router.get("/api-keys", response_model=list[ApiKeyItemResponse])
def list_api_keys(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.id.desc())).all()
    return list(rows)


@router.post("/api-keys", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_key, prefix, key_hash = generate_api_key_pair()
    record = ApiKey(user_id=user.id, name=payload.name.strip(), key_prefix=prefix, key_hash=key_hash, is_active=True)
    db.add(record)
    db.commit()
    db.refresh(record)
    _record_audit(db, user.id, "API_KEY_CREATED", f"Prefix={prefix} Name={payload.name}", request)
    return ApiKeyCreatedResponse(
        id=record.id,
        name=record.name,
        key_prefix=record.key_prefix,
        api_key=raw_key,
        created_at=record.created_at,
    )