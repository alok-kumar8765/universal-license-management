from typing import Any, Dict, Optional


class LicenseError(Exception):
    """Base exception for all ULMS SDK errors."""

    def __init__(
        self,
        message: str,
        code: str = "LICENSE_ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


class LicenseExpiredError(LicenseError):
    """Raised when a trial or paid license has expired past its validity/grace window."""

    def __init__(
        self,
        message: str = "License has expired",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, code="LICENSE_EXPIRED", details=details)


class LicenseInvalidError(LicenseError):
    """Raised when a license is revoked, suspended, inactive, or fails policy checks."""

    def __init__(
        self,
        message: str = "License is invalid",
        code: str = "LICENSE_INVALID",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, code=code, details=details)


class ActivationError(LicenseError):
    """Raised when trial start, activation, or deactivation fails."""

    def __init__(
        self,
        message: str = "License activation failed",
        code: str = "ACTIVATION_FAILED",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, code=code, details=details)


class NetworkError(LicenseError):
    """Raised when communication with the licensing server fails after retries."""

    def __init__(
        self,
        message: str = "Failed to reach licensing server",
        code: str = "NETWORK_ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, code=code, details=details)


class SignatureVerificationError(LicenseError):
    """Raised when an Ed25519 entitlement signature or payload is invalid."""

    def __init__(
        self,
        message: str = "Entitlement signature verification failed",
        code: str = "SIGNATURE_VERIFICATION_FAILED",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, code=code, details=details)