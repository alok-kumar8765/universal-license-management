import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import LicenseStatus, LicenseType


class IssueLicenseRequest(BaseModel):
    product_id: uuid.UUID
    plan_id: Optional[uuid.UUID] = None
    customer_email: Optional[EmailStr] = None
    license_type: LicenseType = LicenseType.TIME_BASED
    duration_days: Optional[int] = Field(default=30, ge=1, le=3650)
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    max_devices: int = Field(default=1, ge=1, le=1000)
    features: Dict[str, Any] = Field(default_factory=dict)


class LicenseResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    plan_id: Optional[uuid.UUID] = None
    customer_email: Optional[str] = None
    license_key_prefix: str
    license_type: LicenseType
    status: LicenseStatus
    max_devices: int
    features: Dict[str, Any]
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class IssueLicenseResponse(BaseModel):
    license: LicenseResponse
    license_key: str


class TrialStartRequest(BaseModel):
    product_id: uuid.UUID
    device_fingerprint: str = Field(..., min_length=8, max_length=512)
    customer_email: Optional[EmailStr] = None


class ActivateLicenseRequest(BaseModel):
    product_id: uuid.UUID
    license_key: str = Field(..., min_length=6, max_length=256)
    device_fingerprint: str = Field(..., min_length=8, max_length=512)
    device_label: Optional[str] = Field(default=None, max_length=120)
    platform: Optional[str] = Field(default=None, max_length=80)


class VerifyLicenseRequest(BaseModel):
    product_id: uuid.UUID
    license_key: str = Field(..., min_length=6, max_length=256)
    device_fingerprint: str = Field(..., min_length=8, max_length=512)


class RenewLicenseRequest(BaseModel):
    license_id: uuid.UUID
    extra_days: int = Field(..., ge=1, le=3650)


class RevokeLicenseRequest(BaseModel):
    license_id: uuid.UUID
    reason: Optional[str] = Field(default=None, max_length=255)


class DeactivateDeviceRequest(BaseModel):
    license_id: uuid.UUID
    device_fingerprint: str = Field(..., min_length=8, max_length=512)


class SignedEntitlementEnvelope(BaseModel):
    payload: Dict[str, Any]
    signature: str
    algorithm: str = "Ed25519"