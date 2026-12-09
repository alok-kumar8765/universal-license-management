from __future__ import annotations

import re
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AuditLog, BackupRecord, User
from app.rate_limiter import enforce_rate_limit
from app.routers.auth_router import _clean_b64_if_present
from app.schemas import (
    BackupTriggerRequest,
    ManagedUserCreateRequest,
    OwnerLicenseIssueRequest,
    OwnerLicenseStatusResponse,
    UserResponse,
    UserVerifyActionRequest,
)
from app.security import get_current_user, hash_password, require_roles
from app.services.backup_service import create_local_and_cloud_backup
from app.services.owner_service import get_owner_license_state, renew_owner_platform_license

router = APIRouter(prefix="/api/v1/owner", tags=["Owner Controls & Backups"])


@router.get("/license-status", response_model=OwnerLicenseStatusResponse)
def owner_license_status(
    request: Request,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="owner_status")
    state = get_owner_license_state(db)
    return OwnerLicenseStatusResponse(**state)


@router.post("/license/renew", response_model=OwnerLicenseStatusResponse)
def owner_license_renew(
    payload: OwnerLicenseIssueRequest,
    request: Request,
    user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="owner_renew", limit=30)
    ip = request.client.host if request.client else "unknown"
    state = renew_owner_platform_license(
        db=db,
        plan_days=int(payload.plan_days),
        is_trial=payload.is_trial,
        actor_id=user.id,
        ip_address=ip,
    )
    return OwnerLicenseStatusResponse(**state)


@router.post("/backups/run")
def run_backup(
    payload: BackupTriggerRequest,
    request: Request,
    user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="owner_backup", limit=30)
    ip = request.client.host if request.client else "unknown"
    try:
        return create_local_and_cloud_backup(
            db=db,
            include_cloud=payload.include_cloud,
            local_dir_override=payload.local_dir,
            actor_id=user.id,
            ip_address=ip,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Backup failed: {exc}",
        ) from exc


@router.get("/backups/list")
def list_backups(
    request: Request,
    _user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="owner_backup_list")
    rows = list(db.scalars(select(BackupRecord).order_by(BackupRecord.id.desc()).limit(25)).all())
    return [
        {
            "id": r.id,
            "backup_type": r.backup_type,
            "file_path": r.file_path,
            "sha256_checksum": r.sha256_checksum,
            "cloud_status": r.cloud_status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/users")
def list_managed_users(
    request: Request,
    user: User = Depends(require_roles("owner", "developer")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="owner_users_list")
    if user.role == "owner":
        rows = list(db.scalars(select(User).order_by(User.id.desc())).all())
    else:
        rows = list(
            db.scalars(
                select(User)
                .where(User.role == "client", User.created_by_user_id == user.id)
                .order_by(User.id.desc())
            ).all()
        )
    return [
        {
            "id": u.id,
            "username": u.username or f"user_{u.id}",
            "email": u.email,
            "full_name": u.full_name,
            "phone": u.phone,
            "address": u.address,
            "location": u.location,
            "region": u.region,
            "role": u.role,
            "profile_photo_mime": u.profile_photo_mime,
            "profile_photo_b64": u.profile_photo_b64 if user.role == "owner" else "",
            "gov_id_1_type": u.gov_id_1_type,
            "gov_id_1_number": u.gov_id_1_number,
            "gov_id_1_filename": u.gov_id_1_filename,
            "gov_id_1_mime": u.gov_id_1_mime,
            "gov_id_1_b64": u.gov_id_1_b64 if user.role == "owner" else "",
            "gov_id_2_type": u.gov_id_2_type,
            "gov_id_2_number": u.gov_id_2_number,
            "gov_id_2_filename": u.gov_id_2_filename,
            "gov_id_2_mime": u.gov_id_2_mime,
            "gov_id_2_b64": u.gov_id_2_b64 if user.role == "owner" else "",
            "verification_status": u.verification_status,
            "fraud_flag_reason": u.fraud_flag_reason,
            "is_active": u.is_active,
        }
        for u in rows
    ]


@router.post("/users/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def owner_or_dev_register_user(
    payload: ManagedUserCreateRequest,
    request: Request,
    actor: User = Depends(require_roles("owner", "developer")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, scope="owner_user_register")
    if actor.role == "developer" and payload.role != "client":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Developers can only register client accounts",
        )

    clean_email = payload.email.lower().strip()
    clean_username = re.sub(r"[^a-zA-Z0-9_-]", "_", payload.username.strip().lower())
    if len(clean_username) < 2:
        clean_username = "user_new"

    existing = db.scalar(
        select(User).where(or_(User.email == clean_email, User.username == clean_username))
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username or email already exists")

    photo_b64 = _clean_b64_if_present(payload.profile_photo_b64, "Profile photo")
    id1_b64 = _clean_b64_if_present(payload.gov_id_1_b64, "Primary Gov ID proof")
    id2_b64 = _clean_b64_if_present(payload.gov_id_2_b64, "Secondary Gov ID proof")

    new_user = User(
        username=clean_username,
        email=clean_email,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        address=payload.address.strip(),
        location=payload.location.strip() or "India",
        region=payload.region.strip().upper() or "IN-UP",
        password_hash=hash_password(payload.password),
        role=payload.role,
        created_by_user_id=actor.id,
        profile_photo_mime=payload.profile_photo_mime.strip() or "image/jpeg",
        profile_photo_b64=photo_b64,
        gov_id_1_type=payload.gov_id_1_type.strip() or "Passport",
        gov_id_1_number=payload.gov_id_1_number.strip(),
        gov_id_1_filename=payload.gov_id_1_filename.strip(),
        gov_id_1_mime=payload.gov_id_1_mime.strip(),
        gov_id_1_b64=id1_b64,
        gov_id_2_type=payload.gov_id_2_type.strip(),
        gov_id_2_number=payload.gov_id_2_number.strip(),
        gov_id_2_filename=payload.gov_id_2_filename.strip(),
        gov_id_2_mime=payload.gov_id_2_mime.strip(),
        gov_id_2_b64=id2_b64,
        verification_status="pending_review",
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            action="USER_CREATED_BY_ADMIN",
            detail=f"Created={clean_email} Role={new_user.role} By={actor.email}",
            ip_address=ip,
        )
    )
    db.commit()
    return new_user


@router.post("/users/{user_id}/verify", response_model=UserResponse)
def verify_or_flag_user(
    user_id: int,
    payload: UserVerifyActionRequest,
    request: Request,
    actor: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    target = db.scalar(select(User).where(User.id == user_id))
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if not target.username:
        target.username = f"user_{target.id}"
    target.verification_status = payload.verification_status
    target.fraud_flag_reason = payload.fraud_flag_reason.strip()
    if payload.is_active is not None:
        target.is_active = payload.is_active
    db.commit()
    db.refresh(target)

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            action="USER_KYC_UPDATED",
            detail=f"UserID={target.id} Status={target.verification_status} Active={target.is_active}",
            ip_address=ip,
        )
    )
    db.commit()
    return target