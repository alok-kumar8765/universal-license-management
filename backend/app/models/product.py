import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import LicenseType


class Product(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "products"

    developer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("developer_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    developer: Mapped["DeveloperProfile"] = relationship("DeveloperProfile", back_populates="products")
    settings: Mapped[Optional["ProductSetting"]] = relationship(
        "ProductSetting", back_populates="product", uselist=False, cascade="all, delete-orphan"
    )
    plans: Mapped[List["LicensePlan"]] = relationship(
        "LicensePlan", back_populates="product", cascade="all, delete-orphan"
    )
    licenses: Mapped[List["License"]] = relationship("License", back_populates="product")
    trials: Mapped[List["Trial"]] = relationship("Trial", back_populates="product")


class ProductSetting(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "product_settings"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    default_trial_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    allow_multiple_trials: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_max_devices: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    offline_grace_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    allow_device_transfer: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    webhook_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    webhook_secret_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    product: Mapped[Product] = relationship("Product", back_populates="settings")


class LicensePlan(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "license_plans"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    license_type: Mapped[LicenseType] = mapped_column(String(32), nullable=False)
    duration_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_devices: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    features: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    product: Mapped[Product] = relationship("Product", back_populates="plans")