import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import LicenseStatus, LicenseType, TrialStatus


class License(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "licenses"
    __table_args__ = (Index("ix_licenses_product_status", "product_id", "status"),)

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("license_plans.id", ondelete="SET NULL"), nullable=True
    )
    customer_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    customer_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)

    license_key_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    license_key_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)

    license_type: Mapped[LicenseType] = mapped_column(String(32), nullable=False)
    status: Mapped[LicenseStatus] = mapped_column(
        String(32), default=LicenseStatus.PENDING, nullable=False, index=True
    )
    max_devices: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    features: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    starts_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    product: Mapped["Product"] = relationship("Product", back_populates="licenses")
    activations: Mapped[List["LicenseActivation"]] = relationship(
        "LicenseActivation", back_populates="license", cascade="all, delete-orphan"
    )


class Device(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "devices"

    fingerprint_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    label: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    platform: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_ip_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    risk_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    activations: Mapped[List["LicenseActivation"]] = relationship(
        "LicenseActivation", back_populates="device", cascade="all, delete-orphan"
    )


class LicenseActivation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "license_activations"
    __table_args__ = (
        UniqueConstraint("license_id", "device_id", name="uq_license_activations_license_device"),
        Index("ix_activations_license_active", "license_id", "is_active"),
    )

    license_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licenses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deactivated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    token_jti: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    license: Mapped[License] = relationship("License", back_populates="activations")
    device: Mapped[Device] = relationship("Device", back_populates="activations")


class Trial(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "trials"
    __table_args__ = (
        Index("ix_trials_product_fingerprint", "product_id", "fingerprint_hash"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    license_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("licenses.id", ondelete="SET NULL"), nullable=True
    )
    customer_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    fingerprint_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    ip_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    risk_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[TrialStatus] = mapped_column(
        String(32), default=TrialStatus.ACTIVE, nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    product: Mapped["Product"] = relationship("Product", back_populates="trials")