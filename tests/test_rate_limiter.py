from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.rate_limiter import rate_limiter

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_rate_limiter_buckets():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def test_login_rate_limit_returns_429_with_retry_after():
    payload = {"email": "nobody@example.com", "password": "wrongpassword"}

    for _ in range(10):
        res = client.post("/auth/login", json=payload)
        assert res.status_code != 429

    blocked = client.post("/auth/login", json=payload)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert int(blocked.headers["Retry-After"]) >= 1
    assert "Rate limit exceeded" in blocked.json()["detail"]


def test_license_verify_rate_limit_isolated_per_license_key():
    base_body = {
        "license_key": "ULM-030D-AAAA-BBBB-CCCC-DDDD",
        "product_slug": "my-tool",
        "machine_id": "test-machine-01",
        "hostname": "pytest-host",
    }

    for _ in range(60):
        res = client.post("/api/v1/licenses/verify", json=base_body)
        assert res.status_code != 429

    blocked = client.post("/api/v1/licenses/verify", json=base_body)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1

    other_body = {**base_body, "license_key": "ULM-030D-1111-2222-3333-4444"}
    allowed = client.post("/api/v1/licenses/verify", json=other_body)
    assert allowed.status_code != 429