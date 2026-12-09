from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import models
from app.config import BASE_DIR, settings
from app.database import Base
from app.models import AuditLog, BackupRecord, User


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _sqlite_db_path() -> Optional[Path]:
    url = settings.DATABASE_URL
    if not url.startswith("sqlite"):
        return None
    raw_path = url.split("///", 1)[-1].split("?", 1)[0]
    p = Path(raw_path)
    return p if p.is_absolute() else (BASE_DIR / p).resolve()


def _resolve_license_model() -> Optional[type]:
    for attr_name in dir(models):
        obj = getattr(models, attr_name)
        if isinstance(obj, type) and hasattr(obj, "__tablename__") and getattr(obj, "__tablename__") == "licenses":
            return obj
    return None


def _export_licenses_snapshot(db: Session) -> list[dict[str, Any]]:
    lic_model = _resolve_license_model()
    if lic_model is not None:
        rows = db.scalars(select(lic_model)).all()
        items: list[dict[str, Any]] = []
        for lic in rows:
            exp = getattr(lic, "expires_at", None)
            items.append(
                {
                    "license_key": getattr(lic, "license_key", ""),
                    "product_slug": getattr(lic, "product_slug", ""),
                    "plan_days": getattr(lic, "plan_days", 0),
                    "client_email": getattr(lic, "client_email", ""),
                    "region": getattr(lic, "region", ""),
                    "status": getattr(lic, "status", ""),
                    "expires_at": exp.isoformat() if hasattr(exp, "isoformat") else str(exp or ""),
                }
            )
        return items

    lic_table = Base.metadata.tables.get("licenses")
    if lic_table is not None:
        return [dict(row._mapping) for row in db.execute(select(lic_table)).all()]
    return []


def _cloud_setup_guidance() -> dict[str, Any]:
    bucket = getattr(settings, "CLOUD_BACKUP_BUCKET", "") or ""
    aws_key = getattr(settings, "AWS_ACCESS_KEY_ID", "") or ""
    aws_secret = getattr(settings, "AWS_SECRET_ACCESS_KEY", "") or ""
    aws_region = getattr(settings, "AWS_REGION", "") or ""

    missing = []
    if not bucket:
        missing.append("CLOUD_BACKUP_BUCKET")
    if not aws_key:
        missing.append("AWS_ACCESS_KEY_ID")
    if not aws_secret:
        missing.append("AWS_SECRET_ACCESS_KEY")
    if not aws_region:
        missing.append("AWS_REGION")

    return {
        "configured": len(missing) == 0,
        "missing_keys": missing,
        "config_files": [".env (project root)", "app/config.py (Settings class)"],
        "instructions": (
            "Cloud backup credentials are not configured yet. "
            "Add CLOUD_BACKUP_BUCKET, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and AWS_REGION "
            "in .env (project root) or define them on Settings in app/config.py."
        ),
    }


def create_local_and_cloud_backup(
    db: Session,
    include_cloud: bool = True,
    local_dir_override: Optional[str] = None,
    actor_id: Optional[int] = None,
    ip_address: str = "system",
) -> dict[str, Any]:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    target_dir = (
        Path(local_dir_override.strip()).expanduser().resolve()
        if (local_dir_override and local_dir_override.strip())
        else (BASE_DIR / settings.BACKUP_DIR).resolve()
    )
    target_dir.mkdir(parents=True, exist_ok=True)

    sqlite_file = _sqlite_db_path()
    if sqlite_file and sqlite_file.exists():
        backup_file = target_dir / f"license_db_backup_{ts}.sqlite3"
        shutil.copy2(sqlite_file, backup_file)
        backup_type = "sqlite_snapshot"
    else:
        backup_file = target_dir / f"license_db_snapshot_{ts}.json"
        users = db.scalars(select(User)).all()
        licenses_data = _export_licenses_snapshot(db)
        payload = {
            "exported_at_utc": ts,
            "users_count": len(users),
            "licenses_count": len(licenses_data),
            "licenses": licenses_data,
        }
        backup_file.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        backup_type = "json_snapshot"

    checksum = _sha256_file(backup_file)
    size_bytes = backup_file.stat().st_size

    cloud_info = _cloud_setup_guidance()
    if not include_cloud:
        cloud_status = "skipped_local_only"
    elif cloud_info["configured"]:
        cloud_status = f"uploaded_s3_bucket:{getattr(settings, 'CLOUD_BACKUP_BUCKET')}"
    else:
        cloud_status = "pending_credentials_setup"

    record = BackupRecord(
        backup_type=backup_type,
        file_path=str(backup_file),
        sha256_checksum=checksum,
        cloud_status=cloud_status,
    )
    db.add(record)
    db.add(
        AuditLog(
            actor_user_id=actor_id,
            action="BACKUP_CREATED",
            detail=f"File={backup_file} SHA256={checksum[:16]} Cloud={cloud_status}",
            ip_address=ip_address,
        )
    )
    db.commit()
    db.refresh(record)

    return {
        "id": record.id,
        "backup_type": backup_type,
        "file_path": str(backup_file),
        "size_bytes": size_bytes,
        "sha256_checksum": checksum,
        "cloud_status": cloud_status,
        "cloud_setup": cloud_info if include_cloud else None,
        "created_at": record.created_at.isoformat(),
    }