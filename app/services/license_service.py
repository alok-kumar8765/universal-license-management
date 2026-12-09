import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import settings
from app.models import AuditLog, DeviceActivation, LicenseKey, User
from app.schemas import LicenseGenerateRequest, LicenseVerifyRequest, LicenseVerifyResponse

VALID_PLANS = {7, 30, 90, 180, 365}


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def sign_license_payload(license_key: str, product_slug: str, plan_days: int, expires_at: datetime) -> str:
    exp_iso = _ensure_aware(expires_at).isoformat()
    canonical = f"{license_key}|{product_slug}|{plan_days}|{exp_iso}"
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_license_signature(
    license_key: str, product_slug: str, plan_days: int, expires_at: datetime, signature: str
) -> bool:
    expected = sign_license_payload(license_key, product_slug, plan_days, expires_at)
    return hmac.compare_digest(expected, signature)


def _format_license_key(plan_days: int) -> str:
    token = secrets.token_hex(8).upper()
    grouped = "-".join(token[i : i + 4] for i in range(0, len(token), 4))
    return f"ULM-{plan_days:03d}D-{grouped}"


def generate_license(
    db: Session, developer: User, payload: LicenseGenerateRequest, ip_address: str = "unknown"
) -> LicenseKey:
    if payload.plan_days not in VALID_PLANS:
        raise ValueError("plan_days must be one of 7, 30, 90, 180, 365")

    issued_at = _now_utc()
    expires_at = issued_at + timedelta(days=payload.plan_days)
    key_str = _format_license_key(payload.plan_days)
    sig = sign_license_payload(key_str, payload.product_slug, payload.plan_days, expires_at)

    record = LicenseKey(
        developer_id=developer.id,
        product_slug=payload.product_slug.strip(),
        license_key=key_str,
        signature=sig,
        plan_days=payload.plan_days,
        is_trial=payload.is_trial or payload.plan_days == 7,
        client_email=payload.client_email.lower().strip(),
        region=payload.region.strip().upper(),
        max_devices=payload.max_devices,
        status="active",
        issued_at=issued_at,
        expires_at=expires_at,
    )
    db.add(record)
    db.add(
        AuditLog(
            actor_user_id=developer.id,
            action="LICENSE_GENERATED",
            detail=f"Key={key_str} Plan={payload.plan_days}d Product={payload.product_slug} Client={record.client_email}",
            ip_address=ip_address,
        )
    )
    db.commit()
    db.refresh(record)
    return record


def verify_and_enforce_license(
    db: Session, payload: LicenseVerifyRequest, ip_address: str = "unknown"
) -> LicenseVerifyResponse:
    now = _now_utc()
    lic = db.scalar(select(LicenseKey).where(LicenseKey.license_key == payload.license_key.strip().upper()))

    if not lic:
        return LicenseVerifyResponse(
            valid=False,
            locked=True,
            reason="license_not_found",
            status="locked",
            plan_days=0,
            product_slug=payload.product_slug,
            client_email="",
            expires_at=now,
            days_remaining=0,
            signature="",
        )

    expires_at = _ensure_aware(lic.expires_at)

    if lic.product_slug != payload.product_slug.strip():
        return LicenseVerifyResponse(
            valid=False,
            locked=True,
            reason="product_mismatch",
            status=lic.status,
            plan_days=lic.plan_days,
            product_slug=lic.product_slug,
            client_email=lic.client_email,
            expires_at=expires_at,
            days_remaining=0,
            signature=lic.signature,
        )

    if lic.status == "revoked":
        return LicenseVerifyResponse(
            valid=False,
            locked=True,
            reason="license_revoked",
            status="revoked",
            plan_days=lic.plan_days,
            product_slug=lic.product_slug,
            client_email=lic.client_email,
            expires_at=expires_at,
            days_remaining=0,
            signature=lic.signature,
        )

    # Clock tamper detection if client sends timestamp significantly older than last verification
    if payload.client_timestamp and lic.last_verified_at:
        client_ts = _ensure_aware(payload.client_timestamp)
        last_ver = _ensure_aware(lic.last_verified_at)
        if client_ts < (last_ver - timedelta(minutes=10)):
            lic.status = "locked"
            db.add(
                AuditLog(
                    actor_user_id=lic.developer_id,
                    action="LICENSE_CLOCK_TAMPER_LOCK",
                    detail=f"Key={lic.license_key} Machine={payload.machine_id}",
                    ip_address=ip_address,
                )
            )
            db.commit()
            return LicenseVerifyResponse(
                valid=False,
                locked=True,
                reason="clock_tamper_detected",
                status="locked",
                plan_days=lic.plan_days,
                product_slug=lic.product_slug,
                client_email=lic.client_email,
                expires_at=expires_at,
                days_remaining=0,
                signature=lic.signature,
            )

    # Check subscription duration / expiry
    if now >= expires_at:
        lic.status = "expired"
        db.add(
            AuditLog(
                actor_user_id=lic.developer_id,
                action="LICENSE_EXPIRED_LOCKED",
                detail=f"Key={lic.license_key} ExpiredAt={expires_at.isoformat()}",
                ip_address=ip_address,
            )
        )
        db.commit()
        return LicenseVerifyResponse(
            valid=False,
            locked=True,
            reason="subscription_expired",
            status="expired",
            plan_days=lic.plan_days,
            product_slug=lic.product_slug,
            client_email=lic.client_email,
            expires_at=expires_at,
            days_remaining=0,
            signature=lic.signature,
        )

    # Device / machine activation enforcement
    device = db.scalar(
        select(DeviceActivation).where(
            DeviceActivation.license_id == lic.id,
            DeviceActivation.machine_id == payload.machine_id.strip(),
        )
    )
    active_devices = list(
        db.scalars(
            select(DeviceActivation).where(DeviceActivation.license_id == lic.id, DeviceActivation.is_active.is_(True))
        ).all()
    )

    if not device:
        if len(active_devices) >= lic.max_devices:
            return LicenseVerifyResponse(
                valid=False,
                locked=True,
                reason="max_devices_reached",
                status=lic.status,
                plan_days=lic.plan_days,
                product_slug=lic.product_slug,
                client_email=lic.client_email,
                expires_at=expires_at,
                days_remaining=max(0, int((expires_at - now).total_seconds() // 86400)),
                signature=lic.signature,
            )
        device = DeviceActivation(
            license_id=lic.id,
            machine_id=payload.machine_id.strip(),
            hostname=payload.hostname.strip() or "unknown",
            is_active=True,
            activated_at=now,
            last_seen_at=now,
        )
        db.add(device)
    else:
        if not device.is_active:
            return LicenseVerifyResponse(
                valid=False,
                locked=True,
                reason="device_deactivated",
                status=lic.status,
                plan_days=lic.plan_days,
                product_slug=lic.product_slug,
                client_email=lic.client_email,
                expires_at=expires_at,
                days_remaining=max(0, int((expires_at - now).total_seconds() // 86400)),
                signature=lic.signature,
            )
        device.last_seen_at = now
        if payload.hostname:
            device.hostname = payload.hostname.strip()

    lic.status = "active"
    lic.last_verified_at = now
    db.commit()

    seconds_left = max(0.0, (expires_at - now).total_seconds())
    days_remaining = int(seconds_left // 86400)

    return LicenseVerifyResponse(
        valid=True,
        locked=False,
        reason="active",
        status="active",
        plan_days=lic.plan_days,
        product_slug=lic.product_slug,
        client_email=lic.client_email,
        expires_at=expires_at,
        days_remaining=days_remaining,
        signature=lic.signature,
    )


def revoke_license(db: Session, developer: User, license_key: str, ip_address: str = "unknown") -> LicenseKey:
    lic = db.scalar(select(LicenseKey).where(LicenseKey.license_key == license_key.strip().upper()))
    if not lic:
        raise KeyError("License key not found")
    if developer.role != "owner" and lic.developer_id != developer.id:
        raise PermissionError("Not allowed to revoke this license")

    lic.status = "revoked"
    db.add(
        AuditLog(
            actor_user_id=developer.id,
            action="LICENSE_REVOKED",
            detail=f"Key={lic.license_key}",
            ip_address=ip_address,
        )
    )
    db.commit()
    db.refresh(lic)
    return lic
