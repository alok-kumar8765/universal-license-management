# Universal License Management System (ULMS)

ULMS is a production-oriented software licensing platform providing centralized license issuance, trial management with anti-abuse controls, transactional device seat enforcement, Ed25519 cryptographic entitlement signing, offline grace-period verification, a publishable Python SDK (`universal_license_manager`), a versioned REST API (`/api/v1`), and role-separated Admin, Developer, and Customer web dashboards.

## Architecture Overview

- **Backend (`backend/`)**: FastAPI, SQLAlchemy 2.x, Pydantic v2, Alembic, PostgreSQL, Ed25519 token signing, RBAC, audit logging, and background workers.
- **Python SDK (`sdk/python/`)**: `universal_license_manager` (`PEP 517`/`PEP 518` compliant) supporting trial starts, license activation, online/offline verification, device deactivation, structured logging, retries, and typed exceptions.
- **Frontend (`frontend/`)**: Next.js App Router, TypeScript, and Tailwind CSS with dedicated Admin, Developer, and Customer portals.
- **Multi-Language Integration (`docs/`)**: REST + OpenAPI 3.1 guides so applications in Python, Node.js/Next.js, PHP/Laravel, Java, C#/.NET, Go, or Ruby can integrate cleanly.

## Security & Operational Realities

- **No client-side silver bullet**: Client SDKs and local checks cannot prevent determined reverse engineering, memory patching, or binary modification. Pair SDK enforcement with server-side API validation for high-value features.
- **Offline grace limits**: Offline verification relies on cached Ed25519-signed entitlements and grace windows; immediate remote revocation requires network re-validation.
- **Payment gateway extension point**: Payment and subscription billing hooks are structured as clean extension points until external payment gateway credentials are configured.