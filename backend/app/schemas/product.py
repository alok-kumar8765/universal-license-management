import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

from app.models.enums import LicenseType


class ProductCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    slug: str = Field(..., min_length=2, max_length=120, pattern="^[a-z0-9-]+$")
    description: Optional[str] = Field(default=None, max_length=2000)
    default_trial_days: int = Field(default=7, ge=1, le=365)
    default_max_devices: int = Field(default=2, ge=1, le=1000)
    offline_grace_days: int = Field(default=7, ge=0, le=90)
    allow_multiple_trials: bool = False
    allow_device_transfer: bool = True
    webhook_url: Optional[str] = Field(default=None, max_length=500)


class ProductUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    is_active: Optional[bool] = None
    default_trial_days: Optional[int] = Field(default=None, ge=1, le=365)
    default_max_devices: Optional[int] = Field(default=None, ge=1, le=1000)
    offline_grace_days: Optional[int] = Field(default=None, ge=0, le=90)
    allow_multiple_trials: Optional[bool] = None
    allow_device_transfer: Optional[bool] = None
    webhook_url: Optional[str] = Field(default=None, max_length=500)


class ProductResponse(BaseModel):
    id: uuid.UUID
    developer_id: uuid.UUID
    slug: str
    name: str
    description: Optional[str] = None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class LicensePlanCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    code: str = Field(..., min_length=2, max_length=80)
    license_type: LicenseType
    duration_days: Optional[int] = Field(default=None, ge=1, le=3650)
    max_devices: int = Field(default=1, ge=1, le=1000)
    price_cents: int = Field(default=0, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=8)
    features: Dict[str, Any] = Field(default_factory=dict)


class LicensePlanResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    name: str
    code: str
    license_type: LicenseType
    duration_days: Optional[int] = None
    max_devices: int
    price_cents: int
    currency: str
    features: Dict[str, Any]
    is_active: bool

    model_config = {"from_attributes": True}