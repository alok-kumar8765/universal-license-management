# Python License SDK Usage Guide (`python_license_sdk`)

This guide covers integrating `universal-license-sdk` (`python_license_sdk`) into a Python client application to verify licenses against your FastAPI backend and use the 72-hour offline grace cache when connectivity is interrupted.

---

## 1. Installation

Install the SDK package into your target Python environment (`>=3.9`):

```bash
pip install --no-build-isolation --no-deps sdk/python_license_sdk
```

---

## 2. Verifying a License Online with Offline Grace Cache

Use `LicenseClient` (or your SDK's verifier/client helpers in `python_license_sdk`) to call `/api/v1/licenses/verify` and persist a signed local cache entry for offline grace enforcement:

```python
from python_license_sdk.client import LicenseClient

client = LicenseClient(
    base_url="http://127.0.0.1:8000",
    cache_path="data/license_cache.json",
    signing_secret="replace-with-your-shared-hmac-secret",
)

result = client.verify(
    license_key="ULM-030D-XXXX-XXXX-XXXX-XXXX",
    product_slug="my-tool",
    machine_id="machine-001",
    hostname="workstation-01",
)

if result.get("locked") or not result.get("valid", True):
    raise RuntimeError(f"License blocked: {result.get('reason')}")

print("License active. Days remaining:", result.get("days_remaining"))
```

*(Adjust keyword argument names or return attributes/keys if your `LicenseClient` or `verifier.py` uses specific method signatures.)*

---

## 3. How Offline Grace Caching Behaves

- **Online Success:** When `/api/v1/licenses/verify` succeeds and is not locked, the SDK updates the signed local cache with the verified license state and timestamp.
- **Network / HTTP Failure (`httpx.HTTPError`):** If the server is unreachable or returns a transport error, the SDK checks the local HMAC-signed cache within the 72-hour grace window before locking access.
- **Revoked or Locked Response:** If the server explicitly returns `locked=True` (such as `device_deactivated`, `license_revoked`, `subscription_expired`, or `max_devices_reached`), enforce the lock immediately rather than granting offline grace.

---

## 4. Running SDK Tests

```bash
pytest -v tests/test_offline_cache.py
```