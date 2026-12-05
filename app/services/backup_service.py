from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sqlite3
import httpx
from sqlalchemy.orm import Session
from app.config import BASE_DIR, settings
from app.models import AuditLog, BackupRecord


def _resolve_sqlite_path() -> Path:
    url = settings.DATABASE_URL
    if url.startswith("sqlite:///"):
        raw_path = url.replace("sqlite:///", "", 1)
        p = Path(raw_path)
        return p if p.is_absolute() else (BASE_DIR / raw_path)
    return BASE_DIR / "data" / "license_vault.db"


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_local_and_cloud_backup(
    db: Session, include_cloud: bool = True, actor_id: int | None = None, ip_address: str = "unknown"
) -> dict:
    db_path = _resolve_sqlite_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    backup_dir = Path(settings.BACKUP_DIR)
    backup_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    local_file = backup_dir / f"license_vault_{stamp}.db"

    # Use SQLite online backup API for consistent snapshot even under WAL writes
    src_conn = sqlite3.connect(str(db_path))
    dst_conn = sqlite3.connect(str(local_file))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    checksum = _file_sha256(local_file)
    cloud_status = "skipped_local_only"

    if include_cloud:
        if settings.CLOUD_BACKUP_WEBHOOK_URL:
            headers = {}
            if settings.CLOUD_BACKUP_API_TOKEN:
                headers["Authorization"] = f"Bearer {settings.CLOUD_BACKUP_API_TOKEN}"
            with httpx.Client(timeout=15.0) as client:
                with local_file.open("rb") as fh:
                    resp = client.post(
                        settings.CLOUD_BACKUP_WEBHOOK_URL,
                        headers=headers,
                        data={"sha256": checksum, "filename": local_file.name},
                        files={"backup_file": (local_file.name, fh, "application/octet-stream")},
                    )
                cloud_status = "uploaded" if resp.status_code < 300 else f"failed_http_{resp.status_code}"
        else:
            cloud_status = "not_configured"

    rec = BackupRecord(
        backup_type="local+cloud" if include_cloud else "local",
        file_path=str(local_file),
        sha256_checksum=checksum,
        cloud_status=cloud_status,
    )
    db.add(rec)
    db.add(
        AuditLog(
            actor_user_id=actor_id,
            action="DATABASE_BACKUP_CREATED",
            detail=f"File={local_file.name} Cloud={cloud_status} SHA256={checksum[:12]}",
            ip_address=ip_address,
        )
    )
    db.commit()
    db.refresh(rec)

    return {
        "id": rec.id,
        "backup_type": rec.backup_type,
        "file_path": rec.file_path,
        "sha256_checksum": rec.sha256_checksum,
        "cloud_status": rec.cloud_status,
        "created_at": rec.created_at.isoformat(),
    }