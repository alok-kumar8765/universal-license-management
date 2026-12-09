# Web & API Routes Reference

Base URL (local development): `http://127.0.0.1:8000`

---

## 1. Web / UI Routes (Jinja2 HTML Templates)

| Route | Purpose | Typical Role / Access |
| :--- | :--- | :--- |
| `/` | Home / landing entry point | Public / Authenticated |
| `/login` | Sign-in page (`login.html`) and Forgot Password via Phone OTP | Public |
| `/dashboard/owner` | Platform Owner Control Center (`owner_dashboard.html`) — backups, owner key renewal, analytics, KYC review, device inspection & revocation | `owner` |
| `/dashboard/developer` | Developer Key & Client Studio (`dev_dashboard.html`) — key generation, analytics, client registration/profiles, device inspection & revocation | `developer`, `owner` |
| `/portal/client` | Client License Portal (`client_portal.html`) — account profile, assigned licenses, license activation & lock checker | Authenticated / `client` |
| `/profile` | Profile, live camera/photo capture, primary/secondary Gov IDs, and OTP password change (`profile.html`) | Authenticated user |

---

## 2. Authentication & Profile API Routes (`/auth`)

| Method & Path | Purpose | Notes |
| :--- | :--- | :--- |
| `POST /auth/login` | JSON login returning token/session response | Rate-limited (`enforce_auth_rate_limit`, returns `429` + `Retry-After` on burst) |
| `POST /auth/login-form` | HTML form login used by `/login` | Redirects/sets session cookie on success |
| `POST /auth/logout` | Clears session/token and logs out user | Called from `base.html` header button |
| `GET /auth/me` | Returns current authenticated user profile | Used by `profile.html` on load |
| `PUT /auth/profile` | Updates profile fields, photo, and Gov IDs #1/#2 | Requires primary Gov ID #1 |
| `POST /auth/forgot-password` | Sends phone OTP for password reset | Used in `/login` reset flow |
| `POST /auth/reset-password` | Verifies OTP and sets a new password | Used in `/login` reset flow |
| `POST /auth/change-password/send-otp` | Sends phone OTP for authenticated password change | Used in `profile.html` |
| `POST /auth/change-password` | Verifies OTP and changes password | Used in `profile.html` |

---

## 3. Licensing, Device & Client API Routes (`/api/v1`)

| Method & Path | Purpose | Notes |
| :--- | :--- | :--- |
| `POST /api/v1/licenses/generate` | Generates a new license key (`7`, `30`, `90`, `180`, `365` days) | Signs payload with HMAC-SHA256 and logs `AuditLog` |
| `POST /api/v1/licenses/verify` | Verifies license validity, expiry, clock tamper, and device binding | Rate-limited (`enforce_verify_rate_limit`); blocks revoked/deactivated devices |
| `POST /api/v1/licenses/revoke` | Revokes an entire license key | Owner or owning developer; logs `AuditLog` |
| `GET /api/v1/licenses/{license_key}/devices` | Lists bound `DeviceActivation` records for a license key | Used by Developer/Owner UI and API clients |
| `POST /api/v1/licenses/devices/revoke` | Revokes/deactivates a specific `machine_id` on a `license_key` | Sets `is_active = False` and records audit action |
| `GET /api/v1/clients` | Lists clients registered under the current developer | Scoped to authenticated developer |
| `POST /api/v1/clients` | Registers a new client account with login credentials and location/address | Used in `dev_dashboard.html` |
| `GET /api/v1/clients/{client_id}` | Fetches full profile details for a single client | Used by client profile modal |
| `GET /api/v1/analytics/summary` | Returns filtered license counts, plan/region distributions, and license rows | Powers bar, line, and pie charts in dashboards |
| `GET /api/v1/analytics/export` | Exports analytics/licenses as `csv` or `json` (`?format=csv` / `?format=json`) | Linked from `/dashboard/owner` |
| `GET /api/v1/owner/license-status` | Returns current `OwnerPlatformLicense` status and remaining days | Owner dashboard banner |
| `POST /api/v1/owner/license/renew` | Renews the owner platform license for `7`–`365` days | Owner dashboard action |
| `GET /api/v1/owner/users` | Lists platform users for KYC & fraud review | Owner dashboard table |
| `POST /api/v1/owner/users/register` | Creates a managed developer or client account | Owner dashboard modal |
| `POST /api/v1/owner/users/{user_id}/verify` | Updates user `verification_status`, fraud flag, or `is_active` state | Owner dashboard KYC action |
| `POST /api/v1/owner/backups/run` | Runs local backup (`include_cloud=false`) or local + cloud backup (`include_cloud=true`) | Returns saved file path, size, and cloud status/setup hints |