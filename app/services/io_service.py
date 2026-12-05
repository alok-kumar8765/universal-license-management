from __future__ import annotations

import csv
import io
import json
from sqlalchemy.orm import Session
from app.models import LicenseKey, User
from app.schemas import LicenseGenerateRequest
from app.services.license_service import VALID_PLANS, generate_license

CSV_COLUMNS = [
    "id",
    "product_slug",
    "license_key",
    "plan_days",
    "is_trial",
    "client_email",
    "region",
    "max_devices",
    "status",
    "expires_at",
]


def _sanitize_csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def export_licenses_csv(licenses: list[LicenseKey]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_COLUMNS)
    for r in licenses:
        writer.writerow(
            [
                _sanitize_csv_cell(r.id),
                _sanitize_csv_cell(r.product_slug),
                _sanitize_csv_cell(r.license_key),
                _sanitize_csv_cell(r.plan_days),
                _sanitize_csv_cell(r.is_trial),
                _sanitize_csv_cell(r.client_email),
                _sanitize_csv_cell(r.region),
                _sanitize_csv_cell(r.max_devices),
                _sanitize_csv_cell(r.status),
                _sanitize_csv_cell(r.expires_at.isoformat()),
            ]
        )
    return buf.getvalue()


def export_licenses_json(licenses: list[LicenseKey]) -> str:
    payload = [
        {
            "id": r.id,
            "product_slug": r.product_slug,
            "license_key": r.license_key,
            "plan_days": r.plan_days,
            "is_trial": r.is_trial,
            "client_email": r.client_email,
            "region": r.region,
            "max_devices": r.max_devices,
            "status": r.status,
            "expires_at": r.expires_at.isoformat(),
        }
        for r in licenses
    ]
    return json.dumps({"count": len(payload), "licenses": payload}, indent=2)


def import_licenses_from_rows(db: Session, developer: User, rows: list[dict], ip_address: str = "unknown") -> dict:
    created = 0
    errors: list[dict] = []

    for idx, row in enumerate(rows, start=1):
        try:
            plan_days_int = int(row.get("plan_days", 30))
            if plan_days_int not in VALID_PLANS:
                raise ValueError("plan_days must be one of 7, 30, 90, 180, 365")

            raw_trial = row.get("is_trial", plan_days_int == 7)
            if isinstance(raw_trial, str):
                is_trial_bool = raw_trial.strip().lower() in ("true", "1", "yes")
            else:
                is_trial_bool = bool(raw_trial)

            req = LicenseGenerateRequest(
                product_slug=str(row["product_slug"]).strip(),
                plan_days=plan_days_int,  # type: ignore[arg-type]
                client_email=str(row["client_email"]).strip(),
                region=str(row.get("region") or "IN-UP").strip().upper(),
                max_devices=int(row.get("max_devices") or 1),
                is_trial=is_trial_bool,
            )
            generate_license(db=db, developer=developer, payload=req, ip_address=ip_address)
            created += 1
        except Exception as exc:
            errors.append({"row": idx, "error": str(exc)})

    return {"imported": created, "failed": len(errors), "errors": errors}


def parse_csv_rows(csv_text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(csv_text))
    return [dict(r) for r in reader]