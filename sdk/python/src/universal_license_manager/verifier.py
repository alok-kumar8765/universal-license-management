import base64
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from universal_license_manager.exceptions import SignatureVerificationError
from universal_license_manager.models import LicenseInfo, LicenseStatus


def canonical_payload_bytes(payload: Dict[str, Any]) -> bytes:
    """Serialize payload canonically matching server Ed25519 signing."""

    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def verify_signed_entitlement(
    envelope: Dict[str, Any],
    public_key_pem: str,
    expected_product_id: str,
    now: Optional[datetime] = None,
    offline_mode: bool = False,
) -> LicenseInfo:
    """Verify Ed25519 signature and parse entitlement claims into LicenseInfo."""

    if not public_key_pem.strip():
        raise SignatureVerificationError("Ed25519 public key is required to verify entitlements")

    payload = envelope.get("payload")
    sig_b64 = envelope.get("signature")
    if not isinstance(payload, dict) or not isinstance(sig_b64, str):
        raise SignatureVerificationError("Malformed signed entitlement envelope")

    try:
        pem_bytes = public_key_pem.strip().replace("\\n", "\n").encode("utf-8")
        public_key = serialization.load_pem_public_key(pem_bytes)
        if not isinstance(public_key, Ed25519PublicKey):
            raise SignatureVerificationError("Provided public key is not Ed25519")
        signature = base64.b64decode(sig_b64.encode("ascii"), validate=True)
        public_key.verify(signature, canonical_payload_bytes(payload))
    except SignatureVerificationError:
        raise
    except (InvalidSignature, ValueError, TypeError) as exc:
        raise SignatureVerificationError("Invalid Ed25519 signature on entitlement") from exc

    pid = str(payload.get("pid", ""))
    if pid != expected_product_id:
        raise SignatureVerificationError("Entitlement product_id does not match client product_id")

    raw_status = str(payload.get("status", "unknown")).lower()
    try:
        status = LicenseStatus(raw_status)
    except ValueError:
        status = LicenseStatus.UNKNOWN

    exp_ts = payload.get("exp")
    grace_ts = payload.get("grace_until")
    iat_ts = payload.get("iat")

    expires_at = datetime.fromtimestamp(float(exp_ts), tz=timezone.utc) if exp_ts is not None else None
    grace_until = (
        datetime.fromtimestamp(float(grace_ts), tz=timezone.utc) if grace_ts is not None else None
    )
    issued_at = datetime.fromtimestamp(float(iat_ts), tz=timezone.utc) if iat_ts is not None else None

    current_time = now or datetime.now(timezone.utc)
    if offline_mode and grace_until is not None and current_time > grace_until:
        status = LicenseStatus.EXPIRED
    elif expires_at is not None and current_time > expires_at and not offline_mode:
        status = LicenseStatus.EXPIRED

    features_raw = payload.get("features")
    features = features_raw if isinstance(features_raw, dict) else {}

    return LicenseInfo(
        license_id=str(payload.get("sub")) if payload.get("sub") else None,
        product_id=pid,
        device_id=str(payload.get("did")) if payload.get("did") else None,
        status=status,
        license_type=str(payload.get("license_type")) if payload.get("license_type") else None,
        features=features,
        issued_at=issued_at,
        expires_at=expires_at,
        grace_until=grace_until,
        offline_verified=offline_mode,
    )