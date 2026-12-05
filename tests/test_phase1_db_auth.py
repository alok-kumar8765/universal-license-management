from __future__ import annotations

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