# Admin / Superuser Setup & CLI Commands

This guide covers creating or promoting a Platform Owner (`owner` / admin) account and running the standard commands for development, installation, compilation, and testing.

---

## 1. Creating a Superuser / Platform Owner (`role="owner"`)

Because user creation/registration flows in FastAPI + SQLAlchemy projects can be exposed via an initial bootstrap endpoint, CLI script, or database seed, use whichever method matches your app's auth/user initialization:

### Option A: One-Off Python CLI Bootstrap Script (Recommended)
Run a short one-liner or script against your SQLAlchemy session and password hashing helper so the user has `role="owner"` and `is_active=True`:

```bash
python -c "
from app.database import SessionLocal
from app.models import User

db = SessionLocal()
try:
    email = 'owner@example.com'
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        existing.role = 'owner'
        existing.is_active = True
        db.commit()
        print('Updated existing user to owner:', email)
    else:
        print('No user found with email:', email, '- register first or create via your user creation helper.')
finally:
    db.close()
"
```

*(If your project defines a password-hashing utility such as `hash_password(...)` in `app/auth` or `app/security`, import it and pass `hashed_password=hash_password("StrongPass@123")` when instantiating `User(...)`.)*

### Option B: Via Owner Dashboard / Auth Endpoints
1. Sign in with an existing `owner` account at `/login` (or `POST /auth/login` / `POST /auth/login-form`).
2. Navigate to `/dashboard/owner` to manage users (`GET /api/v1/owner/users`), register managed accounts (`POST /api/v1/owner/users/register`), verify KYC (`POST /api/v1/owner/users/{user_id}/verify`), and renew the owner platform license (`POST /api/v1/owner/license/renew`).

---

## 2. Essential Commands to Run

### Environment & SDK Installation
```bash
# Activate virtual environment (Windows CMD)
env\Scripts\activate.bat

# Activate virtual environment (macOS / Linux)
source env/bin/activate

# Install backend dependencies
pip install -r requirements.txt

# Install python_license_sdk without build isolation or extra dependencies
pip install --no-build-isolation --no-deps sdk/python_license_sdk
```

### Bytecode Compilation & Verification
```bash
# Compile all Python files across app, SDK, and tests
python -m compileall app sdk/python_license_sdk tests

# Compile specific modified files explicitly
python -m py_compile app/rate_limiter.py app/routers/auth_router.py app/routers/license_api.py app/services/owner_service.py app/services/license_service.py sdk/python_license_sdk/python_license_sdk/__init__.py sdk/python_license_sdk/python_license_sdk/client.py sdk/python_license_sdk/python_license_sdk/offline_cache.py sdk/python_license_sdk/python_license_sdk/verifier.py tests/test_offline_cache.py tests/test_device_revocation.py
```

### Running Tests (`pytest`)
```bash
# Run full test suite with verbose output
pytest -v

# Run offline SDK cache tests only
pytest -v tests/test_offline_cache.py

# Run device revocation tests only
pytest -v tests/test_device_revocation.py
```

### Running the Web & API Server
```bash
# Start FastAPI server with Uvicorn (adjust module path if your entrypoint is app.main:app)
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```