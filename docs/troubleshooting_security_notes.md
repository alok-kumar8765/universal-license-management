# Troubleshooting & Security Notes

Practical checks for resolving common setup, build, test, and security issues in **Universal License Management**.

---

## 1. Common Issues & Fixes

### Editable SDK Install Fails (`build_editable` missing)
- **Cause:** `pip install -e` with `--no-build-isolation` is running in an environment whose `setuptools` version is too old for PEP 660 editable wheels, or stale build artifacts exist.
- **Fix:** Upgrade `setuptools` (`>=68.0`) inside your active virtual environment or install non-editably with `pip install --no-build-isolation --no-deps sdk/python_license_sdk`.

### `python -m py_compile` Does Nothing
- **Cause:** Running `python -m py_compile` with no file arguments exits cleanly without compiling targets.
- **Fix:** Pass explicit `.py` file paths or run `python -m compileall app sdk/python_license_sdk tests`.

### Revoked Machine Still Appears Allowed
- **Cause:** `machine_id` passed during verification differs from the `machine_id` stored during activation (for example, extra leading/trailing spaces or casing differences).
- **Fix:** Normalize `machine_id` consistently across client activation, device listing (`GET /api/v1/licenses/{license_key}/devices`), and revocation (`POST /api/v1/licenses/devices/revoke`).

### `429 Too Many Requests` with `Retry-After` Header
- **Cause:** Repeated login attempts or license verification bursts hit `enforce_auth_rate_limit` or `enforce_verify_rate_limit` in `app/rate_limiter.py`.
- **Fix:** Wait for the duration indicated in the `Retry-After` header or space out verification/login requests in client code and tests.

---

## 2. Security & Hardening Checklist

- **Rotate Secrets:** Never keep placeholder or default `SECRET_KEY` values in production. Generate a strong secret per environment and keep `.env` out of version control.
- **Protect Offline Cache & Backups:** Restrict file permissions on local offline license cache files and database backup directories (`data/backups` or custom local paths).
- **Verify Role & Audit Coverage:** Ensure owner-only routes (`/api/v1/owner/*`) and developer-scoped actions enforce authentication and write `AuditLog` entries for sensitive changes like revocations.
- **Review OTP & Auth Flows:** Before production deployment, confirm phone OTP delivery and password reset rate limits match your operational security policy.