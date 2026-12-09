from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field

ALLOWED_PLAN_DAYS = Literal[7, 30, 90, 180, 365]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)


class ManagedUserCreateRequest(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(default="", max_length=32)
    address: str = Field(default="", max_length=500)
    location: str = Field(default="Lucknow, IN-UP", max_length=120)
    region: str = Field(default="IN-UP", min_length=2, max_length=64)
    role: Literal["developer", "client"] = "client"
    profile_photo_mime: str = Field(default="image/jpeg", max_length=64)
    profile_photo_b64: str = Field(default="")
    gov_id_1_type: str = Field(default="Passport", max_length=64)
    gov_id_1_number: str = Field(default="", max_length=100)
    gov_id_1_filename: str = Field(default="", max_length=255)
    gov_id_1_mime: str = Field(default="", max_length=100)
    gov_id_1_b64: str = Field(default="")
    gov_id_2_type: str = Field(default="", max_length=64)
    gov_id_2_number: str = Field(default="", max_length=100)
    gov_id_2_filename: str = Field(default="", max_length=255)
    gov_id_2_mime: str = Field(default="", max_length=100)
    gov_id_2_b64: str = Field(default="")


class ProfileUpdateRequest(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=5, max_length=32)
    address: str = Field(min_length=2, max_length=500)
    location: str = Field(min_length=2, max_length=120)
    region: str = Field(min_length=2, max_length=64)
    profile_photo_mime: str = Field(default="image/jpeg", max_length=64)
    profile_photo_b64: str = Field(default="")
    gov_id_1_type: str = Field(min_length=2, max_length=64)
    gov_id_1_number: str = Field(min_length=2, max_length=100)
    gov_id_1_filename: str = Field(default="", max_length=255)
    gov_id_1_mime: str = Field(default="", max_length=100)
    gov_id_1_b64: str = Field(default="")
    gov_id_2_type: str = Field(default="", max_length=64)
    gov_id_2_number: str = Field(default="", max_length=100)
    gov_id_2_filename: str = Field(default="", max_length=255)
    gov_id_2_mime: str = Field(default="", max_length=100)
    gov_id_2_b64: str = Field(default="")


class SendChangePasswordOtpRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=32)


class ChangePasswordWithOtpRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=32)
    otp_code: str = Field(min_length=4, max_length=12)
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordOtpRequest(BaseModel):
    email: EmailStr
    phone: str = Field(min_length=5, max_length=32)


class ResetPasswordWithOtpRequest(BaseModel):
    email: EmailStr
    phone: str = Field(min_length=5, max_length=32)
    otp_code: str = Field(min_length=4, max_length=12)
    new_password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    phone: str
    address: str
    location: str
    region: str
    role: str
    verification_status: str
    fraud_flag_reason: str = ""
    is_active: bool

    model_config = {"from_attributes": True}


class UserVerifyActionRequest(BaseModel):
    verification_status: Literal["verified", "flagged", "pending_review"]
    fraud_flag_reason: str = ""
    is_active: Optional[bool] = None


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class ApiKeyCreatedResponse(BaseModel):
    id: int
    name: str
    key_prefix: str
    api_key: str
    created_at: datetime


class ApiKeyItemResponse(BaseModel):
    id: int
    name: str
    key_prefix: str
    is_active: bool
    last_used_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class LicenseGenerateRequest(BaseModel):
    product_slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    plan_days: ALLOWED_PLAN_DAYS
    client_name: str = Field(default="Client User", min_length=1, max_length=120)
    client_email: EmailStr
    region: str = Field(default="IN-UP", min_length=2, max_length=64)
    max_devices: int = Field(default=1, ge=1, le=50)
    is_trial: bool = False


class LicenseRecordResponse(BaseModel):
    id: int
    product_slug: str
    license_key: str
    signature: str
    plan_days: int
    is_trial: bool
    client_name: str = ""
    client_email: str
    region: str
    max_devices: int
    status: str
    issued_at: datetime
    expires_at: datetime
    active_devices: int = 0

    model_config = {"from_attributes": True}


class LicenseVerifyRequest(BaseModel):
    license_key: str = Field(min_length=8, max_length=120)
    product_slug: str = Field(min_length=2, max_length=100)
    machine_id: str = Field(min_length=4, max_length=160)
    hostname: str = Field(default="unknown", max_length=120)
    client_timestamp: Optional[datetime] = None


class LicenseVerifyResponse(BaseModel):
    valid: bool
    locked: bool
    reason: str
    status: str
    plan_days: int
    product_slug: str
    client_email: str
    expires_at: datetime
    days_remaining: int
    signature: str


class LicenseRevokeRequest(BaseModel):
    license_key: str = Field(min_length=8, max_length=120)


class OwnerLicenseIssueRequest(BaseModel):
    plan_days: ALLOWED_PLAN_DAYS
    is_trial: bool = False


class OwnerLicenseStatusResponse(BaseModel):
    owner_key: str
    plan_days: int
    is_trial: bool
    status: str
    locked: bool
    expires_at: datetime
    days_remaining: int


class BackupTriggerRequest(BaseModel):
    include_cloud: bool = True
    local_dir: Optional[str] = None