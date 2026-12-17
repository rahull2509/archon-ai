"""Pydantic request/response schemas for Phase 8 Professional Workflows."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# --- Comments & Pinned Threads


class CreateThreadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=1, max_length=4000)
    entity_id: str | None = Field(default=None, max_length=64)
    level_entity_id: str | None = Field(default=None, max_length=64)
    anchor_x_mm: int | None = None
    anchor_y_mm: int | None = None


class CreateCommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=4000)


class UpdateThreadStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["open", "resolved"]


class CommentDTO(BaseModel):
    id: uuid.UUID
    thread_id: uuid.UUID
    author_user_id: uuid.UUID | None
    body: str
    created_at: datetime


class CommentThreadDTO(BaseModel):
    id: uuid.UUID
    model_id: uuid.UUID
    entity_id: str | None
    level_entity_id: str | None
    anchor_x_mm: int | None
    anchor_y_mm: int | None
    title: str
    status: Literal["open", "resolved"]
    created_by_user_id: uuid.UUID | None
    resolved_by_user_id: uuid.UUID | None
    resolved_at: datetime | None
    created_at: datetime
    comments: list[CommentDTO]


# --- Formal Approval Workflows


class CreateApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=200)
    stage: Literal["concept", "schematic", "design_dev", "construction_docs"] = "schematic"
    request_notes: str = Field(default="", max_length=2000)


class DecideApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "changes_requested", "rejected"]
    decision_notes: str = Field(default="", max_length=2000)


class ApprovalDTO(BaseModel):
    id: uuid.UUID
    model_id: uuid.UUID
    model_revision: int
    title: str
    stage: Literal["concept", "schematic", "design_dev", "construction_docs"]
    status: Literal["pending", "approved", "changes_requested", "rejected"]
    request_notes: str
    decision_notes: str | None
    requested_by_user_id: uuid.UUID | None
    decided_by_user_id: uuid.UUID | None
    decided_at: datetime | None
    created_at: datetime


# --- IFC4 Import & Document Vault


class ImportIFC4Request(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=200)
    ifc_content: str = Field(min_length=20, max_length=5_000_000)
    level_id: str | None = None


class ImportIFC4Response(BaseModel):
    imported_walls: int
    imported_doors: int
    imported_windows: int
    imported_rooms: int
    warnings: list[str]
    model_revision: int
    content_hash: str
    document: dict[str, Any]


class CreateDocumentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=200)
    category: Literal[
        "drawing", "specification", "boq", "ifc", "dxf", "pdf", "permit", "contract", "other"
    ] = "other"
    filename: str = Field(min_length=1, max_length=200)
    mime_type: str = Field(default="text/plain", max_length=120)
    content_text: str = Field(min_length=1, max_length=2_000_000)
    model_id: uuid.UUID | None = None


class DocumentDTO(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    model_id: uuid.UUID | None
    title: str
    category: str
    filename: str
    mime_type: str
    content_sha256: str
    size_bytes: int
    version_number: int
    uploaded_by_user_id: uuid.UUID | None
    created_at: datetime


# --- Contractor Workflows (Vendors, RFQs, Site Progress)


class CreateVendorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=160)
    trade: str = Field(min_length=2, max_length=64)
    contact_name: str = Field(default="", max_length=120)
    contact_email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=64)
    region_code: str = Field(default="US-NAT", max_length=32)
    rating: float = Field(default=4.5, ge=0.0, le=5.0)


class VendorDTO(BaseModel):
    id: uuid.UUID
    name: str
    trade: str
    contact_name: str
    contact_email: str
    phone: str
    region_code: str
    rating: float
    status: str
    created_at: datetime


class CreateRFQRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=200)
    trade: str = Field(min_length=2, max_length=64)
    vendor_id: uuid.UUID | None = None
    model_id: uuid.UUID | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    due_date: date | None = None
    notes: str = Field(default="", max_length=2000)


class UpdateRFQRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["draft", "sent", "quoted", "awarded", "closed"] | None = None
    vendor_id: uuid.UUID | None = None
    quoted_amount: float | None = Field(default=None, ge=0.0)
    notes: str | None = Field(default=None, max_length=2000)


class RFQDTO(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    model_id: uuid.UUID | None
    vendor_id: uuid.UUID | None
    title: str
    trade: str
    status: str
    quoted_amount: float | None
    currency: str
    due_date: date | None
    notes: str
    created_at: datetime


class CreateProgressUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wbs_code: str = Field(min_length=1, max_length=32)
    task_name: str = Field(min_length=2, max_length=200)
    percent_complete: int = Field(ge=0, le=100)
    status: Literal["not_started", "in_progress", "delayed", "completed"] = "in_progress"
    notes: str = Field(default="", max_length=2000)
    model_id: uuid.UUID | None = None


class ProgressUpdateDTO(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    model_id: uuid.UUID | None
    wbs_code: str
    task_name: str
    percent_complete: int
    status: str
    notes: str
    reported_by_user_id: uuid.UUID | None
    reported_at: datetime
