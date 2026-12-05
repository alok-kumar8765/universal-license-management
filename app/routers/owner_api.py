from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import BackupRecord, User
from app.rate_limiter import enforce_rate_limit
from app.schemas import BackupTriggerRequest, OwnerLicenseIssueRequest, OwnerLicenseStatusResponse
from app.security import get_current_user, require_roles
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
    enforce_rate_limit(request, scope="owner_backup", limit=20)
    ip = request.client.host if request.client else "unknown"
    return create_local_and_cloud_backup(db=db, include_cloud=payload.include_cloud, actor_id=user.id, ip_address=ip)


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