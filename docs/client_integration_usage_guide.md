# Client Guide — Activating & Using Licenses (`alok-kumar8765`)

This guide explains how a **Client** (`role="client"`) or end-user application team uses a license issued through **Universal License Management** (`https://github.com/alok-kumar8765`) via the **Client Portal**, **REST API**, or **Python SDK** inside an existing project.

---

## 1. Accessing Your Account & Licenses via Web Portal

1. **Sign In:** Go to `https://<your-license-server>/login` (or `http://127.0.0.1:8000/login` locally) and log in with the email and password provided by your developer or administrator.
2. **View Assigned Licenses & Profile (`/portal/client`):**
   - Open `/portal/client` to view your account profile (`full_name`, `@username`, `email`, `phone`, `region`, `location`, `address`, and `verification_status`).
   - Check the **Your Assigned Licenses** table to see your `license_key`, `product_slug`, `plan_days` (`7`, `30`, `90`, `180`, or `365`), and current `status`.
3. **Test Activation & Lock Status:**
   - Use the **Client License Activation & Lock Status** card on `/portal/client` with your `license_key`, `product_slug`, and `machine_id` to see whether the license is `ACTIVE` or `LOCKED` (`reason`, `plan_days`, and `days_remaining`).
4. **Update Profile / KYC / Password (`/profile`):**
   - Visit `/profile` to update contact/address details, upload or capture a profile photo, submit required primary/secondary government IDs, or change your password via phone OTP.

---

## 2. Verifying & Activating via REST API

Call `POST /api/v1/licenses/verify` from your existing application, installer, or backend service to activate/verify a license on a machine:

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/licenses/verify" \
  -H "Content-Type: application/json" \
  -d '{
    "license_key": "ULM-030D-XXXX-XXXX-XXXX-XXXX",
    "product_slug": "my-tool",
    "machine_id": "client-workstation-01",
    "hostname": "client-workstation-01"
  }'
```

### Interpreting the Verification Response
- **Active (`locked: false`):** Your license and device activation are valid; inspect `days_remaining` and `plan_days`.
- **Locked (`locked: true`):** Access should be blocked or restricted. Common `reason` values include:
  - `license_not_found` — Check that the license key was typed accurately.
  - `product_mismatch` — Ensure `product_slug` matches the product the key was issued for.
  - `license_revoked` — The license key itself was revoked.
  - `subscription_expired` — The plan duration (`7`, `30`, `90`, `180`, or `365` days) has elapsed; contact your developer/provider for renewal.
  - `max_devices_reached` — The active device limit for this license has been reached; ask your developer to revoke an unused device or increase `max_devices`.
  - `device_deactivated` — This specific `machine_id` was revoked; contact your developer if you need access restored or re-provisioned.
  - `clock_tamper_detected` — System clock appears rolled back relative to prior verification; check system date/time settings.

---

## 3. Using `python_license_sdk` Inside an Existing Python Project

### Install the SDK
```bash
# Install from GitHub (alok-kumar8765)
pip install "git+https://github.com/alok-kumar8765/universal-license-management.git#subdirectory=sdk/python_license_sdk"

# Or from a local copy of sdk/python_license_sdk
pip install --no-build-isolation --no-deps sdk/python_license_sdk
```

### Integrate into Your Existing Project
```python
import socket
from python_license_sdk.client import LicenseClient

LICENSE_KEY = "ULM-030D-XXXX-XXXX-XXXX-XXXX"
PRODUCT_SLUG = "my-tool"
MACHINE_ID = "client-workstation-01"

license_client = LicenseClient(
    base_url="http://127.0.0.1:8000",
    cache_path="data/offline_license_cache.json",
    signing_secret="shared-hmac-secret-from-provider",
)

status = license_client.verify(
    license_key=LICENSE_KEY,
    product_slug=PRODUCT_SLUG,
    machine_id=MACHINE_ID,
    hostname=socket.gethostname(),
)

if status.get("locked"):
    raise SystemExit(f"Application locked ({status.get('reason')}). Contact your license provider.")

print(f"Verified! Plan: {status.get('plan_days')}d | Days remaining: {status.get('days_remaining')}")
```

### Offline Grace Behavior
- If the license server is temporarily unreachable, `LicenseClient` can use its HMAC-signed local cache within the **72-hour offline grace window** so your application can continue operating during brief network outages.
- Keep your `machine_id` stable across restarts and do not manually edit the signed cache file.