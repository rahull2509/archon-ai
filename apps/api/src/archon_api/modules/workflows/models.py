"""SQLAlchemy ORM models for Phase 8 schemas: ``collab``, ``document``, and contractor tables.

Every table enforces ``org_id NOT NULL``, composite ``(org_id, ...)`` foreign keys,
and PostgreSQL ``FORCE ROW LEVEL SECURITY``.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from archon_api.core.db.base import Base


class CommentThreadRecord(Base):
    """Spatial/entity-pinned review comment thread on a design model."""

    __tablename__ = "comment_threads"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_collab_threads_org_id"),
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_collab_threads_org_model",
            ondelete="CASCADE",
        ),
        CheckConstraint("status IN ('open', 'resolved')", name="ck_collab_threads_status"),
        Index("ix_collab_threads_org_model", "org_id", "model_id", "created_at"),
        {"schema": "collab"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    level_entity_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    anchor_x_mm: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    anchor_y_mm: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="open")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class CommentRecord(Base):
    """Individual comment entry belonging to a pinned review thread."""

    __tablename__ = "comments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "thread_id"],
            ["collab.comment_threads.org_id", "collab.comment_threads.id"],
            name="fk_collab_comments_org_thread",
            ondelete="CASCADE",
        ),
        Index("ix_collab_comments_org_thread", "org_id", "thread_id", "created_at"),
        {"schema": "collab"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    thread_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class ApprovalRecord(Base):
    """Formal professional design approval request & sign-off record."""

    __tablename__ = "approvals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_collab_approvals_org_model",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "stage IN ('concept', 'schematic', 'design_dev', 'construction_docs')",
            name="ck_collab_approvals_stage",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'changes_requested', 'rejected')",
            name="ck_collab_approvals_status",
        ),
        Index("ix_collab_approvals_org_model", "org_id", "model_id", "created_at"),
        {"schema": "collab"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    stage: Mapped[str] = mapped_column(Text, nullable=False, server_default="schematic")
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    request_notes: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class DocumentRecord(Base):
    """Versioned project/model document vault record (drawings, IFC, DXF, PDF, specs)."""

    __tablename__ = "documents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_document_documents_org_project",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "category IN ('drawing', 'specification', 'boq', 'ifc', 'dxf', 'pdf', "
            "'permit', 'contract', 'other')",
            name="ck_document_documents_category",
        ),
        CheckConstraint("size_bytes >= 0", name="ck_document_documents_size"),
        Index("ix_document_documents_org_project", "org_id", "project_id", "created_at"),
        {"schema": "document"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False, server_default="other")
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False, server_default="application/octet-stream")
    content_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class VendorRecord(Base):
    """Organization contractor & supplier directory."""

    __tablename__ = "vendors"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_construction_vendors_org_id"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_construction_vendors_status"),
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_construction_vendors_rating"),
        Index("ix_construction_vendors_org", "org_id", "created_at"),
        {"schema": "construction"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancy.organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    trade: Mapped[str] = mapped_column(Text, nullable=False)
    contact_name: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    contact_email: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    phone: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    region_code: Mapped[str] = mapped_column(Text, nullable=False, server_default="US-NAT")
    rating: Mapped[float] = mapped_column(Double, nullable=False, server_default="4.5")
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class RFQRecord(Base):
    """Contractor procurement Request for Quote / Bid Package."""

    __tablename__ = "rfqs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_construction_rfqs_org_project",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status IN ('draft', 'sent', 'quoted', 'awarded', 'closed')",
            name="ck_construction_rfqs_status",
        ),
        Index("ix_construction_rfqs_org_project", "org_id", "project_id", "created_at"),
        {"schema": "construction"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    vendor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    trade: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="draft")
    quoted_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    currency: Mapped[str] = mapped_column(Text, nullable=False, server_default="USD")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class ProgressUpdateRecord(Base):
    """Contractor site execution progress report pinned to a project/WBS task."""

    __tablename__ = "progress_updates"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_construction_progress_org_project",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "percent_complete >= 0 AND percent_complete <= 100",
            name="ck_construction_progress_pct",
        ),
        CheckConstraint(
            "status IN ('not_started', 'in_progress', 'delayed', 'completed')",
            name="ck_construction_progress_status",
        ),
        Index("ix_construction_progress_org_project", "org_id", "project_id", "reported_at"),
        {"schema": "construction"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    wbs_code: Mapped[str] = mapped_column(Text, nullable=False)
    task_name: Mapped[str] = mapped_column(Text, nullable=False)
    percent_complete: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="in_progress")
    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    reported_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
