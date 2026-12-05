from __future__ import annotations

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import httpx
import pytest
from python_license_sdk import LicenseClient, LicenseLockedError
from app.config import settings
from app.database import SessionLocal
from app.main import app, ensure_schema_and_seed
from app.models import LicenseKey

ensure_schema_and_seed()
client = TestClient(app)


def _get_dev_api_key() -> str:
    login = client.post(
        "/auth/login",
        json={"email": settings.DEFAULT_DEV_EMAIL, "password": settings.DEFAULT_DEV_PASSWORD},
    )
    assert login.status_code == 200
    created = client.post("/auth/api-keys", json={"name": "Phase2 SDK Key"})
    assert created.status_code == 201
    return created.json()["api_key"]


@pytest.mark.parametrize("plan_days", [7, 30, 90, 180, 365])
def test_generate_and_verify_all_plans(plan_days: int):
    api_key = _get_dev_api_key()
    headers = {"X-API-Key": api_key}

    gen = client.post(
        "/api/v1/licenses/generate",
        headers=headers,
        json={
            "product_slug": "billing-cli",
            "plan_days": plan_days,
            "client_email": f"client{plan_days}@example.com",
            "region": "IN-DL",
            "max_devices": 1,
            "is_trial": plan_days == 7,
        },
    )
    assert gen.status_code == 201
    data = gen.json()
    assert data["plan_days"] == plan_days

    ver = client.post(
        "/api/v1/licenses/verify",
        json={
            "license_key": data["license_key"],
            "product_slug": "billing-cli",
            "machine_id": f"machine-{plan_days}-001",
            "hostname": "dev-workstation",
        },
    )
    assert ver.status_code == 200
    assert ver.json()["valid"] is True
    assert ver.json()["locked"] is False


def test_expiry_lock_and_sdk_enforcement(monkeypatch):
    api_key = _get_dev_api_key()
    headers = {"X-API-Key": api_key}

    gen = client.post(
        "/api/v1/licenses/generate",
        headers=headers,
        json={
            "product_slug": "pos-tool",
            "plan_days": 30,
            "client_email": "shop@example.com",
            "region": "IN-MH",
            "max_devices": 1,
        },
    )
    assert gen.status_code == 201
    lic_key = gen.json()["license_key"]

    with SessionLocal() as db:
        row = db.query(LicenseKey).filter(LicenseKey.license_key == lic_key).first()
        assert row is not None
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()

    orig_post = httpx.Client.post
    asgi_client = TestClient(app)

    def _fake_post(self, url, json=None, **kwargs):
        path = str(url).replace("http://127.0.0.1:8000", "").replace("http://testserver", "")
        return orig_post(asgi_client, path, json=json)

    monkeypatch.setattr(httpx.Client, "post", _fake_post)

    sdk_client = LicenseClient(
        base_url="http://127.0.0.1:8000",
        product_slug="pos-tool",
        license_key=lic_key,
        signing_secret=settings.SECRET_KEY,
        machine_id="shop-pc-1",
    )

    with pytest.raises(LicenseLockedError):
        sdk_client.enforce()