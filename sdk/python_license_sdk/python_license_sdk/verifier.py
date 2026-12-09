from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import platform
import uuid


class LicenseLockedError(RuntimeError):
    """Raised when a license is expired, revoked, invalid, or exceeds device limits."""


def get_machine_fingerprint() -> str:
    node = uuid.getnode()
    system_info = f"{platform.system()}-{platform.machine()}-{platform.node()}-{node}"
    return hashlib.sha256(system_info.encode("utf-8")).hexdigest()[:32]


def verify_hmac_signature(
    signing_secret: str,
    license_key: str,
    product_slug: str,
    plan_days: int,
    expires_at_iso: str,
    signature: str,
) -> bool:
    canonical = f"{license_key}|{product_slug}|{plan_days}|{expires_at_iso}"
    expected = hmac.new(
        signing_secret.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


@dataclass
class LicenseState:
    valid: bool
    locked: bool
    reason: str
    status: str
    plan_days: int
    days_remaining: int
    expires_at: str