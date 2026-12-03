from typing import Dict, Set

from app.core.exceptions import StateTransitionError
from app.models.enums import LicenseStatus

ALLOWED_TRANSITIONS: Dict[LicenseStatus, Set[LicenseStatus]] = {
    LicenseStatus.PENDING: {
        LicenseStatus.ACTIVE,
        LicenseStatus.TRIAL,
        LicenseStatus.REVOKED,
    },
    LicenseStatus.TRIAL: {
        LicenseStatus.ACTIVE,
        LicenseStatus.EXPIRED,
        LicenseStatus.SUSPENDED,
        LicenseStatus.REVOKED,
    },
    LicenseStatus.ACTIVE: {
        LicenseStatus.EXPIRED,
        LicenseStatus.SUSPENDED,
        LicenseStatus.REVOKED,
        LicenseStatus.DEACTIVATED,
    },
    LicenseStatus.SUSPENDED: {
        LicenseStatus.ACTIVE,
        LicenseStatus.EXPIRED,
        LicenseStatus.REVOKED,
    },
    LicenseStatus.DEACTIVATED: {
        LicenseStatus.ACTIVE,
        LicenseStatus.REVOKED,
    },
    LicenseStatus.EXPIRED: {
        LicenseStatus.ACTIVE,
        LicenseStatus.REVOKED,
    },
    LicenseStatus.REVOKED: set(),
}


def validate_license_transition(current: LicenseStatus, target: LicenseStatus) -> None:
    """Validate whether a license status transition is permitted."""

    if current == target:
        return
    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise StateTransitionError(
            message=f"Cannot transition license from '{current.value}' to '{target.value}'",
            details={"current_status": current.value, "target_status": target.value},
        )