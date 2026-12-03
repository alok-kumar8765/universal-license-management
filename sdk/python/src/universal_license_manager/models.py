from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional


class LicenseStatus(str, Enum):
    PENDING = "pending"
    TRIAL = "trial"
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"
    UNKNOWN = "unknown"


@dataclass
class LicenseConfig:
    """Configuration for LicenseClient. Never accepts private signing keys."""

    api_key: str
    product_id: str
    base_url: str = "http://localhost:8000/api/v1"
    public_key_pem: Optional[str] = None
    device_fingerprint: Optional[str] = None
    timeout_seconds: float = 10.0
    max_retries: int = 2
    retry_backoff_seconds: float = 0.5
    cache_file: Optional[Path] = None
    offline_grace_seconds: Optional[int] = None


@dataclass
class LicenseInfo:
    """Normalized entitlement information returned to calling software."""

    license_id: Optional[str]
    product_id: str
    device_id: Optional[str]
    status: LicenseStatus
    license_type: Optional[str] = None
    features: Dict[str, Any] = field(default_factory=dict)
    issued_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    grace_until: Optional[datetime] = None
    offline_verified: bool = False


@dataclass
class LicenseResult:
    """Outcome of trial start, activation, verification, or deactivation."""

    is_valid: bool
    status: LicenseStatus
    message: str = ""
    offline: bool = False
    license_key: Optional[str] = None
    info: Optional[LicenseInfo] = None