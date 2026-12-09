from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from app.config import BASE_DIR, settings
from app.database import Base, SessionLocal, engine
from app.models import User
from app.routers import analytics_api, auth_router, client_router, license_api, owner_api, ui_router
from app.security import hash_password
from app.services.owner_service import ensure_owner_platform_license


def _migrate_table_columns(conn, table_name: str, expected_cols: dict[str, str]) -> None:
    cols_info = conn.execute(text(f"PRAGMA table_info({table_name});")).fetchall()
    existing_cols = {row[1] for row in cols_info}
    for col_name, col_def in expected_cols.items():
        if col_name not in existing_cols:
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def};"))


def _migrate_sqlite_columns() -> None:
    if not settings.DATABASE_URL.startswith("sqlite"):
        return

    expected_user_cols: dict[str, str] = {
        "username": "VARCHAR(80)",
        "phone": "VARCHAR(32) NOT NULL DEFAULT ''",
        "address": "TEXT NOT NULL DEFAULT ''",
        "location": "VARCHAR(120) NOT NULL DEFAULT 'IN-UP'",
        "created_by_user_id": "INTEGER",
        "camera_photo_mime": "VARCHAR(64) NOT NULL DEFAULT 'image/jpeg'",
        "camera_photo_b64": "TEXT NOT NULL DEFAULT ''",
        "profile_photo_mime": "VARCHAR(64) NOT NULL DEFAULT 'image/jpeg'",
        "profile_photo_b64": "TEXT NOT NULL DEFAULT ''",
        "gov_id_type": "VARCHAR(64) NOT NULL DEFAULT 'Passport'",
        "gov_id_number": "VARCHAR(100) NOT NULL DEFAULT ''",
        "gov_id_filename": "VARCHAR(255) NOT NULL DEFAULT ''",
        "gov_id_mime": "VARCHAR(100) NOT NULL DEFAULT ''",
        "gov_id_b64": "TEXT NOT NULL DEFAULT ''",
        "gov_id_1_type": "VARCHAR(64) NOT NULL DEFAULT 'Passport'",
        "gov_id_1_number": "VARCHAR(100) NOT NULL DEFAULT ''",
        "gov_id_1_filename": "VARCHAR(255) NOT NULL DEFAULT ''",
        "gov_id_1_mime": "VARCHAR(100) NOT NULL DEFAULT ''",
        "gov_id_1_b64": "TEXT NOT NULL DEFAULT ''",
        "gov_id_2_type": "VARCHAR(64) NOT NULL DEFAULT ''",
        "gov_id_2_number": "VARCHAR(100) NOT NULL DEFAULT ''",
        "gov_id_2_filename": "VARCHAR(255) NOT NULL DEFAULT ''",
        "gov_id_2_mime": "VARCHAR(100) NOT NULL DEFAULT ''",
        "gov_id_2_b64": "TEXT NOT NULL DEFAULT ''",
        "verification_status": "VARCHAR(32) NOT NULL DEFAULT 'pending_review'",
        "fraud_flag_reason": "VARCHAR(255) NOT NULL DEFAULT ''",
    }

    expected_license_cols: dict[str, str] = {
        "client_name": "VARCHAR(120) NOT NULL DEFAULT ''",
        "developer_id": "INTEGER",
        "issued_by_user_id": "INTEGER",
        "last_verified_at": "DATETIME",
        "created_at": "DATETIME",
    }

    expected_device_cols: dict[str, str] = {
        "hostname": "VARCHAR(120) NOT NULL DEFAULT 'unknown'",
        "is_active": "BOOLEAN NOT NULL DEFAULT 1",
        "activated_at": "DATETIME",
        "last_seen_at": "DATETIME",
    }

    with engine.begin() as conn:
        _migrate_table_columns(conn, "users", expected_user_cols)
        conn.execute(
            text(
                "UPDATE users SET username = 'user_' || id "
                "WHERE username IS NULL OR TRIM(username) = ''"
            )
        )

        _migrate_table_columns(conn, "license_keys", expected_license_cols)
        conn.execute(
            text(
                "UPDATE license_keys SET created_at = COALESCE(issued_at, CURRENT_TIMESTAMP) "
                "WHERE created_at IS NULL"
            )
        )

        _migrate_table_columns(conn, "device_activations", expected_device_cols)
        conn.execute(
            text(
                "UPDATE device_activations SET activated_at = COALESCE(last_seen_at, CURRENT_TIMESTAMP) "
                "WHERE activated_at IS NULL"
            )
        )
        conn.execute(
            text(
                "UPDATE device_activations SET last_seen_at = COALESCE(activated_at, CURRENT_TIMESTAMP) "
                "WHERE last_seen_at IS NULL"
            )
        )


def ensure_schema_and_seed() -> None:
    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()
    with SessionLocal() as db:
        defaults = [
            (
                "platform_owner",
                settings.DEFAULT_OWNER_EMAIL,
                settings.DEFAULT_OWNER_PASSWORD,
                "Platform Owner",
                "owner",
                "IN-UP",
                "Lucknow, Uttar Pradesh, India",
            ),
            (
                "sample_developer",
                settings.DEFAULT_DEV_EMAIL,
                settings.DEFAULT_DEV_PASSWORD,
                "Sample Developer",
                "developer",
                "IN-MH",
                "Mumbai, Maharashtra, India",
            ),
        ]
        for username, email, password, full_name, role, region, location in defaults:
            clean_email = email.lower().strip()
            existing = db.scalar(select(User).where(User.email == clean_email))
            if not existing:
                db.add(
                    User(
                        username=username,
                        email=clean_email,
                        full_name=full_name,
                        password_hash=hash_password(password),
                        role=role,
                        region=region,
                        location=location,
                        verification_status="verified",
                        is_active=True,
                    )
                )
            elif not existing.username:
                existing.username = username
        db.commit()
        ensure_owner_platform_license(db)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_schema_and_seed()
    yield


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")

app.include_router(ui_router.router)
app.include_router(auth_router.router)
app.include_router(client_router.router)
app.include_router(license_api.router)
app.include_router(analytics_api.router)
app.include_router(owner_api.router)


@app.get("/health")
def health():
    return {"status": "ok", "phase": 4, "app": settings.APP_NAME}