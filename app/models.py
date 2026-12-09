from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    address: Mapped[str] = mapped_column(Text, nullable=False, default="")
    location: Mapped[str] = mapped_column(String(120), nullable=False, default="IN-UP")
    region: Mapped[str] = mapped_column(String(64), nullable=False, default="IN-UP")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="developer")
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    camera_photo_mime: Mapped[str] = mapped_column(String(64), nullable=False, default="image/jpeg")
    camera_photo_b64: Mapped[str] = mapped_column(Text, nullable=False, default="")

    profile_photo_mime: Mapped[str] = mapped_column(String(64), nullable=False, default="image/jpeg")
    profile_photo_b64: Mapped[str] = mapped_column(Text, nullable=False, default="")

    gov_id_type: Mapped[str] = mapped_column(String(64), nullable=False, default="Passport")
    gov_id_number: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    gov_id_filename: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    gov_id_mime: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    gov_id_b64: Mapped[str] = mapped_column(Text, nullable=False, default="")

    gov_id_1_type: Mapped[str] = mapped_column(String(64), nullable=False, default="Passport")
    gov_id_1_number: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    gov_id_1_filename: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    gov_id_1_mime: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    gov_id_1_b64: Mapped[str] = mapped_column(Text, nullable=False, default="")

    gov_id_2_type: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    gov_id_2_number: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    gov_id_2_filename: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    gov_id_2_mime: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    gov_id_2_b64: Mapped[str] = mapped_column(Text, nullable=False, default="")

    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    fraud_flag_reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    api_keys: Mapped[list["ApiKey"]] = relationship("ApiKey", back_populates="user", cascade="all, delete-orphan")


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="api_keys")


class LicenseKey(Base):
    __tablename__ = "license_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    license_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    signature: Mapped[str] = mapped_column(String(128), nullable=False)
    product_slug: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    plan_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    is_trial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    client_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    client_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    region: Mapped[str] = mapped_column(String(64), nullable=False, default="IN-UP", index=True)
    max_devices: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active", index=True)
    developer_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    issued_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    activations: Mapped[list["DeviceActivation"]] = relationship(
        "DeviceActivation", back_populates="license", cascade="all, delete-orphan"
    )


class DeviceActivation(Base):
    __tablename__ = "device_activations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    license_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("license_keys.id", ondelete="CASCADE"), nullable=False, index=True
    )
    machine_id: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    hostname: Mapped[str] = mapped_column(String(120), nullable=False, default="unknown")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    license: Mapped["LicenseKey"] = relationship("LicenseKey", back_populates="activations")


class OwnerPlatformLicense(Base):
    __tablename__ = "owner_platform_licenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    plan_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    is_trial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    signature: Mapped[str] = mapped_column(String(128), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BackupRecord(Base):
    __tablename__ = "backup_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    backup_type: Mapped[str] = mapped_column(String(24), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    cloud_status: Mapped[str] = mapped_column(String(64), nullable=False, default="not_configured")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)