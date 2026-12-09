from __future__ import annotations

from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AuditLog, DeviceActivation, LicenseKey, User
from app.rate_limiter import enforce_rate_limit, enforce_verify_rate_limit
from app.schemas import (
    LicenseGenerateRequest,
    LicenseRecordResponse,
    LicenseRevokeRequest,
    LicenseVerifyRequest,
    LicenseVerifyResponse,
)
from app.security import get_current_user, require_roles
from app.services.license_service import generate_license, revoke_license, verify_and_enforce_license
from app.services.owner_service import require_owner_platform_unlocked

router = APIRouter(prefix="/api/v1/licenses", tags=["Licenses v1"])


class DeviceActivationItem(BaseModel):
    id: int
    machine_id: str
    hostname: Optional[str] = None
    is_active: bool
    activated_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None


class DeviceRevokeRequest(BaseModel):
    license_key: str = Field(min_length=4, max_length=128)
    machine_id: str = Field(min_length=1, max_length=255)


def _to_record_response(db: Session, lic: LicenseKey) -> LicenseRecordResponse:
    active_count = len(
        list(
            db.scalars(
                select(DeviceActivation).where(
                    DeviceActivation.license_id == lic.id, DeviceActivation.is_active.is_(True)
                )
            ).all()
        )
    )
    return LicenseRecordResponse(
        id=lic.id,
        product_slug=lic.product_slug,
        license_key=lic.license_key,
        signature=lic.signature,
        plan_days=lic.plan_days,
        is_trial=lic.is_trial,
        client_email=lic.client_email,
        region=lic.region,
        max_devices=lic.max_devices,
        status=lic.status,
        issued_at=lic.issued_at,
        expires_at=lic.expires_at,
        active_devices=active_count,
    )


def _get_authorized_license(db: Session, license_key: str, user: User) -> LicenseKey:
    clean_key = license_key.strip().upper()
    lic = db.scalar(select(LicenseKey).where(LicenseKey.license_key == clean_key))
    if not lic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="License key not found")
    if user.role != "owner" and getattr(lic, "developer_id", None) != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this license")
    return lic


@router.post("/generate", response_model=LicenseRecordResponse, status_code=status.HTTP_201_CREATED)
def api_generate_license(
    payload: LicenseGenerateRequest,
    request: Request,
    user: User = Depends(require_roles("developer", "owner")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="license_generate")
    try:
        require_owner_platform_unlocked(db)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=str(exc)) from exc

    ip = request.client.host if request.client else "unknown"
    try:
        lic = generate_license(db=db, developer=user, payload=payload, ip_address=ip)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _to_record_response(db, lic)


@router.post("/verify", response_model=LicenseVerifyResponse)
def api_verify_license(payload: LicenseVerifyRequest, request: Request, db: Session = Depends(get_db)):
    enforce_verify_rate_limit(request, license_key=payload.license_key, limit=60)
    ip = request.client.host if request.client else "unknown"
    return verify_and_enforce_license(db=db, payload=payload, ip_address=ip)


@router.post("/activate", response_model=LicenseVerifyResponse)
def api_activate_license(payload: LicenseVerifyRequest, request: Request, db: Session = Depends(get_db)):
    enforce_verify_rate_limit(request, license_key=payload.license_key, limit=60)
    ip = request.client.host if request.client else "unknown"
    return verify_and_enforce_license(db=db, payload=payload, ip_address=ip)


@router.post("/revoke", response_model=LicenseRecordResponse)
def api_revoke_license(
    payload: LicenseRevokeRequest,
    request: Request,
    user: User = Depends(require_roles("developer", "owner")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="license_revoke")
    ip = request.client.host if request.client else "unknown"
    try:
        lic = revoke_license(db=db, developer=user, license_key=payload.license_key, ip_address=ip)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return _to_record_response(db, lic)


@router.get("/list", response_model=list[LicenseRecordResponse])
def api_list_licenses(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(request, scope="license_list")
    if user.role == "owner":
        rows = db.scalars(select(LicenseKey).order_by(LicenseKey.id.desc())).all()
    else:
        rows = db.scalars(
            select(LicenseKey).where(LicenseKey.developer_id == user.id).order_by(LicenseKey.id.desc())
        ).all()
    return [_to_record_response(db, r) for r in rows]


@router.post("/devices/revoke", response_model=DeviceActivationItem)
def revoke_license_device(
    payload: DeviceRevokeRequest,
    request: Request,
    user: User = Depends(require_roles("developer", "owner")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="license_device_revoke")
    lic = _get_authorized_license(db, payload.license_key, user)
    clean_machine = payload.machine_id.strip()

    device = db.scalar(
        select(DeviceActivation).where(
            DeviceActivation.license_id == lic.id,
            DeviceActivation.machine_id == clean_machine,
        )
    )
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device activation not found")

    device.is_active = False
    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            actor_user_id=user.id,
            action="DEVICE_REVOKED",
            detail=f"License={lic.license_key} MachineID={clean_machine}",
            ip_address=ip,
        )
    )
    db.commit()
    db.refresh(device)
    return device


@router.get("/{license_key}/devices", response_model=list[DeviceActivationItem])
def list_license_devices(
    license_key: str,
    request: Request,
    user: User = Depends(require_roles("developer", "owner")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="license_devices_list")
    lic = _get_authorized_license(db, license_key, user)
    rows = db.scalars(
        select(DeviceActivation)
        .where(DeviceActivation.license_id == lic.id)
        .order_by(DeviceActivation.id.desc())
    ).all()
    return list(rows)