# Developer Guide — Using Universal License Management (`alok-kumar8765`)

This guide explains how a **Developer** (`role="developer"`) can use **Universal License Management** from GitHub (`https://github.com/alok-kumar8765`) via the **Web Dashboard**, **REST API**, and **Python SDK** to onboard clients, generate license keys, manage bound devices, and enforce licenses inside an existing application.

---

## 1. Getting Access & Signing In

1. **Obtain Credentials:** Ask the Platform Owner (`owner`) to create or activate your Developer account (via `/dashboard/owner` or `POST /api/v1/owner/users/register`), or sign in with your provisioned Developer credentials.
2. **Sign In via Web UI:**
   - Open `https://<your-license-server>/login` (or `http://127.0.0.1:8000/login` locally).
   - Enter your email and password, or use **Forgot Password? Reset via Phone OTP** if needed.
   - Open `/profile` to complete your profile, photo/camera capture, primary/secondary government IDs, or phone-OTP password change.
3. **Sign In via API:**
   ```bash
   curl -X POST "http://127.0.0.1:8000/auth/login" \
     -H "Content-Type: application/json" \
     -d '{
       "email": "dev@example.com",
       "password": "YourPassword@123"
     }'
   ```

---

## 2. Using the Web Dashboard (`/dashboard/developer`)

Once signed in, navigate to **`/dashboard/developer`** (**Developer Key & Client Studio**):

- **Register & Manage Clients (`Register & Manage Clients` tab):**
  - Create client accounts with `full_name`, `username`, `email`, `password`, `phone`, `region` (for example `IN-UP`), `location`, and `address`.
  - Inspect your registered clients in the table or open **Full Profile** to review full client details.
- **Generate License Keys (`License Keys` tab):**
  - Fill in `client_name`, `client_email`, `product_slug` (for example `my-tool`), `plan_days` (`7`, `30`, `90`, `180`, or `365`), and `region`.
  - Submit **Generate Key** to issue a signed key (`ULM-XXXD-...`).
- **Search, Filter & Analytics:**
  - Filter issued keys by name, mobile, email, key, region, or status (`all`, `active`, `expired`, `revoked`).
  - View plan distribution (bar chart), issuance trend (line chart), and regional distribution (pie chart).
- **Inspect & Revoke Bound Devices:**
  - Click **Devices** on any issued license key row (or enter a `license_key` in the **Bound Devices & Machine Revocation** panel and click **Load Devices**).
  - Click **Revoke Machine** on an active device to deactivate that `machine_id` immediately.

---

## 3. Using the REST API from Existing Services or Scripts

### Generate a License Key
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/licenses/generate" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <YOUR_TOKEN_IF_USED>" \
  -b cookies.txt \
  -d '{
    "product_slug": "my-tool",
    "plan_days": 30,
    "client_email": "client@example.com",
    "region": "IN-UP",
    "max_devices": 2,
    "is_trial": false
  }'
```

### Register a Scoped Client
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/clients" \
  -H "Content-Type: application/json" \
  -b cookies.txt \
  -d '{
    "full_name": "Acme Operations",
    "username": "acme_ops",
    "email": "client@example.com",
    "password": "ClientPass@123",
    "phone": "+91-9876543210",
    "region": "IN-UP",
    "location": "Lucknow",
    "address": "101 MG Road, Lucknow, UP"
  }'
```

### List Clients, Inspect Devices, Revoke a Device, or Revoke a License Key
```bash
# List your clients
curl -b cookies.txt "http://127.0.0.1:8000/api/v1/clients"

# List bound devices for a license key
curl -b cookies.txt "http://127.0.0.1:8000/api/v1/licenses/ULM-030D-XXXX-XXXX-XXXX-XXXX/devices"

# Revoke a single machine
curl -X POST "http://127.0.0.1:8000/api/v1/licenses/devices/revoke" \
  -H "Content-Type: application/json" \
  -b cookies.txt \
  -d '{
    "license_key": "ULM-030D-XXXX-XXXX-XXXX-XXXX",
    "machine_id": "machine-001"
  }'

# Revoke an entire license key
curl -X POST "http://127.0.0.1:8000/api/v1/licenses/revoke" \
  -H "Content-Type: application/json" \
  -b cookies.txt \
  -d '{
    "license_key": "ULM-030D-XXXX-XXXX-XXXX-XXXX"
  }'
```

---

## 4. Embedding License Enforcement into an Existing Python App

Install the SDK directly from GitHub (`alok-kumar8765`) or a local clone of `sdk/python_license_sdk`:

```bash
# Direct install from GitHub subdirectory (requires git and compatible setuptools)
pip install "git+https://github.com/alok-kumar8765/universal-license-management.git#subdirectory=sdk/python_license_sdk"

# Or from a local clone of the repo
pip install --no-build-isolation --no-deps sdk/python_license_sdk
```

Wire `LicenseClient` into your existing Python application startup or gated feature check:

```python
import platform
import uuid
from python_license_sdk.client import LicenseClient


def get_machine_id() -> str:
    return f"{platform.node()}-{uuid.getnode()}"


def assert_licensed(license_key: str, product_slug: str = "my-tool") -> None:
    client = LicenseClient(
        base_url="https://licenses.yourdomain.com",
        cache_path=".cache/license_state.json",
        signing_secret="your-shared-hmac-secret",
    )
    status = client.verify(
        license_key=license_key,
        product_slug=product_slug,
        machine_id=get_machine_id(),
        hostname=platform.node(),
    )
    if status.get("locked") or not status.get("valid", True):
        raise PermissionError(f"License check failed: {status.get('reason')}")
```

### Best Practices for Developers
- Always pass a consistent `machine_id` per physical or virtual machine so `max_devices` and single-device revocation behave predictably.
- Handle `429 Too Many Requests` (`Retry-After` header) gracefully in background sync loops or retry logic.
- Never hardcode production `SECRET_KEY` or signing secrets inside distributed client binaries.