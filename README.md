# Universal License Management

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688.svg)](https://fastapi.tiangolo.com/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-ORM-red.svg)](https://www.sqlalchemy.org/)
[![Alpine.js](https://img.shields.io/badge/Alpine.js-3.x-8BC0D0.svg)](https://alpinejs.dev/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-UI-38B2AC.svg)](https://tailwindcss.com/)
[![Tests](https://img.shields.io/badge/tests-19%2B%20passing-brightgreen.svg)](#)
[![GitHub](https://img.shields.io/badge/GitHub-alok--kumar8765-181717.svg)](https://github.com/alok-kumar8765)

A multi-role licensing, machine-activation, offline SDK verification, KYC, and analytics platform built with **FastAPI**, **SQLAlchemy**, **Jinja2**, **Alpine.js**, **Chart.js**, and a companion **`python_license_sdk`** package featuring HMAC-signed 72-hour offline grace caching.

---

## Table of Contents

1. [Purpose of This Project](#purpose-of-this-project)
2. [How to Use](#how-to-use)
3. [Key Features](#key-features)
4. [System Requirements](#system-requirements)
5. [Installation](#installation)
6. [Setup & Configuration](#setup--configuration)
7. [Data Flow Diagram (DFD)](#data-flow-diagram-dfd)
8. [Entity-Relationship Diagram (ER)](#entity-relationship-diagram-er)
9. [Project File Structure](#project-file-structure)
10. [Pros and Cons](#pros-and-cons)
11. [Limitations](#limitations)
12. [Known Bugs and Security Vulnerabilities](#known-bugs-and-security-vulnerabilities)
13. [Future Updates](#future-updates)
14. [Contributing](#contributing)
15. [Acknowledgements & Star](#acknowledgements--star)

---

## Purpose of This Project

Software vendors, indie developers, and internal engineering teams often need a unified way to issue time-bound licenses (`7`, `30`, `90`, `180`, and `365` day plans), bind licenses to specific machines (`machine_id`), revoke compromised devices or keys immediately, protect endpoints against brute-force and clock-tamper abuse, and let client applications keep running during brief network outages via a signed offline grace cache.

**Universal License Management** provides a centralized control plane for:
- **Platform Owners (`owner`):** Overseeing platform license status/renewal, backing up data locally or to cloud targets, reviewing user KYC and fraud flags, inspecting analytics, and managing bound devices.
- **Developers (`developer`):** Registering/managing client accounts, generating HMAC-signed license keys across multi-day plans, tracking analytics/trends, and inspecting or revoking bound client machines.
- **Clients (`client`):** Viewing assigned licenses and account details in the client portal, checking activation/lock status, and integrating `universal-license-sdk` (`python_license_sdk`) into Python applications.

---

## How to Use

1. **Start the FastAPI Application:** Launch the server after configuring environment secrets and initializing the database (see [ADMIN_AND_COMMANDS.md](ADMIN_AND_COMMANDS.md) and [SECRETS_AND_KEYS.md](SECRETS_AND_KEYS.md)).
2. **Sign In by Role:** Open `/login` and authenticate as a Platform Owner, Developer, or Client (see [ROUTES_REFERENCE.md](ROUTES_REFERENCE.md)).
3. **Register Clients & Issue License Keys:** In `/dashboard/developer` (or `/dashboard/owner`), create client profiles and generate a license key for a `product_slug`, `plan_days` tier, `region`, and `max_devices` limit.
4. **Verify & Enforce in Client Apps:** Use `LicenseClient` from `python_license_sdk` in your target application to call `/api/v1/licenses/verify`, bind `machine_id`, and fall back to an HMAC-signed 72-hour offline grace cache when the network is unavailable.
5. **Manage Devices & Renewals:** Inspect bound `DeviceActivation` records per `license_key` and revoke specific machines (`POST /api/v1/licenses/devices/revoke`) directly from the dashboard UI or API.

---

## Key Features

- **Multi-Tier License Plans:** Supports `7`, `30`, `90`, `180`, and `365` day plans with HMAC-SHA256 payload signatures and automatic expiration/lock enforcement.
- **Role-Based Dashboards & Client Portal:** Dedicated views for Platform Owner (`/dashboard/owner`), Developer (`/dashboard/developer`), Client (`/portal/client`), Login (`/login`), and Profile/KYC (`/profile`).
- **Device Binding & Instant Revocation:** Tracks bound machines (`machine_id`, `hostname`, `is_active`, `activated_at`, `last_seen_at`), exposes `/api/v1/licenses/{license_key}/devices` and `/api/v1/licenses/devices/revoke`, and integrates inspection/revocation controls into the Owner and Developer UIs.
- **Offline SDK Grace Cache (`python_license_sdk`):** Resilient `httpx`-backed `LicenseClient` with tamper-evident HMAC-signed local caching over a 72-hour offline window.
- **Rate Limiting & Tamper Checks:** Sliding-window rate limiting with `Retry-After` headers on auth and verification endpoints, plus clock-tamper detection on license verification.
- **Owner Self-Lock, Backups & KYC:** Platform license lock/renewal controls, local/cloud backup service helpers, CSV/JSON analytics export, Chart.js visualizations, and user profile/ID verification workflows.

---

## System Requirements

- **Python:** `3.9` or higher (`>=3.9`).
- **Web Framework & ORM:** FastAPI, Uvicorn/ASGI server, SQLAlchemy, Pydantic, Jinja2.
- **SDK Client Dependency:** `httpx>=0.27.0` (declared in `sdk/python_license_sdk/pyproject.toml`).
- **Browser (for UI):** Modern browser with JavaScript enabled (loads Tailwind CSS, Alpine.js 3.x, and Chart.js 4.4.1 via CDN in `base.html`).

---

## Installation

1. **Clone the Repository:**
   ```bash
   git clone https://github.com/alok-kumar8765/universal-license-management.git
   cd universal-license-management
   ```

2. **Create and Activate a Virtual Environment:**
   ```bash
   python -m venv env
   # Windows (CMD)
   env\Scripts\activate.bat
   # macOS / Linux
   source env/bin/activate
   ```

3. **Install Application & SDK Dependencies:**
   ```bash
   pip install -r requirements.txt
   pip install --no-build-isolation --no-deps sdk/python_license_sdk
   ```
   *(If `--no-build-isolation` fails due to an older `setuptools` in your environment, ensure `setuptools>=68.0` is installed in the active environment before running editable/non-editable SDK installation.)*

---

## Setup & Configuration

1. **Configure Secrets & Environment Variables:** Set `SECRET_KEY` (used for license HMAC signing and session/token security) and any database or optional cloud backup credentials before starting the server. See [SECRETS_AND_KEYS.md](SECRETS_AND_KEYS.md) for exact variable names and placement rules.
2. **Bootstrap Admin / Owner Account:** Create or initialize your Platform Owner / superuser account as documented in [ADMIN_AND_COMMANDS.md](ADMIN_AND_COMMANDS.md).
3. **Run Compilation & Tests:**
   ```bash
   python -m compileall app sdk/python_license_sdk tests
   pytest -v
   ```

---

## Data Flow Diagram (DFD)

```text
+-------------------+        HTTPS / JSON        +-----------------------------------+
| Client App        | --------------------------> | FastAPI Router Layer              |
| (python_license_  | <-------------------------- | (auth_router.py, license_api.py,  |
|  sdk + httpx)     |   Signed Status / 429       |  analytics/owner/client routers)  |
+-------------------+   + Retry-After             +-----------------------------------+
  |         ^                                                   |
  |         | Offline / Network Error                           v
  |         | (within 72h grace window)             +-----------------------------------+
  v         |                                       | Rate Limiter & Service Layer      |
+-------------------+                               | (rate_limiter.py,                 |
| HMAC Offline      |                               |  license_service.py,              |
| Grace Cache       |                               |  owner_service.py)                |
+-------------------+                               +-----------------------------------+
                                                                |
                                                                v
+-------------------+        Browser / Fetch        +-----------------------------------+
| Owner / Dev /     | <-------------------------> | SQLAlchemy ORM & Database +       |
| Client UI         |   Jinja2 + Alpine.js +      | Local/Cloud Backups & AuditLog    |
| (base.html, etc.) |   Chart.js                  +-----------------------------------+
+-------------------+
```

---

## Entity-Relationship Diagram (ER)

```text
+-----------------------+          1          N +-----------------------+
|         User          |------------------------>|      LicenseKey       |
+-----------------------+     developer_id      +-----------------------+
| id (PK)               |                         | id (PK)               |
| username              |                         | developer_id (FK)     |
| email                 |                         | license_key (Unique)  |
| full_name             |                         | product_slug          |
| role                  |                         | signature             |
| phone                 |                         | plan_days             |
| region / location     |                         | is_trial              |
| address               |                         | client_email          |
| gov_id_1_* / gov_id_2_*|                        | region                |
| verification_status   |                         | max_devices           |
| is_active             |                         | status                |
+-----------------------+                         | issued_at             |
        |                                         | expires_at            |
        | 1                                       | last_verified_at      |
        |                                         +-----------------------+
        | N                                                   |
+-----------------------+                                     | 1
|       AuditLog        |                                     |
+-----------------------+                                     | N
| id (PK)               |                         +-----------------------+
| actor_user_id (FK)    |                         |   DeviceActivation    |
| action                |                         +-----------------------+
| detail                |                         | id (PK)               |
| ip_address            |                         | license_id (FK)       |
| created_at            |                         | machine_id            |
+-----------------------+                         | hostname              |
                                                  | is_active             |
+-----------------------+                         | activated_at          |
|  OwnerPlatformLicense |                         | last_seen_at          |
+-----------------------+                         +-----------------------+
| id (PK)               |
| owner_key             |
| plan_days             |
| status                |
| expires_at            |
+-----------------------+
```

---

## Project File Structure

```text
universal-license-management/
├── app/
│   ├── config.py
│   ├── models.py
│   ├── schemas.py
│   ├── rate_limiter.py
│   ├── routers/
│   │   ├── auth_router.py
│   │   └── license_api.py
│   ├── services/
│   │   ├── license_service.py
│   │   └── owner_service.py
│   ├── static/
│   │   └── js/
│   │       └── dashboard.js
│   └── templates/
│       ├── base.html
│       ├── client_portal.html
│       ├── dev_dashboard.html
│       ├── login.html
│       ├── owner_dashboard.html
│       └── profile.html
├── sdk/
│   └── python_license_sdk/
│       ├── pyproject.toml
│       └── python_license_sdk/
│           ├── __init__.py
│           ├── client.py
│           ├── offline_cache.py
│           └── verifier.py
├── tests/
│   ├── test_offline_cache.py
│   └── test_device_revocation.py
├── PROGRESS.md
├── README.md
├── ADMIN_AND_COMMANDS.md
├── ROUTES_REFERENCE.md
└── SECRETS_AND_KEYS.md
```

---

## Pros and Cons

### Pros
- **Resilient Client Verification:** Combines online license enforcement with an HMAC-signed 72-hour offline grace cache in `python_license_sdk`.
- **Granular Machine Control:** Supports per-license `max_devices` caps, device listing, and single-machine revocation without revoking the entire license key.
- **Clear Role Separation:** Tailored workflows for Platform Owners, Developers, and Clients, backed by audit logging and KYC fields.
- **Low-Friction Frontend:** Server-rendered Jinja2 templates paired with lightweight Alpine.js reactivity and Chart.js visualizations.

### Cons
- **CDN-Dependent Frontend Assets:** `base.html` loads Tailwind CSS, Alpine.js, and Chart.js from external CDNs, which requires internet access for full UI styling/charts unless vendored locally.
- **Manual/Environment-Specific Packaging:** Installing `python_license_sdk` with `--no-build-isolation` depends on pre-installed build tools in the target Python environment.
- **No Dedicated UI Browser Suite Yet:** Automated tests cover backend/SDK behavior rather than full end-to-end browser click flows.

---

## Limitations

- Supported license plan durations are constrained to `7`, `30`, `90`, `180`, and `365` days.
- Offline SDK grace caching applies within its configured `72h` window and relies on local cache integrity and clock sanity.
- Full-stack integration behavior depends on environment configuration for authentication cookies/tokens, database engine, and optional cloud backup credentials.

---

## Known Bugs and Security Vulnerabilities

- **Whitespace / Case Normalization Consistency on Device Revocation:** `license_service.py` strips `payload.machine_id` during verification, and `license_api.py` strips `payload.machine_id` on revocation; ensure any callers or tests normalize `machine_id` consistently and avoid accidental leading/trailing whitespace.
- **Secret Strength & Rotation:** Using a weak or default `SECRET_KEY` undermines HMAC license signatures, offline cache signing, and session/token security. Always generate a high-entropy `SECRET_KEY` per environment and never commit `.env` files or credentials to Git.
- **OTP / Dev Flows in Non-Production:** Review OTP handling and registration/login endpoints before exposing the service publicly so debug/dev conveniences are disabled or locked down in production.

---

## Future Updates

- Automated browser/UI tests (e.g., Playwright) for device listing and revocation in `dev_dashboard.html` and `owner_dashboard.html`.
- Hardened cloud backup provider adapters and credential validation checks.
- Local/offline asset bundling option for environments without outbound CDN access.
- Expanded role-based test fixtures covering owner, developer, and client permissions across all endpoints.

---

## Contributing

Contributions are welcome via GitHub (`alok-kumar8765`):

1. Fork the repository and create a feature or bugfix branch.
2. Keep changes scoped and preserve existing role permissions, audit logging, and UI conventions.
3. Run `python -m compileall app sdk/python_license_sdk tests` and `pytest -v` before opening a pull request.
4. Open a pull request with a clear summary of changes and test results.

---

## Acknowledgements & Star

Developed by **Alok Kumar Kaushal** (`@alok-kumar8765`).

If this project helps you manage software licenses, machine activations, or offline-capable client SDKs, please **star the repository** on GitHub (`https://github.com/alok-kumar8765`) and share feedback or issues!