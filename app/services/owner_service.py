from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import settings
from app.models import AuditLog, OwnerPlatformLicense


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sign_owner_key(owner_key: str, plan_days: int, expires_at: datetime) -> str:
    canonical = f"OWNER|{owner_key}|{plan_days}|{_ensure_aware(expires_at).isoformat()}"
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()


def ensure_owner_platform_license(db: Session) -> OwnerPlatformLicense:
    record = db.scalar(select(OwnerPlatformLicense).order_by(OwnerPlatformLicense.id.asc()))
    if record:
        return record

    now = _now_utc()
    trial_days = max(1, int(settings.OWNER_TRIAL_DAYS))
    expires_at = now + timedelta(days=trial_days)
    key = f"ULM-OWNER-{secrets.token_hex(6).upper()}"
    sig = _sign_owner_key(key, trial_days, expires_at)

    record = OwnerPlatformLicense(
        owner_key=key,
        plan_days=trial_days,
        is_trial=True,
        status="active",
        signature=sig,
        issued_at=now,
        expires_at=expires_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_owner_license_state(db: Session) -> dict:
    rec = ensure_owner_platform_license(db)
    now = _now_utc()
    exp = _ensure_aware(rec.expires_at)
    expired = now >= exp or rec.status in ("expired", "locked")
    if expired and rec.status == "active":
        rec.status = "expired"
        db.commit()
        db.refresh(rec)

    days_remaining = 0 if expired else max(0, int((exp - now).total_seconds() // 86400))
    return {
        "owner_key": rec.owner_key,
        "plan_days": rec.plan_days,
        "is_trial": rec.is_trial,
        "status": rec.status,
        "locked": expired,
        "expires_at": exp,
        "days_remaining": days_remaining,
    }


def require_owner_platform_unlocked(db: Session) -> None:
    state = get_owner_license_state(db)
    if state["locked"]:
        raise PermissionError(
            "Owner platform license/trial has expired. Platform key generation is locked until renewed by owner."
        )


def renew_owner_platform_license(
    db: Session, plan_days: int, is_trial: bool = False, actor_id: int | None = None, ip_address: str = "unknown"
) -> dict:
    rec = ensure_owner_platform_license(db)
    now = _now_utc()
    new_exp = now + timedelta(days=plan_days)
    new_key = f"ULM-OWNER-{secrets.token_hex(6).upper()}"
    rec.owner_key = new_key
    rec.plan_days = plan_days
    rec.is_trial = is_trial
    rec.status = "active"
    rec.issued_at = now
    rec.expires_at = new_exp
    rec.signature = _sign_owner_key(new_key, plan_days, new_exp)

    db.add(
        AuditLog(
            actor_user_id=actor_id,
            action="OWNER_LICENSE_RENEWED",
            detail=f"Key={new_key} Plan={plan_days}d Expires={new_exp.isoformat()}",
            ip_address=ip_address,
        )
    )
    db.commit()
    return get_owner_license_state(db)