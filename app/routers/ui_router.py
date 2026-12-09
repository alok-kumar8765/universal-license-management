from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.config import BASE_DIR
from app.database import get_db
from app.models import ApiKey, AuditLog, LicenseKey, User
from app.security import get_optional_current_user

router = APIRouter(tags=["UI"])
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


def _default_route_for_role(role: str) -> str:
    if role == "owner":
        return "/dashboard/owner"
    if role == "developer":
        return "/dashboard/developer"
    return "/portal/client"


@router.get("/", response_class=HTMLResponse)
def root(user: Optional[User] = Depends(get_optional_current_user)):
    if not user:
        return RedirectResponse(url="/login")
    return RedirectResponse(url=_default_route_for_role(user.role))


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: Optional[str] = None):
    return templates.TemplateResponse("login.html", {"request": request, "error": error, "user": None})


@router.get("/profile", response_class=HTMLResponse)
def profile_page(
    request: Request,
    user: Optional[User] = Depends(get_optional_current_user),
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse("profile.html", {"request": request, "user": user})


@router.get("/dashboard/owner", response_class=HTMLResponse)
def owner_dashboard_page(
    request: Request,
    user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    if user.role != "owner":
        return RedirectResponse(url=_default_route_for_role(user.role), status_code=status.HTTP_303_SEE_OTHER)

    user_count = db.scalar(select(func.count(User.id))) or 0
    api_key_count = db.scalar(select(func.count(ApiKey.id))) or 0
    recent_logs = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(15)).all()
    return templates.TemplateResponse(
        "owner_dashboard.html",
        {
            "request": request,
            "user": user,
            "user_count": user_count,
            "api_key_count": api_key_count,
            "recent_logs": recent_logs,
        },
    )


@router.get("/dashboard/developer", response_class=HTMLResponse)
def dev_dashboard_page(
    request: Request,
    user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    if user.role not in ("developer", "owner"):
        return RedirectResponse(url="/portal/client", status_code=status.HTTP_303_SEE_OTHER)

    keys = db.scalars(select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.id.desc())).all()
    return templates.TemplateResponse("dev_dashboard.html", {"request": request, "user": user, "api_keys": keys})


@router.get("/portal/client", response_class=HTMLResponse)
def client_portal_page(
    request: Request,
    user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    licenses = []
    if user:
        licenses = db.scalars(
            select(LicenseKey).where(LicenseKey.client_email == user.email).order_by(LicenseKey.id.desc())
        ).all()
    return templates.TemplateResponse(
        "client_portal.html",
        {"request": request, "user": user, "licenses": licenses},
    )