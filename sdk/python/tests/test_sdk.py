from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from universal_license_manager import (
    LicenseClient,
    LicenseConfig,
    LicenseStatus,
    SignatureVerificationError,
    verify_signed_entitlement,
)
from universal_license_manager.verifier import canonical_payload_bytes


def _make_keypair() -> tuple[Ed25519PrivateKey, str]:
    priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return priv, pub_pem


def test_verify_signed_entitlement_valid() -> None:
    priv, pub_pem = _make_keypair()
    now = datetime.now(timezone.utc)
    payload = {
        "jti": "tok-1",
        "iss": "ulms-authority",
        "sub": "lic-123",
        "pid": "prod-abc",
        "did": "dev-1",
        "license_type": "time_based",
        "status": "active",
        "features": {"pro": True},
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=30)).timestamp()),
        "grace_until": int((now + timedelta(days=7)).timestamp()),
    }
    import base64

    sig = base64.b64encode(priv.sign(canonical_payload_bytes(payload))).decode("ascii")
    info = verify_signed_entitlement(
        {"payload": payload, "signature": sig, "algorithm": "Ed25519"},
        public_key_pem=pub_pem,
        expected_product_id="prod-abc",
        now=now,
    )
    assert info.status == LicenseStatus.ACTIVE
    assert info.features["pro"] is True


def test_verify_signed_entitlement_rejects_tampered_payload() -> None:
    priv, pub_pem = _make_keypair()
    now = datetime.now(timezone.utc)
    payload = {
        "jti": "tok-2",
        "iss": "ulms-authority",
        "sub": "lic-123",
        "pid": "prod-abc",
        "status": "active",
        "iat": int(now.timestamp()),
        "exp": None,
        "grace_until": int((now + timedelta(days=7)).timestamp()),
    }
    import base64

    sig = base64.b64encode(priv.sign(canonical_payload_bytes(payload))).decode("ascii")
    tampered = dict(payload, status="active", features={"hacked": True})
    with pytest.raises(SignatureVerificationError):
        verify_signed_entitlement(
            {"payload": tampered, "signature": sig},
            public_key_pem=pub_pem,
            expected_product_id="prod-abc",
        )


def test_client_init_requires_credentials(tmp_path: Path) -> None:
    cfg = LicenseConfig(
        api_key="ulms_pk_test",
        product_id="prod-1",
        cache_file=tmp_path / "cache.json",
    )
    client = LicenseClient(config=cfg)
    assert client.get_license_info() is None