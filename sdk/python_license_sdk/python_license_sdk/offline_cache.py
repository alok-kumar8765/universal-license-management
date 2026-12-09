from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
from typing import Any, Optional


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_iso(value: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class OfflineLicenseCache:
    """HMAC-signed local grace cache for offline license verification."""

    def __init__(self, cache_path: Path, signing_secret: str, grace_hours: int = 72) -> None:
        self.cache_path = Path(cache_path)
        self.signing_secret = signing_secret.encode("utf-8")
        self.grace_hours = max(1, int(grace_hours))

    def _sign(self, payload_obj: dict[str, Any]) -> str:
        canonical = json.dumps(payload_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hmac.new(self.signing_secret, canonical, hashlib.sha256).hexdigest()

    def write_cache(
        self,
        license_key: str,
        product_slug: str,
        machine_id: str,
        expires_at: str,
        plan_days: int,
    ) -> Optional[Path]:
        exp_dt = _parse_iso(expires_at)
        if exp_dt is None:
            return None

        now = _utc_now()
        grace_end = min(now + timedelta(hours=self.grace_hours), exp_dt)

        data: dict[str, Any] = {
            "license_key": license_key.strip().upper(),
            "product_slug": product_slug.strip(),
            "machine_id": machine_id.strip(),
            "plan_days": int(plan_days),
            "cached_at": now.isoformat(),
            "expires_at": exp_dt.isoformat(),
            "grace_until": grace_end.isoformat(),
        }
        data["hmac_sha256"] = self._sign({k: v for k, v in data.items() if k != "hmac_sha256"})

        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return self.cache_path

    def load_valid_grace(
        self, license_key: str, product_slug: str, machine_id: str
    ) -> Optional[dict[str, Any]]:
        """Return cached grace state if signature, machine ID, license expiry, and grace window are valid."""
        if not self.cache_path.exists():
            return None

        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except Exception:
            return None

        if not isinstance(raw, dict):
            return None

        provided_sig = str(raw.get("hmac_sha256") or "")
        body = {k: v for k, v in raw.items() if k != "hmac_sha256"}
        expected_sig = self._sign(body)
        if not provided_sig or not hmac.compare_digest(provided_sig, expected_sig):
            return None

        if (
            str(raw.get("license_key") or "").strip().upper() != license_key.strip().upper()
            or str(raw.get("product_slug") or "").strip() != product_slug.strip()
            or str(raw.get("machine_id") or "").strip() != machine_id.strip()
        ):
            return None

        exp_dt = _parse_iso(str(raw.get("expires_at") or ""))
        grace_dt = _parse_iso(str(raw.get("grace_until") or ""))
        if exp_dt is None or grace_dt is None:
            return None

        now = _utc_now()
        if now >= exp_dt or now >= grace_dt:
            return None

        days_remaining = max(0, int((exp_dt - now).total_seconds() // 86400))
        return {
            "valid": True,
            "locked": False,
            "reason": "offline_grace_cache",
            "status": "grace",
            "plan_days": int(raw.get("plan_days") or 0),
            "days_remaining": days_remaining,
            "expires_at": exp_dt.isoformat(),
            "grace_until": grace_dt.isoformat(),
        }

    def clear_cache(self) -> None:
        if self.cache_path.exists():
            self.cache_path.unlink()