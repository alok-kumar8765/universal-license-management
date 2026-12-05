from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field

ALLOWED_PLAN_DAYS = Literal[7, 30, 90, 180, 365]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    region: str
    is_active: bool

    model_config = {"from_attributes": True}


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

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    role: Literal["developer", "client"] = "developer"
    region: str = Field(default="IN-UP", min_length=2, max_length=64)