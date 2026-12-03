import base64
import json
from typing import Any, Dict, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from app.core.config import settings
from app.core.exceptions import AppError


def generate_ed25519_keypair_pem() -> Tuple[str, str]:
    """Generate a new Ed25519 keypair in PEM format (for provisioning/testing)."""

    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")

    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    return private_pem, public_pem


def _load_private_key() -> Ed25519PrivateKey:
    pem_raw = settings.ed25519_private_key_pem.strip()
    if not pem_raw:
        raise AppError(
            message="Ed25519 signing private key is not configured on the server",
            code="SIGNING_KEY_MISSING",
            status_code=500,
        )
    pem_bytes = pem_raw.replace("\\n", "\n").encode("utf-8")
    key = serialization.load_pem_private_key(pem_bytes, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise AppError(
            message="Configured signing key is not a valid Ed25519 private key",
            code="INVALID_SIGNING_KEY",
            status_code=500,
        )
    return key


def _load_public_key_from_pem(public_pem: str) -> Ed25519PublicKey:
    pem_bytes = public_pem.replace("\\n", "\n").encode("utf-8")
    key = serialization.load_pem_public_key(pem_bytes)
    if not isinstance(key, Ed25519PublicKey):
        raise AppError(
            message="Invalid Ed25519 public key",
            code="INVALID_PUBLIC_KEY",
            status_code=500,
        )
    return key


def canonical_payload_bytes(payload: Dict[str, Any]) -> bytes:
    """Serialize entitlement claims deterministically for signing/verification."""

    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def sign_entitlement_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Sign an entitlement payload with the server's Ed25519 private key."""

    private_key = _load_private_key()
    raw_bytes = canonical_payload_bytes(payload)
    signature = private_key.sign(raw_bytes)
    return {
        "payload": payload,
        "signature": base64.b64encode(signature).decode("ascii"),
        "algorithm": "Ed25519",
    }


def verify_entitlement_envelope(envelope: Dict[str, Any], public_key_pem: str) -> bool:
    """Verify a signed entitlement envelope using an Ed25519 public key PEM."""

    payload = envelope.get("payload")
    sig_b64 = envelope.get("signature")
    if not isinstance(payload, dict) or not isinstance(sig_b64, str):
        return False

    try:
        public_key = _load_public_key_from_pem(public_key_pem)
        signature = base64.b64decode(sig_b64.encode("ascii"), validate=True)
        public_key.verify(signature, canonical_payload_bytes(payload))
        return True
    except (InvalidSignature, ValueError, TypeError, AppError):
        return False