from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from app.config import BASE_DIR, settings
from app.database import Base, SessionLocal, engine
from app.models import User
from app.routers import analytics_api, auth_router, license_api, owner_api, ui_router
from app.security import hash_password
from app.services.owner_service import ensure_owner_platform_license


def ensure_schema_and_seed() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        defaults = [
            (settings.DEFAULT_OWNER_EMAIL, settings.DEFAULT_OWNER_PASSWORD, "Platform Owner", "owner", "IN-UP"),
            (settings.DEFAULT_DEV_EMAIL, settings.DEFAULT_DEV_PASSWORD, "Sample Developer", "developer", "IN-MH"),
        ]
        for email, password, full_name, role, region in defaults:
            clean_email = email.lower().strip()
            existing = db.scalar(select(User).where(User.email == clean_email))
            if not existing:
                db.add(
                    User(
                        email=clean_email,
                        full_name=full_name,
                        password_hash=hash_password(password),
                        role=role,
                        region=region,
                        is_active=True,
                    )
                )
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
app.include_router(license_api.router)
app.include_router(analytics_api.router)
app.include_router(owner_api.router)


@app.get("/health")
def health():
    return {"status": "ok", "phase": 4, "app": settings.APP_NAME}