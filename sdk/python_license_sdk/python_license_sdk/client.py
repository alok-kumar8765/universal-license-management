
from datetime import datetime, timezone
from typing import Optional

import httpx

from python_license_sdk.verifier import (
    LicenseLockedError,
    LicenseState,
    get_machine_fingerprint,
    verify_hmac_signature,
)


class LicenseClient:
    """Drop-in enforcement client for developer scripts/apps using
    7/30/90/180/365-day licenses.
    """

    def __init__(
        self,
        base_url: str,
        product_slug: str,
        license_key: str,
        signing_secret: Optional[str] = None,
        machine_id: Optional[str] = None,
        timeout: float = 10.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.product_slug = product_slug
        self.license_key = license_key.strip().upper()
        self.signing_secret = signing_secret
        self.machine_id = machine_id or get_machine_fingerprint()
        self.timeout = timeout

    def enforce(self, hostname: Optional[str] = None) -> LicenseState:
        payload = {
            "license_key": self.license_key,
            "product_slug": self.product_slug,
            "machine_id": self.machine_id,
            "hostname": hostname or "python-client",
            "client_timestamp": datetime.now(timezone.utc).isoformat(),
        }

        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/api/v1/licenses/verify",
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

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
                raise LicenseLockedError(
                    "License signature verification failed; software locked."
                )

        if not data.get("valid") or data.get("locked"):
            raise LicenseLockedError(
                f"Software locked ({data.get('reason', 'invalid_license')})."
            )

        return LicenseState(
            valid=bool(data["valid"]),
            locked=bool(data["locked"]),
            reason=str(data["reason"]),
            status=str(data["status"]),
            plan_days=int(data["plan_days"]),
            days_remaining=int(data["days_remaining"]),
            expires_at=str(data["expires_at"]),
        )
