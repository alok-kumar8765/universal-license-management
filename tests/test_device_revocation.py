from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    if resp.status_code == 200 and resp.json().get("access_token"):
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}
    return {}


def test_device_list_and_revoke_flow(client: TestClient, db: Session):
    # Ensure a developer or owner user exists in your test DB/fixtures, or register/login as needed.
    # If your conftest already provides a logged-in client or user credentials, adapt here.
    headers = _login_headers(client, "dev@example.com", "Developer@123")

    gen_resp = client.post(
        "/api/v1/licenses/generate",
        headers=headers,
        json={
            "product_slug": "my-tool",
            "plan_days": 30,
            "client_email": "client@example.com",
            "region": "IN-UP",
            "max_devices": 2,
            "is_trial": False,
        },
    )
    assert gen_resp.status_code in (200, 201), gen_resp.text
    lic = gen_resp.json()
    license_key = lic["license_key"]

    # Activate two machines via /verify
    for machine_id, hostname in [("dev-machine-1", "host-1"), ("dev-machine-2", "host-2")]:
        v_resp = client.post(
            "/api/v1/licenses/verify",
            json={
                "license_key": license_key,
                "product_slug": "my-tool",
                "machine_id": machine_id,
                "hostname": hostname,
            },
        )
        assert v_resp.status_code == 200, v_resp.text
        assert v_resp.json().get("locked") is False

    # List bound devices
    list_resp = client.get(f"/api/v1/licenses/{license_key}/devices", headers=headers)
    assert list_resp.status_code == 200, list_resp.text
    devices = list_resp.json()
    assert len(devices) == 2
    assert {d["machine_id"] for d in devices} == {"dev-machine-1", "dev-machine-2"}

    # Revoke dev-machine-1
    revoke_resp = client.post(
        "/api/v1/licenses/devices/revoke",
        headers=headers,
        json={"license_key": license_key, "machine_id": "dev-machine-1"},
    )
    assert revoke_resp.status_code == 200, revoke_resp.text
    assert revoke_resp.json().get("is_active") is False

    # Re-verify revoked machine -> should be locked
    reverify_revoked = client.post(
        "/api/v1/licenses/verify",
        json={
            "license_key": license_key,
            "product_slug": "my-tool",
            "machine_id": "dev-machine-1",
            "hostname": "host-1",
        },
    )
    assert reverify_revoked.status_code == 200, reverify_revoked.text
    assert reverify_revoked.json().get("locked") is True

    # Active machine should still verify cleanly
    reverify_active = client.post(
        "/api/v1/licenses/verify",
        json={
            "license_key": license_key,
            "product_slug": "my-tool",
            "machine_id": "dev-machine-2",
            "hostname": "host-2",
        },
    )
    assert reverify_active.status_code == 200, reverify_active.text
    assert reverify_active.json().get("locked") is False