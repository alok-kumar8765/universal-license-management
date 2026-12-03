# Universal License Management System (ULMS) — Master Blueprint & Engineering Architecture

A production-oriented Universal License Management System (ULMS) separates **authoritative license state and cryptographic signing** (server-side) from **entitlement enforcement** (client/SDK-side). A Python package cannot magically lock down compiled binaries, PHP scripts, or Node.js bundles—so ULMS pairs a **FastAPI + PostgreSQL backend**, **Ed25519 signed entitlement tokens**, a **PyPI-ready Python SDK (`universal-license-manager`)**, a **language-agnostic REST API**, and a **role-separated Next.js/React TypeScript dashboard**.

Note on PyPI naming: Public package indices have adjacent packages such as `license-manager` and `python-license-manager`, so `universal-license-manager` (imported as `universal_license_manager`) must be verified against live PyPI metadata right before publishing—and if taken, use an unambiguous scoped/branded name (e.g., `ulms-client` or `<org>-license-sdk`) while keeping the import module clean.

---

## 1. Core System Architecture & Cross-Language Strategy

ULMS consists of four decoupled layers communicating over HTTPS/TLS with versioned JSON contracts:

1. **Central License Management Backend (`backend/`)**: FastAPI service with SQLAlchemy 2.x, Pydantic v2, and Alembic migrations. Owns authentication, RBAC RBAC, product/plan configuration, trial issuance and anti-abuse checks, device activation caps, Ed25519 entitlement signing, audit logs, and background workers (expiry transitions, reminders, webhooks, backups).
2. **Python SDK (`sdk/python/`)**: Published to PyPI (`PEP 517`/`PEP 518` via `hatchling` or `setuptools`, `PEP 8` compliant). Provides synchronous and async-safe client methods, local cached token verification using an embedded/configured Ed25519 public key, offline grace-period evaluation, structured logging, retries, and typed exceptions.
3. **Multi-Language Integration Layer (`docs/sdk/` & `docs/api/`)**: REST + OpenAPI 3.1 contract so PHP/Laravel, Node.js/Next.js, Java/Spring, C#/.NET, Go, or Ruby apps can call `/api/v1/licenses/activate`, `/api/v1/licenses/verify`, `/api/v1/trials/start`, and `/api/v1/devices/deactivate` directly or via future SDK ports sharing the same signed-token verification rules.
4. **Role-Separated Web UI (`frontend/`)**: Next.js (App Router) + TypeScript + Tailwind CSS with strict route/action separation across **Admin**, **Developer**, and **Customer** portals.

---

## 2. License Lifecycle, State Machine & Offline Reality

### Supported License Types & Policies

* **Free Trial License**: Defaults to **7 days** (configurable per product/plan). Enforces one trial per `(product_id, customer/device fingerprint)` policy with server-side trial records and multi-signal risk scoring (email/domain heuristics, device fingerprint velocity, IP/ASN reputation, disposable identity signals).
* **Time-Based License**: Fixed durations (**30, 90, 180, 365 days**, or custom days). Supports renewal and auto/manual extension without losing activation history.
* **Lifetime License**: No standard expiration date, but **can still be revoked** by an authorized administrator or developer (e.g., fraud/chargeback). Explicitly distinguishes *perpetual license entitlement* from *perpetual server uptime or support*.
* **Custom License**: Explicit `starts_at`, optional `expires_at`, custom `max_devices`, and JSON/structured `features` entitlement map (e.g., `{"export_pdf": true, "seats": 5, "tier": "pro"}`).

### Enforced Status State Machine

Every license record enforces explicit state transitions in the service layer (rejecting invalid jumps with `409 Conflict` or `422 Unprocessable Entity`):

```
PENDING ──► ACTIVE / TRIAL
TRIAL ──► ACTIVE (converted/upgraded) | EXPIRED | SUSPENDED | REVOKED
ACTIVE ──► EXPIRED | SUSPENDED | REVOKED | DEACTIVATED
SUSPENDED ──► ACTIVE | EXPIRED | REVOKED
DEACTIVATED ──► ACTIVE (re-activated within policy) | REVOKED
EXPIRED ──► ACTIVE (renewed/extended) | REVOKED
REVOKED ──► [Terminal state — requires new license issuance]

```

### Server Authority, Clock Skew & Offline Grace Period

* **Server timestamps win**: The backend issues a canonical signed entitlement payload containing `jti`, `iss`, `sub` (license ID), `pid` (product ID), `did` (device ID), `iat`, `exp` (null for lifetime), `grace_until`, `status`, and `features`, signed with an **Ed25519** private key stored only on the server/KMS KMS.
* **Offline grace period**: When the network is unreachable, the SDK verifies the cached Ed25519 signature and checks `now <= grace_until` (e.g., 72 hours to 14 days depending on product policy), bounding local system-clock rollback using monotonic/last-seen server check-in timestamps.
* **No instant offline revocation**: A disconnected client cannot receive real-time push revocation while offline. Once connectivity returns—or when the grace window lapses—the SDK re-validates against `/api/v1/licenses/verify` and enforces `REVOKED`, `SUSPENDED`, or `EXPIRED` states.

---

## 3. Device Management & Privacy-Conscious Fingerprinting

* **Privacy-first device ID**: Hash salted, non-PII PII machine attributes (such as OS platform/release, architecture, and an app-scoped installation UUID) using `HMAC-SHA256` / `SHA-256` on the client/server rather than collecting raw MAC addresses, serial numbers, or personal files.
* **Fingerprint drift tolerance**: OS upgrades or VM snapshots can alter attributes. Document clearly that hardware/system fingerprints are **probabilistic, not immutable**—support device replacement, seat transfer/deactivation, and configurable grace tolerances rather than locking customers out permanently on minor OS updates.
* **Device controls**: Enforce `max_devices` per license using database row locks (`SELECT ... FOR UPDATE`), record activation/deactivation history, and flag suspicious bursts (e.g., rapid activations across distinct regions/IPs) for review or alerts.

---

## 4. Python SDK Public API Contract (`universal_license_manager`)

* **Models & Enums**: `LicenseConfig`, `LicenseStatus`, `LicenseInfo`, `LicenseResult`.
* **Exceptions**: `LicenseError` (base), `LicenseExpiredError`, `LicenseInvalidError`, `ActivationError`, `NetworkError`, `SignatureVerificationError`.
* **Client Methods**:
* `LicenseClient(config: LicenseConfig)` (also supporting convenience kwargs `api_key`, `product_id`, etc., while never accepting a private signing key).
* `start_trial(customer_email: str | None = None, metadata: dict | None = None) -> LicenseResult`
* `activate(license_key: str, device_label: str | None = None) -> LicenseResult`
* `verify(force_online: bool = False, required_feature: str | None = None) -> LicenseResult`
* `get_license_info() -> LicenseInfo | None`
* `deactivate(device_id: str | None = None) -> LicenseResult`


* **Operational quality**: Full type annotations (`mypy` strict compatible), Google-style docstrings, `httpx` or `requests` with configurable `timeout`, exponential backoff + jitter retries on transient `5xx`/network errors, structured `logging` (`NullHandler` by default), and cross-platform cache storage.

---

## 5. Universal REST API (`/api/v1`)

All endpoints return consistent JSON envelopes, standardized error codes (`code`, `message`, `details`, `request_id`), rate-limit headers, pagination (`page`, `page_size`, `total`), filtering, and `Idempotency-Key` support on mutating operations (`activate`, `renew`, `revoke`, `start_trial`, license creation).

### Core Endpoint Groups

* **Auth**: `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `POST /api/v1/auth/refresh`
* **Products & Plans**: `POST /api/v1/products`, `GET /api/v1/products`, `GET /api/v1/products/{product_id}`, `PATCH /api/v1/products/{product_id}`, `DELETE /api/v1/products/{product_id}`, plus product plan routes under `/api/v1/products/{product_id}/plans`
* **Licenses**: `POST /api/v1/licenses`, `GET /api/v1/licenses`, `GET /api/v1/licenses/{license_id}`, `POST /api/v1/licenses/activate`, `POST /api/v1/licenses/verify`, `POST /api/v1/licenses/renew`, `POST /api/v1/licenses/revoke`, `POST /api/v1/licenses/deactivate`
* **Trials**: `POST /api/v1/trials/start`, `GET /api/v1/trials/status`
* **Devices**: `GET /api/v1/devices`, `POST /api/v1/devices/activate`, `POST /api/v1/devices/deactivate`
* **Developer & Admin**: `GET /api/v1/developer/dashboard`, `GET /api/v1/developer/analytics`, `GET /api/v1/developer/api-keys`, plus RBAC-protected `/api/v1/admin/*` routes for users, developers, audit logs, system settings, and webhooks.

---

## 6. Database Schema & Migrations (PostgreSQL + Alembic)

All schema changes live strictly in **Alembic** migrations—never `Base.metadata.create_all()` in production. Use UUID primary keys, `created_at` / `updated_at` timestamps, `deleted_at` soft-delete columns where appropriate, foreign keys with explicit `ondelete` rules, unique constraints on natural/business keys (`license_key_hash`, `(license_id, device_id)`, `(product_id, trial_fingerprint_hash)`), and composite indexes on lookup/filter columns.

| Domain | Core Tables | Key Relationships & Constraints |
| --- | --- | --- |
| **Identity & Access** | `users`, `roles`, `permissions`, `developer_profiles`, `refresh_tokens`, `api_keys` | Many-to-many `roles <-> permissions`; `users` 1:1 `developer_profiles`; `api_keys` scoped to developer/product with hashed secret & prefix |
| **Catalog & Plans** | `products`, `product_settings`, `license_plans` | `products` 1:1 `product_settings` (trial days, grace period, device defaults); `products` 1:N `license_plans` (30/90/180/365d, custom, lifetime) |
| **Entitlements & Devices** | `licenses`, `devices`, `license_activations`, `trials` | `licenses` 1:N `license_activations` referencing `devices`; `trials` tracks start/expiry, risk score, and conversion to `licenses` |
| **Commerce & Extensions** | `payments`, `webhook_events`, `notifications` | `payments` (extension point for payment gateways/subscriptions); `webhook_events` with delivery attempts & signature status; email/expiry notifications |
| **Governance & Ops** | `audit_logs`, `system_settings` | Immutable append-style `audit_logs` recording actor, role, action, target entity, IP, and before/after metadata; `system_settings` for global policy/config |

---

## 7. Security Controls, Threat Model & Extension Points

### Security Controls

* **Passwords & Tokens**: Argon2id (or bcrypt with strong cost) for passwords; short-lived access JWTs + rotating refresh tokens stored/revoked safely; API keys hashed at rest (`SHA-256` / HMAC) with one-time display on creation.
* **Signing & Transport**: Enforce HTTPS/TLS; sign license entitlements server-side with **Ed25519**; keep private keys in env/secret manager/KMS and distribute only the public verification key to SDKs.
* **Web & API Hardening**: Strict Pydantic validation, parameterized SQLAlchemy queries, XSS/CSRF protections, rate limiting + brute-force lockouts, replay protection (`nonce` / timestamp checks on sensitive requests), CORS allowlists, security headers (`CSP`, `X-Content-Type-Options`, `X-Frame-Options`, `Strict-Transport-Security`), and automated PostgreSQL backups (`pg_dump` / WAL archiving).

### Honest Security Limitations & Threat Model

Client-side license checks **cannot** stop a determined attacker who modifies binaries, patches Python bytecode/memory, hooks network calls, or spoofs local environments. Treat client SDK checks as **legitimate-user friction and compliance enforcement**, pair server-side API checks with high-value backend features whenever possible, and document threat mitigations clearly in `docs/security/threat-model.md`.

### Additional Features & Clean Extension Points

Include license renewal, transfer, device replacement, bulk generation, CSV/JSON import/export, feature entitlements, webhook & email notifications (trial/license expiry reminders), developer API analytics, suspicious activation alerts, multi-tenant isolation (`organization_id` / `developer_id` scoping), localization/i18n, data export, and automated backups. **Label payment gateway and external subscription billing adapters explicitly as extension points** until wired to a real gateway provider.

---

## 8. Web UI Structure (`frontend/`)

Build a responsive Next.js + TypeScript + Tailwind CSS app with dedicated navigation and full UX states (skeleton loaders, empty states, error banners/retries, confirmation modals, client + server form validation, toast notifications, search/filters, and mobile/desktop layouts):

* **Admin Portal**: Overview, Users, Developers, Products, Licenses, License Plans, Trial Management, Device Management, API Management, Analytics, Audit Logs, System Settings.
* **Developer Portal**: Overview, My Products, Create Product, License Plans, Generate License, License List, Activations, Devices, API Keys, API Documentation, Usage Analytics, Account Settings.
* **Customer Portal**: My Licenses, Activate License, Device Management, Subscription Details, Profile.

---

## 9. Monorepo Folder Structure

```text
universal-license-management/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   │       ├── endpoints/
│   │   │       └── router.py
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── security/
│   │   ├── database/
│   │   ├── workers/
│   │   └── main.py
│   ├── migrations/
│   ├── tests/
│   └── pyproject.toml
├── sdk/
│   └── python/
│       ├── src/
│       │   └── universal_license_manager/
│       ├── tests/
│       ├── docs/
│       ├── pyproject.toml
│       └── README.md
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── hooks/
│   │   ├── lib/
│   │   └── types/
│   ├── public/
│   ├── tests/
│   └── package.json
├── docs/
│   ├── architecture/
│   ├── api/
│   ├── sdk/
│   ├── installation/
│   ├── deployment/
│   ├── security/
│   └── user-guide/
├── scripts/
├── docker/
├── .github/
│   └── workflows/
├── docker-compose.yml
├── .env.example
├── .gitignore
├── LICENSE
├── CONTRIBUTING.md
├── SECURITY.md
└── README.md

```