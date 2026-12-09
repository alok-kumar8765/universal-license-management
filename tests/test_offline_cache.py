from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import httpx
import pytest
from python_license_sdk.client import LicenseClient
from python_license_sdk.offline_cache import OfflineLicenseCache
from python_license_sdk.verifier import LicenseLockedError, LicenseState


def _future_iso(days: int = 10) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def _past_iso(days: int = 1) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def test_offline_cache_write_and_load_valid_grace(tmp_path: Path):
    cache_file = tmp_path / "grace.json"
    cache = OfflineLicenseCache(cache_path=cache_file, signing_secret="test-secret", grace_hours=48)

    written = cache.write_cache(
        license_key="ulm-030d-test-key-01",
        product_slug="my-tool",
        machine_id="machine-abc",
        expires_at=_future_iso(15),
        plan_days=30,
    )
    assert written == cache_file
    assert cache_file.exists()

    loaded = cache.load_valid_grace(
        license_key="ULM-030D-TEST-KEY-01",
        product_slug="my-tool",
        machine_id="machine-abc",
    )
    assert loaded is not None
    assert loaded["locked"] is False
    assert loaded["reason"] == "offline_grace_cache"
    assert loaded["plan_days"] == 30


def test_offline_cache_rejects_tampered_data_and_wrong_machine(tmp_path: Path):
    cache_file = tmp_path / "grace.json"
    cache = OfflineLicenseCache(cache_path=cache_file, signing_secret="test-secret", grace_hours=48)
    cache.write_cache(
        license_key="ULM-030D-TEST-KEY-01",
        product_slug="my-tool",
        machine_id="machine-abc",
        expires_at=_future_iso(10),
        plan_days=30,
    )

    # Wrong machine_id
    assert (
        cache.load_valid_grace(
            license_key="ULM-030D-TEST-KEY-01",
            product_slug="my-tool",
            machine_id="other-machine",
        )
        is None
    )

    # Tamper with file content
    tampered = json.loads(cache_file.read_text(encoding="utf-8"))
    tampered["plan_days"] = 365
    cache_file.write_text(json.dumps(tampered), encoding="utf-8")

    assert (
        cache.load_valid_grace(
            license_key="ULM-030D-TEST-KEY-01",
            product_slug="my-tool",
            machine_id="machine-abc",
        )
        is None
    )


def test_offline_cache_rejects_expired_license(tmp_path: Path):
    cache_file = tmp_path / "grace.json"
    cache = OfflineLicenseCache(cache_path=cache_file, signing_secret="test-secret", grace_hours=48)
    cache.write_cache(
        license_key="ULM-030D-EXPIRED",
        product_slug="my-tool",
        machine_id="machine-abc",
        expires_at=_past_iso(1),
        plan_days=30,
    )

    assert (
        cache.load_valid_grace(
            license_key="ULM-030D-EXPIRED",
            product_slug="my-tool",
            machine_id="machine-abc",
        )
        is None
    )


def test_license_client_falls_back_to_grace_cache_on_network_error(tmp_path: Path, monkeypatch):
    cache_file = tmp_path / "sdk_grace.json"
    secret = "sdk-signing-secret"
    cache = OfflineLicenseCache(cache_path=cache_file, signing_secret=secret, grace_hours=72)
    cache.write_cache(
        license_key="ULM-030D-OFFLINE",
        product_slug="my-tool",
        machine_id="machine-xyz",
        expires_at=_future_iso(7),
        plan_days=30,
    )

    class FailingClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            raise httpx.ConnectError("Network down")

    monkeypatch.setattr(httpx, "Client", FailingClient)

    sdk_client = LicenseClient(
        base_url="http://127.0.0.1:8000",
        product_slug="my-tool",
        license_key="ULM-030D-OFFLINE",
        signing_secret=secret,
        machine_id="machine-xyz",
        cache_path=cache_file,
        grace_hours=72,
    )
    state = sdk_client.enforce()
    assert isinstance(state, LicenseState)
    assert state.locked is False
    assert state.reason == "offline_grace_cache"


def test_license_client_raises_when_offline_without_cache(tmp_path: Path, monkeypatch):
    class FailingClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            raise httpx.ConnectError("Network down")

    monkeypatch.setattr(httpx, "Client", FailingClient)

    sdk_client = LicenseClient(
        base_url="http://127.0.0.1:8000",
        product_slug="my-tool",
        license_key="ULM-030D-NO-CACHE",
        signing_secret="sdk-signing-secret",
        machine_id="machine-xyz",
        cache_path=tmp_path / "missing.json",
    )
    with pytest.raises(LicenseLockedError):
        sdk_client.enforce()