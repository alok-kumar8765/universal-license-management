from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from fastapi.testclient import TestClient
from app.config import settings
from app.database import SessionLocal
from app.main import app, ensure_schema_and_seed
from app.models import OwnerPlatformLicense
from app.rate_limiter import rate_limiter

ensure_schema_and_seed()
client = TestClient(app)


def _owner_headers() -> dict:
    login = client.post(
        "/auth/login",
        json={"email": settings.DEFAULT_OWNER_EMAIL, "password": settings.DEFAULT_OWNER_PASSWORD},
    )
    assert login.status_code == 200
    created = client.post("/auth/api-keys", json={"name": "Phase4 Owner Key"})
    assert created.status_code == 201
    return {"X-API-Key": created.json()["api_key"]}


def test_owner_self_lock_and_renewal():
    rate_limiter.reset()
    headers = _owner_headers()

    with SessionLocal() as db:
        rec = db.query(OwnerPlatformLicense).first()
        assert rec is not None
        rec.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        rec.status = "expired"
        db.commit()

    blocked = client.post(
        "/api/v1/licenses/generate",
        headers=headers,
        json={
            "product_slug": "locked-product",
            "plan_days": 30,
            "client_email": "c@example.com",
            "region": "IN-UP",
            "max_devices": 1,
        },
    )
    assert blocked.status_code == 402

    renewed = client.post(
        "/api/v1/owner/license/renew",
        headers=headers,
        json={"plan_days": 365, "is_trial": False},
    )
    assert renewed.status_code == 200
    assert renewed.json()["locked"] is False

    allowed = client.post(
        "/api/v1/licenses/generate",
        headers=headers,
        json={
            "product_slug": "unlocked-product",
            "plan_days": 30,
            "client_email": "c@example.com",
            "region": "IN-UP",
            "max_devices": 1,
        },
    )
    assert allowed.status_code == 201


def test_rate_limit_and_local_backup():
    rate_limiter.reset()
    headers = _owner_headers()

    backup_res = client.post("/api/v1/owner/backups/run", headers=headers, json={"include_cloud": False})
    assert backup_res.status_code == 200
    b_data = backup_res.json()
    assert Path(b_data["file_path"]).exists()
    assert len(b_data["sha256_checksum"]) == 64

    # Trigger rate limit with low per-call scope check via direct limiter
    rate_limiter.reset()
    for _ in range(3):
        rate_limiter.check("test_scope:user1", limit=3)
    from fastapi import HTTPException
    import pytest

    with pytest.raises(HTTPException) as exc_info:
        rate_limiter.check("test_scope:user1", limit=3)
    assert exc_info.value.status_code == 429