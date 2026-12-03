from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List
import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_roles
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.database.session import get_db_session
from app.models.enums import LicenseStatus, RoleName
from app.models.license import Device, License, LicenseActivation
from app.models.product import LicensePlan, Product, ProductSetting
from app.models.user import DeveloperProfile, User
from app.schemas.license import (
    ActivateLicenseRequest,
    DeactivateDeviceRequest,
    IssueLicenseRequest,
    IssueLicenseResponse,
    LicenseResponse,
    RenewLicenseRequest,
    RevokeLicenseRequest,
    TrialStartRequest,
    VerifyLicenseRequest,
)
from app.schemas.product import (
    LicensePlanCreateRequest,
    LicensePlanResponse,
    ProductCreateRequest,
    ProductResponse,
    ProductUpdateRequest,
)
from app.security.ed25519_signer import sign_entitlement_payload
from app.security.identifiers import hash_device_fingerprint, hash_license_key
from app.services.license_service import (
    activate_license_on_device,
    build_entitlement_claims,
    issue_license,
    start_trial_license,
)
from app.services.license_state_machine import validate_license_transition

router = APIRouter(tags=["Products & Licenses"])


async def _resolve_developer_profile(session: AsyncSession, user: User) -> DeveloperProfile:
    if user.developer_profile:
        return user.developer_profile
    if any(r.name == RoleName.ADMIN.value for r in user.roles):
        profile = DeveloperProfile(
            user_id=user.id,
            organization_name="Platform Admin Org",
            support_email=user.email,
            is_approved=True,
        )
        session.add(profile)
        await session.flush()
        return profile
    raise PermissionDeniedError("Developer profile required")


@router.post("/products", response_model=ProductResponse, status_code=201)
async def create_product(
    payload: ProductCreateRequest,
    current_user: User = Depends(require_roles([RoleName.DEVELOPER.value, RoleName.ADMIN.value])),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    existing = (
        await session.execute(select(Product).where(Product.slug == payload.slug))
    ).scalar_one_or_none()
    if existing:
        raise ConflictError("A product with this slug already exists")

    dev_profile = await _resolve_developer_profile(session, current_user)
    product = Product(
        developer_id=dev_profile.id,
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        is_active=True,
    )
    session.add(product)
    await session.flush()

    settings_row = ProductSetting(
        product_id=product.id,
        default_trial_days=payload.default_trial_days,
        default_max_devices=payload.default_max_devices,
        offline_grace_days=payload.offline_grace_days,
        allow_multiple_trials=payload.allow_multiple_trials,
        allow_device_transfer=payload.allow_device_transfer,
        webhook_url=payload.webhook_url,
    )
    session.add(settings_row)
    await session.commit()
    await session.refresh(product)
    return ProductResponse.model_validate(product)


@router.get("/products", response_model=List[ProductResponse])
async def list_products(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> List[ProductResponse]:
    stmt = select(Product).where(Product.deleted_at.is_(None)).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    return [ProductResponse.model_validate(r) for r in rows]


@router.get("/products/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    product = (
        await session.execute(
            select(Product).where(Product.id == product_id, Product.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not product:
        raise NotFoundError("Product not found")
    return ProductResponse.model_validate(product)


@router.patch("/products/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    current_user: User = Depends(require_roles([RoleName.DEVELOPER.value, RoleName.ADMIN.value])),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    product = (
        await session.execute(
            select(Product).where(Product.id == product_id, Product.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not product:
        raise NotFoundError("Product not found")

    if payload.name is not None:
        product.name = payload.name
    if payload.description is not None:
        product.description = payload.description
    if payload.is_active is not None:
        product.is_active = payload.is_active

    await session.commit()
    await session.refresh(product)
    return ProductResponse.model_validate(product)


@router.post("/products/{product_id}/plans", response_model=LicensePlanResponse, status_code=201)
async def create_plan(
    product_id: uuid.UUID,
    payload: LicensePlanCreateRequest,
    current_user: User = Depends(require_roles([RoleName.DEVELOPER.value, RoleName.ADMIN.value])),
    session: AsyncSession = Depends(get_db_session),
) -> LicensePlanResponse:
    product = (
        await session.execute(
            select(Product).where(Product.id == product_id, Product.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not product:
        raise NotFoundError("Product not found")

    plan = LicensePlan(
        product_id=product.id,
        name=payload.name,
        code=payload.code,
        license_type=payload.license_type,
        duration_days=payload.duration_days,
        max_devices=payload.max_devices,
        price_cents=payload.price_cents,
        currency=payload.currency.upper(),
        features=payload.features,
        is_active=True,
    )
    session.add(plan)
    await session.commit()
    await session.refresh(plan)
    return LicensePlanResponse.model_validate(plan)


@router.post("/licenses", response_model=IssueLicenseResponse, status_code=201)
async def create_license_endpoint(
    payload: IssueLicenseRequest,
    current_user: User = Depends(require_roles([RoleName.DEVELOPER.value, RoleName.ADMIN.value])),
    session: AsyncSession = Depends(get_db_session),
) -> IssueLicenseResponse:
    lic, raw_key = await issue_license(
        session=session,
        product_id=payload.product_id,
        plan_id=payload.plan_id,
        customer_email=payload.customer_email,
        license_type=payload.license_type,
        duration_days=payload.duration_days,
        starts_at=payload.starts_at,
        expires_at=payload.expires_at,
        max_devices=payload.max_devices,
        features=payload.features,
    )
    await session.commit()
    await session.refresh(lic)
    return IssueLicenseResponse(license=LicenseResponse.model_validate(lic), license_key=raw_key)


@router.get("/licenses", response_model=List[LicenseResponse])
async def list_licenses_endpoint(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> List[LicenseResponse]:
    stmt = select(License).where(License.deleted_at.is_(None)).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    return [LicenseResponse.model_validate(r) for r in rows]


@router.post("/trials/start")
async def start_trial_endpoint(
    payload: TrialStartRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else None
    result = await start_trial_license(
        session=session,
        product_id=payload.product_id,
        device_fingerprint=payload.device_fingerprint,
        customer_email=payload.customer_email,
        ip_address=client_ip,
    )
    await session.commit()
    return result


@router.post("/licenses/activate")
async def activate_license_endpoint(
    payload: ActivateLicenseRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else None
    result = await activate_license_on_device(
        session=session,
        product_id=payload.product_id,
        license_key=payload.license_key,
        device_fingerprint=payload.device_fingerprint,
        device_label=payload.device_label,
        platform=payload.platform,
        ip_address=client_ip,
    )
    await session.commit()
    return result


@router.post("/licenses/verify")
async def verify_license_endpoint(
    payload: VerifyLicenseRequest,
    session: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    key_hash = hash_license_key(payload.license_key)
    lic = (
        await session.execute(
            select(License).where(
                License.product_id == payload.product_id,
                License.license_key_hash == key_hash,
                License.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not lic:
        raise NotFoundError("License not found")

    now = datetime.now(timezone.utc)
    if lic.expires_at and now > lic.expires_at and lic.status not in (LicenseStatus.REVOKED,):
        validate_license_transition(lic.status, LicenseStatus.EXPIRED)
        lic.status = LicenseStatus.EXPIRED
        await session.commit()

    fp_hash = hash_device_fingerprint(payload.device_fingerprint)
    device = (
        await session.execute(select(Device).where(Device.fingerprint_hash == fp_hash))
    ).scalar_one_or_none()

    is_valid = lic.status in (LicenseStatus.ACTIVE, LicenseStatus.TRIAL) and (
        lic.expires_at is None or now <= lic.expires_at
    )
    claims = build_entitlement_claims(lic, device, grace_days=7, now=now)
    signed = sign_entitlement_payload(claims)
    return {
        "valid": is_valid,
        "status": lic.status.value,
        "entitlement": signed,
    }


@router.post("/licenses/renew", response_model=LicenseResponse)
async def renew_license_endpoint(
    payload: RenewLicenseRequest,
    current_user: User = Depends(require_roles([RoleName.DEVELOPER.value, RoleName.ADMIN.value])),
    session: AsyncSession = Depends(get_db_session),
) -> LicenseResponse:
    lic = (
        await session.execute(
            select(License).where(License.id == payload.license_id, License.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not lic:
        raise NotFoundError("License not found")

    now = datetime.now(timezone.utc)
    base_time = lic.expires_at if (lic.expires_at and lic.expires_at > now) else now
    lic.expires_at = base_time + timedelta(days=payload.extra_days)
    if lic.status == LicenseStatus.EXPIRED:
        validate_license_transition(LicenseStatus.EXPIRED, LicenseStatus.ACTIVE)
        lic.status = LicenseStatus.ACTIVE

    await session.commit()
    await session.refresh(lic)
    return LicenseResponse.model_validate(lic)


@router.post("/licenses/revoke", response_model=LicenseResponse)
async def revoke_license_endpoint(
    payload: RevokeLicenseRequest,
    current_user: User = Depends(require_roles([RoleName.DEVELOPER.value, RoleName.ADMIN.value])),
    session: AsyncSession = Depends(get_db_session),
) -> LicenseResponse:
    lic = (
        await session.execute(
            select(License).where(License.id == payload.license_id, License.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not lic:
        raise NotFoundError("License not found")

    validate_license_transition(lic.status, LicenseStatus.REVOKED)
    lic.status = LicenseStatus.REVOKED
    lic.revoked_at = datetime.now(timezone.utc)
    lic.revocation_reason = payload.reason

    await session.commit()
    await session.refresh(lic)
    return LicenseResponse.model_validate(lic)


@router.post("/licenses/deactivate")
async def deactivate_device_endpoint(
    payload: DeactivateDeviceRequest,
    session: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    fp_hash = hash_device_fingerprint(payload.device_fingerprint)
    device = (
        await session.execute(select(Device).where(Device.fingerprint_hash == fp_hash))
    ).scalar_one_or_none()
    if not device:
        raise NotFoundError("Device not found")

    activation = (
        await session.execute(
            select(LicenseActivation).where(
                LicenseActivation.license_id == payload.license_id,
                LicenseActivation.device_id == device.id,
                LicenseActivation.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not activation:
        raise NotFoundError("Active device activation not found")

    activation.is_active = False
    activation.deactivated_at = datetime.now(timezone.utc)
    await session.commit()
    return {"deactivated": True, "license_id": str(payload.license_id), "device_id": str(device.id)}