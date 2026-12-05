from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import settings
from app.models import LicenseKey, User


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_license_analytics(
    db: Session,
    developer_id: Optional[int] = None,
    region: Optional[str] = None,
    status: Optional[str] = None,
    plan_days: Optional[int] = None,
    search: Optional[str] = None,
    expiring_within_days: int = 7,
) -> dict:
    now = _now_utc()
    stmt = select(LicenseKey).order_by(LicenseKey.id.desc())
    if developer_id is not None:
        stmt = stmt.where(LicenseKey.developer_id == developer_id)
    if region and region.strip().upper() != "ALL":
        stmt = stmt.where(LicenseKey.region == region.strip().upper())
    if status and status.strip().lower() != "all":
        stmt = stmt.where(LicenseKey.status == status.strip().lower())
    if plan_days is not None:
        stmt = stmt.where(LicenseKey.plan_days == plan_days)

    rows = list(db.scalars(stmt).all())

    if search and search.strip():
        q = search.strip().lower()
        rows = [
            r
            for r in rows
            if q in r.license_key.lower()
            or q in r.client_email.lower()
            or q in r.product_slug.lower()
            or q in r.region.lower()
        ]

    region_counts: Counter[str] = Counter()
    plan_counts: Counter[str] = Counter()
    new_keys_count = 0
    expiring_soon_list: list[dict] = []

    for r in rows:
        region_counts[r.region] += 1
        plan_counts[f"{r.plan_days}d"] += 1
        created = _ensure_aware(r.created_at)
        expires = _ensure_aware(r.expires_at)

        if (now - created) <= timedelta(days=7):
            new_keys_count += 1

        if now < expires <= (now + timedelta(days=expiring_within_days)) and r.status == "active":
            expiring_soon_list.append(
                {
                    "id": r.id,
                    "license_key": r.license_key,
                    "client_email": r.client_email,
                    "product_slug": r.product_slug,
                    "region": r.region,
                    "plan_days": r.plan_days,
                    "expires_at": expires.isoformat(),
                    "days_left": max(1, int((expires - now).total_seconds() // 86400)),
                }
            )

    total_users = len(list(db.scalars(select(User)).all()))

    items = [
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
            "expires_at": _ensure_aware(r.expires_at).isoformat(),
            "created_at": _ensure_aware(r.created_at).isoformat(),
        }
        for r in rows
    ]

    return {
        "total_licenses": len(rows),
        "total_users": total_users,
        "new_keys_7d": new_keys_count,
        "expiring_soon_count": len(expiring_soon_list),
        "expiring_soon": expiring_soon_list,
        "region_distribution": dict(region_counts),
        "plan_distribution": dict(plan_counts),
        "licenses": items,
    }


def generate_analytics_bar_chart(
    region_distribution: dict, plan_distribution: dict, filename: str = "licenses_bar_chart.png"
) -> Path:
    out_path = Path(settings.EXPORT_DIR) / filename
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))

    regions = list(region_distribution.keys()) or ["None"]
    r_vals = [region_distribution.get(k, 0) for k in regions]
    axes[0].bar(regions, r_vals)
    axes[0].set_title("Users / Keys by Region")
    axes[0].set_xlabel("Region")
    axes[0].set_ylabel("Count")

    plans = list(plan_distribution.keys()) or ["7d", "30d", "90d", "180d", "365d"]
    p_vals = [plan_distribution.get(k, 0) for k in plans]
    axes[1].bar(plans, p_vals)
    axes[1].set_title("Licenses by Duration Plan")
    axes[1].set_xlabel("Plan")
    axes[1].set_ylabel("Count")

    plt.tight_layout()
    plt.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path