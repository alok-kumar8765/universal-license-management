import hashlib
import hmac
import secrets
from typing import Optional

from app.core.config import settings


def generate_license_key() -> tuple[str, str, str]:
    """Generate a formatted license key, its short display prefix, and its peppered HMAC hash."""

    segments = [secrets.token_hex(2).upper() for _ in range(4)]
    raw_key = f"ULMS-{'-'.join(segments)}"
    prefix = raw_key[:14]
    key_hash = hash_license_key(raw_key)
    return raw_key, prefix, key_hash


def hash_license_key(raw_key: str) -> str:
    """Compute a keyed HMAC-SHA256 digest of a license key."""

    normalized = raw_key.strip().upper().encode("utf-8")
    pepper = settings.api_key_pepper.encode("utf-8")
    return hmac.new(pepper, normalized, hashlib.sha256).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Generate a public/application API key, display prefix, and SHA-256 hash."""

    secret_part = secrets.token_urlsafe(24)
    raw_api_key = f"ulms_pk_{secret_part}"
    prefix = raw_api_key[:16]
    key_hash = hash_api_key(raw_api_key)
    return raw_api_key, prefix, key_hash


def hash_api_key(raw_api_key: str) -> str:
    """Hash an API key using HMAC-SHA256 with the server pepper."""

    pepper = settings.api_key_pepper.encode("utf-8")
    return hmac.new(pepper, raw_api_key.strip().encode("utf-8"), hashlib.sha256).hexdigest()


def hash_device_fingerprint(raw_fingerprint: str) -> str:
    """Hash a client device fingerprint with a dedicated non-PII salt."""

    salt = settings.device_fingerprint_salt.encode("utf-8")
    return hmac.new(salt, raw_fingerprint.strip().encode("utf-8"), hashlib.sha256).hexdigest()


def hash_ip_address(ip_address: Optional[str]) -> Optional[str]:
    """Hash IP addresses before storing telemetry/trial records."""

    if not ip_address:
        return None
    salt = settings.device_fingerprint_salt.encode("utf-8")
    return hmac.new(salt, ip_address.strip().encode("utf-8"), hashlib.sha256).hexdigest()