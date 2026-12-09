from __future__ import annotations

import base64
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.config import settings
from app.database import engine
from app.main import app, ensure_schema_and_seed


def test_health_and_sqlite_wal():
    ensure_schema_and_seed()
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        assert res.json()["phase"] in (1, 2, 3, 4)

    with engine.connect() as conn:
        mode = conn.execute(text("PRAGMA journal_mode;")).scalar()
        assert mode and mode.lower() == "wal"


def test_login_me_and_api_key_flow():
    ensure_schema_and_seed()
    with TestClient(app) as client:
        login_res = client.post(
            "/auth/login",
            json={"email": settings.DEFAULT_DEV_EMAIL, "password": settings.DEFAULT_DEV_PASSWORD},
        )
        assert login_res.status_code == 200
        assert login_res.json()["role"] == "developer"

        me_res = client.get("/auth/me")
        assert me_res.status_code == 200
        assert me_res.json()["email"] == settings.DEFAULT_DEV_EMAIL

        key_res = client.post("/auth/api-keys", json={"name": "Test CLI Key"})
        assert key_res.status_code == 201
        raw_api_key = key_res.json()["api_key"]
        assert raw_api_key.startswith("ulm_live_")

        header_client = TestClient(app)
        header_client.headers.update({"X-API-Key": raw_api_key})
        me_via_key = header_client.get("/auth/me")
        assert me_via_key.status_code == 200
        assert me_via_key.json()["email"] == settings.DEFAULT_DEV_EMAIL


def test_register_user_with_camera_and_gov_id():
    ensure_schema_and_seed()
    suffix = uuid4().hex[:8]
    username = f"kyc_dev_{suffix}"
    email = f"kyc_dev_{suffix}@example.com"

    fake_photo_b64 = base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 64).decode("ascii")
    fake_id_b64 = base64.b64encode(b"%PDF-1.4" + b"1" * 64).decode("ascii")

    with TestClient(app) as test_client:
        res = test_client.post(
            "/auth/register",
            json={
                "username": username,
                "email": email,
                "password": "StrongPassword123!",
                "full_name": "KYC Test Developer",
                "phone": "+91-9988776655",
                "address": "123 MG Road, Lucknow",
                "location": "Lucknow, IN-UP",
                "region": "IN-UP",
                "role": "developer",
                "camera_photo_mime": "image/jpeg",
                "camera_photo_b64": fake_photo_b64,
                "gov_id_type": "Passport",
                "gov_id_number": "P1234567",
                "gov_id_filename": "id_proof.pdf",
                "gov_id_mime": "application/pdf",
                "gov_id_b64": fake_id_b64,
            },
        )
        assert res.status_code == 201
        body = res.json()
        assert body["username"] == username
        assert body["verification_status"] == "pending_review"