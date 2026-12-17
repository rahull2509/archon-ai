"""SQLAlchemy ORM models for ``ai`` schema (runs, tool invocations, and candidate proposals)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from archon_api.core.db.base import Base, UUIDPrimaryKeyMixin, utcnow


class AIRun(UUIDPrimaryKeyMixin, Base):
    """Audited AI orchestrator execution record scoped to a tenant, project, and design model."""

    __tablename__ = "runs"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_ai_runs_org_id_id"),
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_ai_runs_org_project",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_ai_runs_org_model",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status IN ('queued', 'planning', 'executing', 'verifying', "
            "'awaiting_approval', 'completed', 'failed', 'cancelled')",
            name="ai_runs_status",
        ),
        Index("ix_ai_runs_org_model_created", "org_id", "model_id", "created_at"),
        {"schema": "ai"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    advisory_notice: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    brief: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    plan: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    comparison: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    token_usage: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    cost_usd: Mapped[float] = mapped_column(Double, nullable=False, default=0.0, server_default="0")
    error_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AIToolInvocation(UUIDPrimaryKeyMixin, Base):
    """Append-only audit trail of every AI tool invocation (allowed, denied, or failed)."""

    __tablename__ = "tool_invocations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "run_id"],
            ["ai.runs.org_id", "ai.runs.id"],
            name="fk_ai_tool_invocations_org_run",
            ondelete="CASCADE",
        ),
        CheckConstraint("status IN ('ok', 'denied', 'error')", name="ai_tool_invocations_status"),
        CheckConstraint("permission_decision IN ('allowed', 'denied')", name="ai_tool_invocations_perm"),
        Index("ix_ai_tool_invocations_org_run", "org_id", "run_id"),
        {"schema": "ai"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    run_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    step_id: Mapped[str] = mapped_column(Text, nullable=False)
    tool_name: Mapped[str] = mapped_column(Text, nullable=False)
    tool_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    args: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    result_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    permission_decision: Mapped[str] = mapped_column(Text, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Double, nullable=False, default=0.0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )


class AIProposal(UUIDPrimaryKeyMixin, Base):
    """Candidate layout or CAD edit proposal awaiting explicit human approval before CBM commit."""

    __tablename__ = "proposals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "run_id"],
            ["ai.runs.org_id", "ai.runs.id"],
            name="fk_ai_proposals_org_run",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_ai_proposals_org_model",
            ondelete="CASCADE",
        ),
        CheckConstraint("status IN ('pending', 'accepted', 'rejected')", name="ai_proposals_status"),
        Index("ix_ai_proposals_org_run", "org_id", "run_id"),
        Index("ix_ai_proposals_org_model_status", "org_id", "model_id", "status"),
        {"schema": "ai"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    run_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    base_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    proposal_key: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    strategy: Mapped[str] = mapped_column(Text, nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False, default=42, server_default="42")
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    advisory_notice: Mapped[str] = mapped_column(Text, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    rooms: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    changeset: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    validation_issues: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    repair_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending", server_default="pending")
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    committed_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AIDesignMemory(UUIDPrimaryKeyMixin, Base):
    """Per-project, tenant-isolated design memory (user-visible and deletable)."""

    __tablename__ = "memories"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["project.projects.org_id", "project.projects.id"],
            name="fk_ai_memories_org_project",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "kind IN ('preference', 'constraint', 'decision', 'material', 'feedback')",
            name="ai_memories_kind",
        ),
        Index("ix_ai_memories_org_project", "org_id", "project_id", "created_at"),
        {"schema": "ai"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False, default="preference", server_default="preference")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list, server_default="{}")
    source_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )


class AIAnalysisRecord(UUIDPrimaryKeyMixin, Base):
    """Persisted deterministic performance analysis (daylight, ventilation, energy, advisory rules)."""

    __tablename__ = "analyses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "model_id"],
            ["design.models.org_id", "design.models.id"],
            name="fk_ai_analyses_org_model",
            ondelete="CASCADE",
        ),
        Index("ix_ai_analyses_org_model_created", "org_id", "model_id", "created_at"),
        {"schema": "ai"},
    )

    org_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    overall_score: Mapped[float] = mapped_column(Double, nullable=False)
    report: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
