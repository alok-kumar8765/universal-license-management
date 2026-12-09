from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
import httpx

from python_license_sdk.offline_cache import OfflineLicenseCache
from python_license_sdk.verifier import (
    LicenseLockedError,
    LicenseState,
    get_machine_fingerprint,
    verify_hmac_signature,
)


class LicenseClient:
    """Drop-in enforcement client for developer scripts/apps using
    7/30/90/180/365-day licenses with optional signed offline grace caching.
    """

    def __init__(
        self,
        base_url: str,
        product_slug: str,
        license_key: str,
        signing_secret: Optional[str] = None,
        machine_id: Optional[str] = None,
        timeout: float = 10.0,
        cache_path: Optional[Path] = None,
        grace_hours: int = 72,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.product_slug = product_slug.strip()
        self.license_key = license_key.strip().upper()
        self.signing_secret = signing_secret
        self.machine_id = machine_id or get_machine_fingerprint()
        self.timeout = timeout
        self.cache: Optional[OfflineLicenseCache] = (
            OfflineLicenseCache(
                cache_path=cache_path,
                signing_secret=signing_secret,
                grace_hours=grace_hours,
            )
            if cache_path and signing_secret
            else None
        )

    def _state_from_dict(self, data: dict[str, Any]) -> LicenseState:
        return LicenseState(
            valid=bool(data.get("valid", False)),
            locked=bool(data.get("locked", True)),
            reason=str(data.get("reason", "unknown")),
            status=str(data.get("status", "unknown")),
            plan_days=int(data.get("plan_days", 0)),
            days_remaining=int(data.get("days_remaining", 0)),
            expires_at=str(data.get("expires_at", "")),
        )

    def enforce(self, hostname: Optional[str] = None) -> LicenseState:
        payload = {
            "license_key": self.license_key,
            "product_slug": self.product_slug,
            "machine_id": self.machine_id,
            "hostname": hostname or "python-client",
            "client_timestamp": datetime.now(timezone.utc).isoformat(),
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.base_url}/api/v1/licenses/verify",
                    json=payload,
                )
                resp.raise_for_status()
                data: dict[str, Any] = resp.json()
        except httpx.HTTPError as exc:
            if self.cache is not None:
                cached = self.cache.load_valid_grace(
                    license_key=self.license_key,
                    product_slug=self.product_slug,
                    machine_id=self.machine_id,
                )
                if cached is not None:
                    return self._state_from_dict(cached)
            raise LicenseLockedError(
                f"License server unreachable and no valid offline grace cache available ({exc})."
            ) from exc

        if self.signing_secret and data.get("signature"):
            ok_sig = verify_hmac_signature(
                signing_secret=self.signing_secret,
                license_key=self.license_key,
                product_slug=self.product_slug,
                plan_days=int(data.get("plan_days", 0)),
                expires_at_iso=str(data.get("expires_at", "")),
                signature=str(data.get("signature", "")),
            )
            if not ok_sig:
                if self.cache is not None:
                    self.cache.clear_cache()
                raise LicenseLockedError(
                    "License signature verification failed; software locked."
                )

        if not data.get("valid") or data.get("locked"):
            if self.cache is not None:
                self.cache.clear_cache()
            raise LicenseLockedError(
                f"Software locked ({data.get('reason', 'invalid_license')})."
            )

        if self.cache is not None and data.get("expires_at"):
            self.cache.write_cache(
                license_key=self.license_key,
                product_slug=self.product_slug,
                machine_id=self.machine_id,
                expires_at=str(data["expires_at"]),
                plan_days=int(data.get("plan_days", 0)),
            )

        return self._state_from_dict(data)