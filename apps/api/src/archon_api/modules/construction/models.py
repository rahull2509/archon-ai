"""SQLAlchemy ORM models for the ``construction`` PostgreSQL schema (Phase 7).

All tables enforce tenant isolation via ``org_id NOT NULL``, composite
``(org_id, ...)`` foreign keys, and PostgreSQL ``FORCE ROW LEVEL SECURITY``.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from archon_api.core.db.base import Base


class PriceBookRecord(Base):
    """Tenant-owned versioned regional price book (extends a built-in regional baseline)."""

    __tablename__ = "price_books"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_construction_price_books_org_id"),
        UniqueConstraint("org_id", "code", "version", name="uq_construction_price_books_code_ver"),
        CheckConstraint("labor_multiplier > 0", name="ck_price_books_labor_mult_pos"),
        CheckConstraint("material_multiplier > 0", name="ck_price_books_mat_mult_pos"),
        Index("ix_construction_price_books_org", "org_id", "created_at"),
        {"schema": "construction"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    region_code: Mapped[str] = mapped_column(Text, nullable=False)
    base_region_code: Mapped[str] = mapped_column(Text, nullable=False, server_default="US-NAT")
    currency: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False, server_default="1.0")
    material_multiplier: Mapped[float] = mapped_column(Double, nullable=False, server_default="1.0")
    labor_multiplier: Mapped[float] = mapped_column(Double, nullable=False, server_default="1.0")
    overhead_pct: Mapped[float] = mapped_column(Double, nullable=False, server_default="10.0")
    contingency_pct: Mapped[float] = mapped_column(Double, nullable=False, server_default="8.0")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class PriceItemRecord(Base):
    """Per-item rate override belonging to a tenant custom price book."""

    __tablename__ = "price_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "price_book_id"],
            ["construction.price_books.org_id", "construction.price_books.id"],
            name="fk_construction_price_items_org_book",
            ondelete="CASCADE",
        ),
        UniqueConstraint("price_book_id", "item_code", name="uq_construction_price_items_book_code"),
        CheckConstraint("material_rate >= 0", name="ck_price_items_mat_rate_nonneg"),
        CheckConstraint("labor_rate >= 0", name="ck_price_items_lab_rate_nonneg"),
        Index("ix_construction_price_items_org_book", "org_id", "price_book_id"),
        {"schema": "construction"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    price_book_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    item_code: Mapped[str] = mapped_column(Text, nullable=False)
    trade: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str] = mapped_column(Text, nullable=False)
    material_rate: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    labor_rate: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    waste_factor_pct: Mapped[float] = mapped_column(Double, nullable=False, server_default="5.0")
    embodied_carbon_kg_per_unit: Mapped[float] = mapped_column(Double, nullable=False, server_default="0.0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class EstimateRecord(Base):
    """Persisted immutable BOQ & cost estimate snapshot pinned to a CBM revision."""

    __tablename__ = "estimates"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_construction_estimates_org_id"),
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_construction_estimates_org_model",
            ondelete="CASCADE",
        ),
        Index("ix_construction_estimates_org_model", "org_id", "model_id", "created_at"),
        {"schema": "construction"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    price_book_code: Mapped[str] = mapped_column(Text, nullable=False)
    region_code: Mapped[str] = mapped_column(Text, nullable=False)
    currency: Mapped[str] = mapped_column(Text, nullable=False)
    net_area_m2: Mapped[float] = mapped_column(Double, nullable=False)
    direct_subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    estimated_low: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    estimated_mid: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    estimated_high: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    cost_per_m2: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    report: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class ScheduleRecord(Base):
    """Persisted CPM construction schedule snapshot pinned to a CBM revision."""

    __tablename__ = "schedules"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_construction_schedules_org_model",
            ondelete="CASCADE",
        ),
        Index("ix_construction_schedules_org_model", "org_id", "model_id", "created_at"),
        {"schema": "construction"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    projected_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_working_days: Mapped[int] = mapped_column(Integer, nullable=False)
    total_calendar_days: Mapped[int] = mapped_column(Integer, nullable=False)
    schedule_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
