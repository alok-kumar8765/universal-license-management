from __future__ import annotations

import json
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import LicenseKey, User
from app.security import get_current_user, require_roles
from app.services.analytics_service import generate_analytics_bar_chart, get_license_analytics
from app.services.io_service import (
    export_licenses_csv,
    export_licenses_json,
    import_licenses_from_rows,
    parse_csv_rows,
)

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics & Data I/O"])


def _scoped_developer_id(user: User) -> Optional[int]:
    return None if user.role == "owner" else user.id


@router.get("/summary")
def analytics_summary(
    region: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    plan_days: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    expiring_within_days: int = Query(default=7, ge=1, le=90),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_license_analytics(
        db=db,
        developer_id=_scoped_developer_id(user),
        region=region,
        status=status_filter,
        plan_days=plan_days,
        search=search,
        expiring_within_days=expiring_within_days,
    )


@router.get("/chart.png")
def analytics_chart_png(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    summary = get_license_analytics(db=db, developer_id=_scoped_developer_id(user))
    img_path = generate_analytics_bar_chart(
        region_distribution=summary["region_distribution"],
        plan_distribution=summary["plan_distribution"],
    )
    return Response(content=img_path.read_bytes(), media_type="image/png")


@router.get("/export")
def export_licenses(
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(LicenseKey).order_by(LicenseKey.id.desc())
    if user.role != "owner":
        stmt = stmt.where(LicenseKey.developer_id == user.id)
    rows = list(db.scalars(stmt).all())

    if format == "json":
        return PlainTextResponse(
            content=export_licenses_json(rows),
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=licenses_export.json"},
        )
    return PlainTextResponse(
        content=export_licenses_csv(rows),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=licenses_export.csv"},
    )


@router.post("/import")
async def import_licenses(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(require_roles("developer", "owner")),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    text_data = raw_bytes.decode("utf-8-sig")
    filename = (file.filename or "").lower()

    if filename.endswith(".json") or text_data.lstrip().startswith("{") or text_data.lstrip().startswith("["):
        parsed = json.loads(text_data)
        rows = parsed.get("licenses", []) if isinstance(parsed, dict) else parsed
        if not isinstance(rows, list):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON license list")
    else:
        rows = parse_csv_rows(text_data)

    ip = request.client.host if request.client else "unknown"
    return import_licenses_from_rows(db=db, developer=user, rows=rows, ip_address=ip)