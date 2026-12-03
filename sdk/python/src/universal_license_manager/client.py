import hashlib
import json
import logging
import platform
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Union

import httpx

from universal_license_manager.exceptions import (
    ActivationError,
    LicenseError,
    LicenseExpiredError,
    LicenseInvalidError,
    NetworkError,
)
from universal_license_manager.models import (
    LicenseConfig,
    LicenseInfo,
    LicenseResult,
    LicenseStatus,
)
from universal_license_manager.verifier import verify_signed_entitlement

logger = logging.getLogger("universal_license_manager")
if not logger.handlers:
    logger.addHandler(logging.NullHandler())


def default_device_fingerprint() -> str:
    """Compute a privacy-conscious non-PII device digest from platform/node attributes."""

    raw = f"{platform.system()}|{platform.release()}|{platform.machine()}|{platform.node()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class LicenseClient:
    """Client SDK for interacting with the ULMS backend and verifying signed entitlements."""

    def __init__(
        self,
        config: Optional[LicenseConfig] = None,
        *,
        api_key: Optional[str] = None,
        product_id: Optional[str] = None,
        base_url: str = "http://localhost:8000/api/v1",
        public_key_pem: Optional[str] = None,
        device_fingerprint: Optional[str] = None,
    ) -> None:
        if config is None:
            if not api_key or not product_id:
                raise ValueError("Provide either `config` or both `api_key` and `product_id`")
            config = LicenseConfig(
                api_key=api_key,
                product_id=product_id,
                base_url=base_url,
                public_key_pem=public_key_pem,
                device_fingerprint=device_fingerprint,
            )

        self.config = config
        self.device_fingerprint = config.device_fingerprint or default_device_fingerprint()
        self._cache_path = config.cache_file or (
            Path.home() / ".ulms" / f"entitlement_{config.product_id}.json"
        )
        self._current_key: Optional[str] = None
        self._current_info: Optional[LicenseInfo] = None

    def _headers(self) -> Dict[str, str]:
        return {
            "X-API-Key": self.config.api_key,
            "X-Request-ID": str(uuid.uuid4()),
            "Content-Type": "application/json",
        }

    def _post_with_retry(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.config.base_url.rstrip('/')}/{path.lstrip('/')}"
        attempts = max(1, self.config.max_retries + 1)
        last_exc: Optional[Exception] = None

        for attempt in range(attempts):
            try:
                with httpx.Client(timeout=self.config.timeout_seconds) as http:
                    resp = http.post(url, json=payload, headers=self._headers())
                if resp.status_code >= 500 and attempt < attempts - 1:
                    time.sleep(self.config.retry_backoff_seconds * (2**attempt))
                    continue
                data = resp.json() if resp.content else {}
                if resp.status_code >= 400:
                    err = data.get("error", {}) if isinstance(data, dict) else {}
                    msg = err.get("message", f"HTTP {resp.status_code}")
                    code = err.get("code", "API_ERROR")
                    if code == "LICENSE_EXPIRED":
                        raise LicenseExpiredError(msg, details=err.get("details"))
                    if code in ("LICENSE_REVOKED", "LICENSE_SUSPENDED", "LICENSE_VALIDATION_FAILED"):
                        raise LicenseInvalidError(msg, code=code, details=err.get("details"))
                    raise ActivationError(msg, code=code, details=err.get("details"))
                return data if isinstance(data, dict) else {}
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                logger.warning("Transient network error on attempt %d: %s", attempt + 1, exc)
                if attempt < attempts - 1:
                    time.sleep(self.config.retry_backoff_seconds * (2**attempt))

        raise NetworkError(f"Unable to reach ULMS server: {last_exc}") from last_exc

    def _save_cache(self, envelope: Dict[str, Any], license_key: Optional[str]) -> None:
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            record = {
                "envelope": envelope,
                "license_key": license_key,
                "cached_at": datetime.now(timezone.utc).isoformat(),
            }
            self._cache_path.write_text(json.dumps(record), encoding="utf-8")
        except OSError as exc:
            logger.debug("Could not persist entitlement cache: %s", exc)

    def _load_cache(self) -> Optional[Dict[str, Any]]:
        if not self._cache_path.exists():
            return None
        try:
            data = json.loads(self._cache_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, json.JSONDecodeError):
            return None

    def start_trial(
        self,
        customer_email: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> LicenseResult:
        """Start a free trial for the configured product and device."""

        _ = metadata
        body: Dict[str, Any] = {
            "product_id": self.config.product_id,
            "device_fingerprint": self.device_fingerprint,
        }
        if customer_email:
            body["customer_email"] = customer_email

        data = self._post_with_retry("/trials/start", body)
        license_key = data.get("license_key")
        envelope = data.get("entitlement")

        info: Optional[LicenseInfo] = None
        if isinstance(envelope, dict) and self.config.public_key_pem:
            info = verify_signed_entitlement(
                envelope=envelope,
                public_key_pem=self.config.public_key_pem,
                expected_product_id=self.config.product_id,
            )
            self._save_cache(envelope, license_key)

        self._current_key = license_key
        self._current_info = info
        return LicenseResult(
            is_valid=True,
            status=info.status if info else LicenseStatus.TRIAL,
            message="Trial started",
            offline=False,
            license_key=license_key,
            info=info,
        )

    def activate(
        self,
        license_key: str,
        device_label: Optional[str] = None,
        platform_name: Optional[str] = None,
    ) -> LicenseResult:
        """Activate a license key on the current device."""

        body: Dict[str, Any] = {
            "product_id": self.config.product_id,
            "license_key": license_key,
            "device_fingerprint": self.device_fingerprint,
            "device_label": device_label or platform.node(),
            "platform": platform_name or platform.system(),
        }
        data = self._post_with_retry("/licenses/activate", body)
        envelope = data.get("entitlement")

        info: Optional[LicenseInfo] = None
        if isinstance(envelope, dict) and self.config.public_key_pem:
            info = verify_signed_entitlement(
                envelope=envelope,
                public_key_pem=self.config.public_key_pem,
                expected_product_id=self.config.product_id,
            )
            self._save_cache(envelope, license_key)

        self._current_key = license_key
        self._current_info = info
        return LicenseResult(
            is_valid=True,
            status=info.status if info else LicenseStatus.ACTIVE,
            message="License activated",
            offline=False,
            license_key=license_key,
            info=info,
        )

    def verify(
        self,
        force_online: bool = False,
        required_feature: Optional[str] = None,
        license_key: Optional[str] = None,
    ) -> LicenseResult:
        """Verify license online, falling back to cached Ed25519 entitlement within grace window."""

        cached = self._load_cache()
        active_key = license_key or self._current_key or (cached.get("license_key") if cached else None)

        if active_key:
            try:
                data = self._post_with_retry(
                    "/licenses/verify",
                    {
                        "product_id": self.config.product_id,
                        "license_key": active_key,
                        "device_fingerprint": self.device_fingerprint,
                    },
                )
                envelope = data.get("entitlement")
                info: Optional[LicenseInfo] = None
                if isinstance(envelope, dict) and self.config.public_key_pem:
                    info = verify_signed_entitlement(
                        envelope=envelope,
                        public_key_pem=self.config.public_key_pem,
                        expected_product_id=self.config.product_id,
                    )
                    self._save_cache(envelope, active_key)

                is_valid = bool(data.get("valid", False)) and (
                    info is None or info.status in (LicenseStatus.ACTIVE, LicenseStatus.TRIAL)
                )
                if required_feature and info and not info.features.get(required_feature):
                    is_valid = False

                self._current_key = active_key
                self._current_info = info
                return LicenseResult(
                    is_valid=is_valid,
                    status=info.status if info else LicenseStatus.UNKNOWN,
                    message="Verified online",
                    offline=False,
                    license_key=active_key,
                    info=info,
                )
            except NetworkError:
                if force_online:
                    raise

        if cached and isinstance(cached.get("envelope"), dict) and self.config.public_key_pem:
            info = verify_signed_entitlement(
                envelope=cached["envelope"],
                public_key_pem=self.config.public_key_pem,
                expected_product_id=self.config.product_id,
                offline_mode=True,
            )
            is_valid = info.status in (LicenseStatus.ACTIVE, LicenseStatus.TRIAL)
            if required_feature and not info.features.get(required_feature):
                is_valid = False
            self._current_info = info
            return LicenseResult(
                is_valid=is_valid,
                status=info.status,
                message="Verified offline within grace window",
                offline=True,
                license_key=cached.get("license_key"),
                info=info,
            )

        raise LicenseError("No active license or verifiable cached entitlement found")

    def get_license_info(self) -> Optional[LicenseInfo]:
        """Return the latest verified LicenseInfo if available."""

        return self._current_info

    def deactivate(self, license_id: Optional[str] = None) -> LicenseResult:
        """Deactivate the current device for a license."""

        resolved_id = license_id or (self._current_info.license_id if self._current_info else None)
        if not resolved_id:
            raise ActivationError("No license_id available to deactivate device")

        self._post_with_retry(
            "/licenses/deactivate",
            {
                "license_id": resolved_id,
                "device_fingerprint": self.device_fingerprint,
            },
        )
        self._current_info = None
        return LicenseResult(
            is_valid=False,
            status=LicenseStatus.DEACTIVATED,
            message="Device deactivated",
            offline=False,
        )