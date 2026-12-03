from universal_license_manager.client import LicenseClient, default_device_fingerprint
from universal_license_manager.exceptions import (
    ActivationError,
    LicenseError,
    LicenseExpiredError,
    LicenseInvalidError,
    NetworkError,
    SignatureVerificationError,
)
from universal_license_manager.models import (
    LicenseConfig,
    LicenseInfo,
    LicenseResult,
    LicenseStatus,
)
from universal_license_manager.verifier import verify_signed_entitlement

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "LicenseClient",
    "LicenseConfig",
    "LicenseStatus",
    "LicenseInfo",
    "LicenseResult",
    "LicenseError",
    "LicenseExpiredError",
    "LicenseInvalidError",
    "ActivationError",
    "NetworkError",
    "SignatureVerificationError",
    "default_device_fingerprint",
    "verify_signed_entitlement",
]