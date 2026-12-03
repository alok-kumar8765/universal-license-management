from enum import Enum


class RoleName(str, Enum):
    ADMIN = "admin"
    DEVELOPER = "developer"
    CUSTOMER = "customer"


class LicenseType(str, Enum):
    TRIAL = "trial"
    TIME_BASED = "time_based"
    LIFETIME = "lifetime"
    CUSTOM = "custom"


class LicenseStatus(str, Enum):
    PENDING = "pending"
    TRIAL = "trial"
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


class TrialStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    CONVERTED = "converted"
    REVOKED = "revoked"


class PaymentStatus(str, Enum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUNDED = "refunded"
    EXTENSION_POINT = "extension_point"


class WebhookDeliveryStatus(str, Enum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"