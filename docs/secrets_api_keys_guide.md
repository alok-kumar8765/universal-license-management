# Secrets, Signing Keys & Configuration Guide

Keep all secret keys, signing keys, and third-party credentials out of source control and load them via environment variables or a local `.env` file (ignored by `.gitignore`).

---

## 1. Core Application Secret (`SECRET_KEY`)

- **Where it is read:** Loaded through `app/config.py` (`settings.SECRET_KEY`) and used in `app/services/license_service.py` (`sign_license_payload` / `verify_license_signature`) as well as session/auth security.
- **How to set it:** Set `SECRET_KEY` in your `.env` file or system environment variables before starting Uvicorn or running tests:
  ```env
  SECRET_KEY=replace-with-a-long-random-hex-or-base64-secret
  ```
- **Generate a strong key:**
  ```bash
  python -c "import secrets; print(secrets.token_hex(32))"
  ```

---

## 2. Database & Backup Configuration

- **Database URL:** Configure your database connection string in `.env` / environment variables according to `app/config.py` (defaulting to local SQLite when not overridden, or pointing to your SQLAlchemy database URL).
- **Local Backup Path:** Either enter a custom local directory in the **Database Backup** card on `/dashboard/owner` (for example `D:\LicenseBackups`) or leave it blank to use the default backup folder (`data/backups`).
- **Cloud Backup Credentials:** When triggering **Local + Cloud** backup (`include_cloud=true`) on `/dashboard/owner`, any missing cloud configuration keys or config file targets are reported in the response's `cloud_setup` details—add those required provider keys to your `.env` or environment configuration before enabling cloud backups in production.

---

## 3. SDK Signing & Client Configuration (`python_license_sdk`)

- **Where SDK code lives:** `sdk/python_license_sdk/python_license_sdk/` (`__init__.py`, `client.py`, `offline_cache.py`, `verifier.py`).
- **Offline Cache HMAC Secret:** `offline_cache.py` signs cached license payloads with an HMAC key so tampered cache files are rejected within the `72h` offline grace window. Pass or configure the signing secret consistently in your SDK initialization/verifier setup and protect the local cache file path on the client machine.
- **Server Base URL:** Pass your API base URL (such as `http://127.0.0.1:8000` or your production HTTPS origin) when instantiating `LicenseClient`.

---

## 4. Security Checklist

- Never commit `.env`, SQLite databases with live user data, backup archives, or raw secret keys to GitHub (`alok-kumar8765`).
- Rotate `SECRET_KEY` if it is ever exposed, keeping in mind that rotating the HMAC key affects verification of previously signed payloads.