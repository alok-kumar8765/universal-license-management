# Security Policy & Threat Model

## Reporting Vulnerabilities
Report security issues privately to the maintainers before public disclosure. Include reproduction steps, affected components, and impact assessment.

## Key Security Controls
- **Passwords**: Hashed with Argon2id (via `pwdlib`/`argon2-cffi` or bcrypt fallback) with unique per-user salts.
- **Authentication & RBAC**: Short-lived JWT access tokens paired with rotating, revocable refresh tokens and explicit role/permission enforcement across Admin, Developer, and Customer scopes.
- **Ed25519 Entitlement Signatures**: License activation and verification issue canonical JSON claims signed with an Ed25519 private key held strictly server-side. SDKs verify using the corresponding Ed25519 public key.
- **API Keys & Device Fingerprints**: Public/secret API keys are hashed with a server pepper before storage; device identifiers use non-PII salted hashes rather than raw hardware serials.
- **Transport, Headers & Database**: Enforce HTTPS in production, strict CORS allowlists, security headers, Pydantic input validation, SQLAlchemy parameterized queries, rate limiting, and audit logs.

## Security Limitations
Client-side license checks run in untrusted environments. A determined attacker with local access may attempt to patch binaries, intercept network traffic, or manipulate local clocks. Mitigate this by keeping sensitive business logic on your backend, using short-lived online re-checks where appropriate, setting sensible offline grace windows, and monitoring anomalous activation patterns.