from typing import Any, Dict, Optional


class AppError(Exception):
    """Base domain/application error mapped to a standardized HTTP response."""

    def __init__(
        self,
        message: str,
        code: str = "APPLICATION_ERROR",
        status_code: int = 400,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class AuthenticationError(AppError):
    def __init__(
        self,
        message: str = "Authentication failed",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message, code="AUTHENTICATION_ERROR", status_code=401, details=details
        )


class PermissionDeniedError(AppError):
    def __init__(
        self,
        message: str = "Insufficient permissions",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message, code="PERMISSION_DENIED", status_code=403, details=details
        )


class NotFoundError(AppError):
    def __init__(
        self,
        message: str = "Resource not found",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, code="NOT_FOUND", status_code=404, details=details)


class ConflictError(AppError):
    def __init__(
        self,
        message: str = "Resource conflict",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, code="CONFLICT", status_code=409, details=details)


class StateTransitionError(AppError):
    def __init__(
        self,
        message: str = "Invalid state transition",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message, code="INVALID_STATE_TRANSITION", status_code=422, details=details
        )


class LicenseValidationError(AppError):
    def __init__(
        self,
        message: str = "License check failed",
        code: str = "LICENSE_VALIDATION_FAILED",
        status_code: int = 400,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, code=code, status_code=status_code, details=details)