import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    ConflictError,
    LicenseValidationError,
    NotFoundError,
)
from app.models.enums import LicenseStatus, LicenseType, TrialStatus
from app.models.license import Device, License, LicenseActivation, Trial
from app.models.product import Product
from app.security.ed25519_signer import sign_entitlement_payload
from app.security.identifiers import (
    generate_license_key,
    hash_device_fingerprint,
    hash_ip_address,
    hash_license_key,
)
from app.services.license_state_machine import validate_license_transition


def _compute_expiry(
    license_type: LicenseType,
    now: datetime,
    duration_days: Optional[int] = None,
    custom_expires_at: Optional[datetime] = None,
) -> Optional[datetime]:
    if license_type == LicenseType.LIFETIME:
        return None
    if license_type == LicenseType.CUSTOM:
        return custom_expires_at
    days = duration_days if duration_days is not None else settings.default_trial_days
    return now + timedelta(days=days)


def build_entitlement_claims(
    license_obj: License,
    device_obj: Optional[Device],
    grace_days: int,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Build canonical claims signed by the server for SDK/client verification."""

    current_time = now or datetime.now(timezone.utc)
    grace_until = current_time + timedelta(days=grace_days)
    return {
        "jti": str(uuid.uuid4()),
        "iss": settings.license_issuer,
        "sub": str(license_obj.id),
        "pid": str(license_obj.product_id),
        "did": str(device_obj.id) if device_obj else None,
        "license_type": license_obj.license_type.value
        if isinstance(license_obj.license_type, LicenseType)
        else str(license_obj.license_type),
        "status": license_obj.status.value
        if isinstance(license_obj.status, LicenseStatus)
        else str(license_obj.status),
        "features": license_obj.features or {},
        "iat": int(current_time.timestamp()),
        "exp": int(license_obj.expires_at.timestamp()) if license_obj.expires_at else None,
        "grace_until": int(grace_until.timestamp()),
    }


async def issue_license(
    session: AsyncSession,
    product_id: uuid.UUID,
    license_type: LicenseType,
    max_devices: int = 1,
    duration_days: Optional[int] = None,
    starts_at: Optional[datetime] = None,
    expires_at: Optional[datetime] = None,
    features: Optional[Dict[str, Any]] = None,
    customer_email: Optional[str] = None,
    customer_user_id: Optional[uuid.UUID] = None,
    plan_id: Optional[uuid.UUID] = None,
    auto_activate: bool = True,
) -> tuple[License, str]:
    """Create a new license record and return `(license, plaintext_license_key)`."""

    stmt = select(Product).where(Product.id == product_id, Product.deleted_at.is_(None))
    product = (await session.execute(stmt)).scalar_one_or_none()
    if not product:
        raise NotFoundError("Product not found")

    now = datetime.now(timezone.utc)
    effective_start = starts_at or now
    effective_expiry = _compute_expiry(
        license_type=license_type,
        now=effective_start,
        duration_days=duration_days,
        custom_expires_at=expires_at,
    )

    initial_status = (
        LicenseStatus.TRIAL
        if license_type == LicenseType.TRIAL and auto_activate
        else (LicenseStatus.ACTIVE if auto_activate else LicenseStatus.PENDING)
    )

    raw_key, prefix, key_hash = generate_license_key()
    license_record = License(
        product_id=product.id,
        plan_id=plan_id,
        customer_user_id=customer_user_id,
        customer_email=customer_email.lower().strip() if customer_email else None,
        license_key_prefix=prefix,
        license_key_hash=key_hash,
        license_type=license_type,
        status=initial_status,
        max_devices=max_devices,
        features=features or {},
        starts_at=effective_start,
        expires_at=effective_expiry,
    )
    session.add(license_record)
    await session.flush()
    return license_record, raw_key


async def start_trial_license(
    session: AsyncSession,
    product_id: uuid.UUID,
    device_fingerprint: str,
    customer_email: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    """Start a trial for a product with anti-abuse and server-authoritative timestamps."""

    stmt = select(Product).where(Product.id == product_id, Product.deleted_at.is_(None))
    product = (await session.execute(stmt)).scalar_one_or_none()
    if not product:
        raise NotFoundError("Product not found")

    prod_settings = product.settings
    trial_days = prod_settings.default_trial_days if prod_settings else settings.default_trial_days
    grace_days = prod_settings.offline_grace_days if prod_settings else settings.default_offline_grace_days
    allow_multiple = prod_settings.allow_multiple_trials if prod_settings else False

    fp_hash = hash_device_fingerprint(device_fingerprint)
    ip_hash = hash_ip_address(ip_address)
    now = datetime.now(timezone.utc)

    existing_stmt = select(Trial).where(
        Trial.product_id == product.id,
        Trial.fingerprint_hash == fp_hash,
    )
    existing_trials = (await session.execute(existing_stmt)).scalars().all()

    risk_score = 0
    if existing_trials:
        risk_score += 70
        if not allow_multiple:
            raise ConflictError(
                message="Trial already used for this product and device",
                code="TRIAL_ALREADY_USED",
                details={"product_id": str(product.id)},
            )

    if customer_email and customer_email.strip().lower().endswith(
        ("@tempmail.com", "@10minutemail.com", "@guerrillamail.com", "@mailinator.com")
    ):
        risk_score += 40

    expires_at = now + timedelta(days=trial_days)
    lic, raw_key = await issue_license(
        session=session,
        product_id=product.id,
        license_type=LicenseType.TRIAL,
        max_devices=1,
        duration_days=trial_days,
        starts_at=now,
        expires_at=expires_at,
        features={"trial": True},
        customer_email=customer_email,
        auto_activate=True,
    )

    device = Device(
        fingerprint_hash=fp_hash,
        last_seen_at=now,
        last_ip_hash=ip_hash,
        risk_score=risk_score,
    )
    session.add(device)
    await session.flush()

    activation = LicenseActivation(
        license_id=lic.id,
        device_id=device.id,
        is_active=True,
        activated_at=now,
        last_verified_at=now,
    )
    session.add(activation)

    trial = Trial(
        product_id=product.id,
        license_id=lic.id,
        customer_email=customer_email.lower().strip() if customer_email else None,
        fingerprint_hash=fp_hash,
        ip_hash=ip_hash,
        risk_score=risk_score,
        status=TrialStatus.ACTIVE,
        started_at=now,
        expires_at=expires_at,
    )
    session.add(trial)
    await session.flush()

    claims = build_entitlement_claims(lic, device, grace_days=grace_days, now=now)
    signed = sign_entitlement_payload(claims)
    return {
        "trial_id": str(trial.id),
        "license_key": raw_key,
        "expires_at": expires_at.isoformat(),
        "entitlement": signed,
    }


async def activate_license_on_device(
    session: AsyncSession,
    product_id: uuid.UUID,
    license_key: str,
    device_fingerprint: str,
    device_label: Optional[str] = None,
    platform: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    """Activate a license key on a device under transactional row locking."""

    key_hash = hash_license_key(license_key)
    stmt = (
        select(License)
        .where(
            License.product_id == product_id,
            License.license_key_hash == key_hash,
            License.deleted_at.is_(None),
        )
        .with_for_update()
    )
    lic = (await session.execute(stmt)).scalar_one_or_none()
    if not lic:
        raise NotFoundError("License key not found for this product")

    now = datetime.now(timezone.utc)
    if lic.status == LicenseStatus.REVOKED:
        raise LicenseValidationError("License has been revoked", code="LICENSE_REVOKED", status_code=403)
    if lic.status == LicenseStatus.SUSPENDED:
        raise LicenseValidationError("License is suspended", code="LICENSE_SUSPENDED", status_code=403)
    if lic.expires_at and now > lic.expires_at:
        validate_license_transition(lic.status, LicenseStatus.EXPIRED)
        lic.status = LicenseStatus.EXPIRED
        raise LicenseValidationError("License has expired", code="LICENSE_EXPIRED", status_code=400)

    if lic.status == LicenseStatus.PENDING:
        validate_license_transition(LicenseStatus.PENDING, LicenseStatus.ACTIVE)
        lic.status = LicenseStatus.ACTIVE
    elif lic.status == LicenseStatus.DEACTIVATED:
        validate_license_transition(LicenseStatus.DEACTIVATED, LicenseStatus.ACTIVE)
        lic.status = LicenseStatus.ACTIVE

    fp_hash = hash_device_fingerprint(device_fingerprint)
    ip_hash = hash_ip_address(ip_address)

    dev_stmt = select(Device).where(Device.fingerprint_hash == fp_hash)
    device = (await session.execute(dev_stmt)).scalar_one_or_none()
    if not device:
        device = Device(
            fingerprint_hash=fp_hash,
            label=device_label,
            platform=platform,
            last_seen_at=now,
            last_ip_hash=ip_hash,
        )
        session.add(device)
        await session.flush()
    else:
        device.last_seen_at = now
        device.last_ip_hash = ip_hash
        if device_label:
            device.label = device_label
        if platform:
            device.platform = platform

    act_stmt = select(LicenseActivation).where(
        LicenseActivation.license_id == lic.id,
        LicenseActivation.device_id == device.id,
    )
    activation = (await session.execute(act_stmt)).scalar_one_or_none()

    active_stmt = select(LicenseActivation).where(
        LicenseActivation.license_id == lic.id,
        LicenseActivation.is_active.is_(True),
    )
    active_activations = (await session.execute(active_stmt)).scalars().all()
    active_count = len(active_activations)

    if activation and activation.is_active:
        activation.last_verified_at = now
    else:
        if active_count >= lic.max_devices:
            raise ConflictError(
                message="Maximum active device limit reached for this license",
                code="DEVICE_LIMIT_REACHED",
                details={"max_devices": lic.max_devices, "active_devices": active_count},
            )
        if activation is None:
            activation = LicenseActivation(
                license_id=lic.id,
                device_id=device.id,
                is_active=True,
                activated_at=now,
                last_verified_at=now,
            )
            session.add(activation)
        else:
            activation.is_active = True
            activation.activated_at = now
            activation.deactivated_at = None
            activation.last_verified_at = now

    grace_days = (
        lic.product.settings.offline_grace_days
        if lic.product and lic.product.settings
        else settings.default_offline_grace_days
    )
    claims = build_entitlement_claims(lic, device, grace_days=grace_days, now=now)
    activation.token_jti = claims["jti"]
    signed = sign_entitlement_payload(claims)

    return {
        "license_id": str(lic.id),
        "device_id": str(device.id),
        "status": lic.status.value,
        "entitlement": signed,
    }