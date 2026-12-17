"""Collaboration, Approval, Document Vault, and Contractor Workflow services (Phase 8)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal, cast

from sqlalchemy import delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_api.core.db.tenancy import TenantContext, tenant_transaction
from archon_api.core.errors import ConflictError, NotFoundError
from archon_api.core.ids import new_uuid7
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.design.models import DesignModel
from archon_api.modules.tenancy.api import OrgPrincipal, ProjectPrincipal
from archon_api.modules.workflows.models import (
    ApprovalRecord,
    CommentRecord,
    CommentThreadRecord,
    DocumentRecord,
    ProgressUpdateRecord,
    RFQRecord,
    VendorRecord,
)
from archon_api.modules.workflows.schemas import (
    RFQDTO,
    ApprovalDTO,
    CommentDTO,
    CommentThreadDTO,
    CreateApprovalRequest,
    CreateDocumentRequest,
    CreateProgressUpdateRequest,
    CreateRFQRequest,
    CreateThreadRequest,
    CreateVendorRequest,
    DecideApprovalRequest,
    DocumentDTO,
    ProgressUpdateDTO,
    UpdateRFQRequest,
    VendorDTO,
)


async def _ensure_model(
    session: AsyncSession, *, org_id: uuid.UUID, project_id: uuid.UUID, model_id: uuid.UUID
) -> DesignModel:
    dm = await session.scalar(
        select(DesignModel).where(
            DesignModel.id == model_id,
            DesignModel.project_id == project_id,
            DesignModel.org_id == org_id,
        )
    )
    if dm is None:
        raise NotFoundError("Design model not found.", code="MODEL_NOT_FOUND")
    return dm


def _to_thread_dto(thread: CommentThreadRecord, comments: list[CommentRecord]) -> CommentThreadDTO:
    return CommentThreadDTO(
        id=thread.id,
        model_id=thread.model_id,
        entity_id=thread.entity_id,
        level_entity_id=thread.level_entity_id,
        anchor_x_mm=thread.anchor_x_mm,
        anchor_y_mm=thread.anchor_y_mm,
        title=thread.title,
        status=cast(Literal["open", "resolved"], thread.status),
        created_by_user_id=thread.created_by_user_id,
        resolved_by_user_id=thread.resolved_by_user_id,
        resolved_at=thread.resolved_at,
        created_at=thread.created_at,
        comments=[
            CommentDTO(
                id=c.id,
                thread_id=c.thread_id,
                author_user_id=c.author_user_id,
                body=c.body,
                created_at=c.created_at,
            )
            for c in comments
        ],
    )


async def list_threads(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> list[CommentThreadDTO]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        await _ensure_model(session, org_id=org_id, project_id=principal.project_id, model_id=model_id)
        threads = list(
            (
                await session.scalars(
                    select(CommentThreadRecord)
                    .where(CommentThreadRecord.org_id == org_id, CommentThreadRecord.model_id == model_id)
                    .order_by(desc(CommentThreadRecord.created_at))
                )
            ).all()
        )
        out: list[CommentThreadDTO] = []
        for th in threads:
            comments = list(
                (
                    await session.scalars(
                        select(CommentRecord)
                        .where(CommentRecord.org_id == org_id, CommentRecord.thread_id == th.id)
                        .order_by(CommentRecord.created_at)
                    )
                ).all()
            )
            out.append(_to_thread_dto(th, comments))
        return out


async def create_thread(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    payload: CreateThreadRequest,
) -> CommentThreadDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        await _ensure_model(session, org_id=org_id, project_id=principal.project_id, model_id=model_id)
        th_id = new_uuid7()
        th = CommentThreadRecord(
            id=th_id,
            org_id=org_id,
            model_id=model_id,
            entity_id=payload.entity_id,
            level_entity_id=payload.level_entity_id,
            anchor_x_mm=payload.anchor_x_mm,
            anchor_y_mm=payload.anchor_y_mm,
            title=payload.title.strip(),
            status="open",
            created_by_user_id=user_id,
        )
        session.add(th)
        await session.flush()
        cm = CommentRecord(
            id=new_uuid7(),
            org_id=org_id,
            thread_id=th_id,
            author_user_id=user_id,
            body=payload.body.strip(),
        )
        session.add(cm)
        await session.flush()
        return _to_thread_dto(th, [cm])


async def add_comment(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    thread_id: uuid.UUID,
    body: str,
) -> CommentDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        th = await session.scalar(
            select(CommentThreadRecord).where(
                CommentThreadRecord.id == thread_id,
                CommentThreadRecord.model_id == model_id,
                CommentThreadRecord.org_id == org_id,
            )
        )
        if th is None:
            raise NotFoundError("Comment thread not found.", code="THREAD_NOT_FOUND")
        cm = CommentRecord(
            id=new_uuid7(),
            org_id=org_id,
            thread_id=thread_id,
            author_user_id=user_id,
            body=body.strip(),
        )
        session.add(cm)
        await session.flush()
        return CommentDTO(
            id=cm.id,
            thread_id=cm.thread_id,
            author_user_id=cm.author_user_id,
            body=cm.body,
            created_at=cm.created_at,
        )


async def update_thread_status(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    thread_id: uuid.UUID,
    status_val: Literal["open", "resolved"],
) -> CommentThreadDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        th = await session.scalar(
            select(CommentThreadRecord).where(
                CommentThreadRecord.id == thread_id,
                CommentThreadRecord.model_id == model_id,
                CommentThreadRecord.org_id == org_id,
            )
        )
        if th is None:
            raise NotFoundError("Comment thread not found.", code="THREAD_NOT_FOUND")
        th.status = status_val
        if status_val == "resolved":
            th.resolved_by_user_id = user_id
            th.resolved_at = datetime.now(UTC)
        else:
            th.resolved_by_user_id = None
            th.resolved_at = None
        await session.flush()
        comments = list(
            (
                await session.scalars(
                    select(CommentRecord)
                    .where(CommentRecord.org_id == org_id, CommentRecord.thread_id == th.id)
                    .order_by(CommentRecord.created_at)
                )
            ).all()
        )
        return _to_thread_dto(th, comments)


# ------------------------------------------------------------------ Approvals


def _to_approval_dto(rec: ApprovalRecord) -> ApprovalDTO:
    return ApprovalDTO(
        id=rec.id,
        model_id=rec.model_id,
        model_revision=rec.model_revision,
        title=rec.title,
        stage=cast(Literal["concept", "schematic", "design_dev", "construction_docs"], rec.stage),
        status=cast(Literal["pending", "approved", "changes_requested", "rejected"], rec.status),
        request_notes=rec.request_notes,
        decision_notes=rec.decision_notes,
        requested_by_user_id=rec.requested_by_user_id,
        decided_by_user_id=rec.decided_by_user_id,
        decided_at=rec.decided_at,
        created_at=rec.created_at,
    )


async def list_approvals(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> list[ApprovalDTO]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        await _ensure_model(session, org_id=org_id, project_id=principal.project_id, model_id=model_id)
        rows = (
            await session.scalars(
                select(ApprovalRecord)
                .where(ApprovalRecord.org_id == org_id, ApprovalRecord.model_id == model_id)
                .order_by(desc(ApprovalRecord.created_at))
            )
        ).all()
        return [_to_approval_dto(r) for r in rows]


async def create_approval(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    payload: CreateApprovalRequest,
) -> ApprovalDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        dm = await _ensure_model(session, org_id=org_id, project_id=principal.project_id, model_id=model_id)
        rec = ApprovalRecord(
            id=new_uuid7(),
            org_id=org_id,
            model_id=model_id,
            model_revision=dm.head_revision,
            title=payload.title.strip(),
            stage=payload.stage,
            status="pending",
            request_notes=payload.request_notes.strip(),
            requested_by_user_id=user_id,
        )
        session.add(rec)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="collab.approval.requested",
            resource_type="approval",
            resource_id=str(rec.id),
            details={"model_id": str(model_id), "revision": dm.head_revision, "stage": payload.stage},
        )
        await session.flush()
        return _to_approval_dto(rec)


async def decide_approval(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    approval_id: uuid.UUID,
    payload: DecideApprovalRequest,
) -> ApprovalDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = await session.scalar(
            select(ApprovalRecord).where(
                ApprovalRecord.id == approval_id,
                ApprovalRecord.model_id == model_id,
                ApprovalRecord.org_id == org_id,
            )
        )
        if rec is None:
            raise NotFoundError("Approval request not found.", code="APPROVAL_NOT_FOUND")
        if rec.status != "pending":
            raise ConflictError(f"Approval already decided ({rec.status}).", code="APPROVAL_ALREADY_DECIDED")
        rec.status = payload.decision
        rec.decision_notes = payload.decision_notes.strip()
        rec.decided_by_user_id = user_id
        rec.decided_at = datetime.now(UTC)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action=f"collab.approval.{payload.decision}",
            resource_type="approval",
            resource_id=str(rec.id),
            details={"model_id": str(model_id), "revision": rec.model_revision, "stage": rec.stage},
        )
        await session.flush()
        return _to_approval_dto(rec)


# ------------------------------------------------------------------ Document Vault


def _to_doc_dto(rec: DocumentRecord) -> DocumentDTO:
    return DocumentDTO(
        id=rec.id,
        project_id=rec.project_id,
        model_id=rec.model_id,
        title=rec.title,
        category=rec.category,
        filename=rec.filename,
        mime_type=rec.mime_type,
        content_sha256=rec.content_sha256,
        size_bytes=rec.size_bytes,
        version_number=rec.version_number,
        uploaded_by_user_id=rec.uploaded_by_user_id,
        created_at=rec.created_at,
    )


async def list_documents(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
) -> list[DocumentDTO]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(DocumentRecord)
                .where(DocumentRecord.org_id == org_id, DocumentRecord.project_id == principal.project_id)
                .order_by(desc(DocumentRecord.created_at))
                .limit(100)
            )
        ).all()
        return [_to_doc_dto(r) for r in rows]


async def create_document(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    payload: CreateDocumentRequest,
) -> DocumentDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    raw_bytes = payload.content_text.encode("utf-8")
    digest = hashlib.sha256(raw_bytes).hexdigest()
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        prev_ver = await session.scalar(
            select(func.max(DocumentRecord.version_number)).where(
                DocumentRecord.org_id == org_id,
                DocumentRecord.project_id == principal.project_id,
                DocumentRecord.filename == payload.filename,
            )
        )
        rec = DocumentRecord(
            id=new_uuid7(),
            org_id=org_id,
            project_id=principal.project_id,
            model_id=payload.model_id,
            title=payload.title.strip(),
            category=payload.category,
            filename=payload.filename.strip(),
            mime_type=payload.mime_type,
            content_sha256=digest,
            size_bytes=len(raw_bytes),
            version_number=int(prev_ver or 0) + 1,
            content_text=payload.content_text,
            uploaded_by_user_id=user_id,
        )
        session.add(rec)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="document.uploaded",
            resource_type="document",
            resource_id=str(rec.id),
            details={"filename": rec.filename, "version": rec.version_number, "category": rec.category},
        )
        await session.flush()
        return _to_doc_dto(rec)


async def download_document(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    document_id: uuid.UUID,
) -> tuple[str, str, str]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = await session.scalar(
            select(DocumentRecord).where(
                DocumentRecord.id == document_id,
                DocumentRecord.project_id == principal.project_id,
                DocumentRecord.org_id == org_id,
            )
        )
        if rec is None:
            raise NotFoundError("Document not found.", code="DOCUMENT_NOT_FOUND")
        return rec.filename, rec.mime_type, rec.content_text


async def delete_document(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    document_id: uuid.UUID,
) -> None:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        res = await session.execute(
            delete(DocumentRecord).where(
                DocumentRecord.id == document_id,
                DocumentRecord.project_id == principal.project_id,
                DocumentRecord.org_id == org_id,
            )
        )
        if getattr(res, "rowcount", 0) == 0:
            raise NotFoundError("Document not found.", code="DOCUMENT_NOT_FOUND")


# ------------------------------------------------------------------ Contractors (Vendors, RFQs, Progress)


async def list_vendors(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal
) -> list[VendorDTO]:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(VendorRecord)
                .where(VendorRecord.org_id == principal.org_id)
                .order_by(desc(VendorRecord.created_at))
            )
        ).all()
        return [
            VendorDTO(
                id=r.id,
                name=r.name,
                trade=r.trade,
                contact_name=r.contact_name,
                contact_email=r.contact_email,
                phone=r.phone,
                region_code=r.region_code,
                rating=r.rating,
                status=r.status,
                created_at=r.created_at,
            )
            for r in rows
        ]


async def create_vendor(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: OrgPrincipal,
    payload: CreateVendorRequest,
) -> VendorDTO:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = VendorRecord(
            id=new_uuid7(),
            org_id=principal.org_id,
            name=payload.name.strip(),
            trade=payload.trade.strip(),
            contact_name=payload.contact_name.strip(),
            contact_email=payload.contact_email.strip(),
            phone=payload.phone.strip(),
            region_code=payload.region_code.upper(),
            rating=payload.rating,
            status="active",
        )
        session.add(rec)
        await session.flush()
        return VendorDTO(
            id=rec.id,
            name=rec.name,
            trade=rec.trade,
            contact_name=rec.contact_name,
            contact_email=rec.contact_email,
            phone=rec.phone,
            region_code=rec.region_code,
            rating=rec.rating,
            status=rec.status,
            created_at=rec.created_at,
        )


async def delete_vendor(
    factory: async_sessionmaker[AsyncSession], *, principal: OrgPrincipal, vendor_id: uuid.UUID
) -> None:
    ctx = TenantContext(org_id=principal.org_id, user_id=principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        res = await session.execute(
            delete(VendorRecord).where(VendorRecord.id == vendor_id, VendorRecord.org_id == principal.org_id)
        )
        if getattr(res, "rowcount", 0) == 0:
            raise NotFoundError("Vendor not found.", code="VENDOR_NOT_FOUND")


def _to_rfq_dto(r: RFQRecord) -> RFQDTO:
    return RFQDTO(
        id=r.id,
        project_id=r.project_id,
        model_id=r.model_id,
        vendor_id=r.vendor_id,
        title=r.title,
        trade=r.trade,
        status=r.status,
        quoted_amount=float(r.quoted_amount) if r.quoted_amount is not None else None,
        currency=r.currency,
        due_date=r.due_date,
        notes=r.notes,
        created_at=r.created_at,
    )


async def list_rfqs(
    factory: async_sessionmaker[AsyncSession], *, principal: ProjectPrincipal
) -> list[RFQDTO]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(RFQRecord)
                .where(RFQRecord.org_id == org_id, RFQRecord.project_id == principal.project_id)
                .order_by(desc(RFQRecord.created_at))
            )
        ).all()
        return [_to_rfq_dto(r) for r in rows]


async def create_rfq(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    payload: CreateRFQRequest,
) -> RFQDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = RFQRecord(
            id=new_uuid7(),
            org_id=org_id,
            project_id=principal.project_id,
            model_id=payload.model_id,
            vendor_id=payload.vendor_id,
            title=payload.title.strip(),
            trade=payload.trade.strip(),
            status="draft",
            currency=payload.currency.upper(),
            due_date=payload.due_date,
            notes=payload.notes.strip(),
            created_by_user_id=user_id,
        )
        session.add(rec)
        await session.flush()
        return _to_rfq_dto(rec)


async def update_rfq(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    rfq_id: uuid.UUID,
    payload: UpdateRFQRequest,
) -> RFQDTO:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = await session.scalar(
            select(RFQRecord).where(
                RFQRecord.id == rfq_id,
                RFQRecord.project_id == principal.project_id,
                RFQRecord.org_id == org_id,
            )
        )
        if rec is None:
            raise NotFoundError("RFQ not found.", code="RFQ_NOT_FOUND")
        if payload.status is not None:
            rec.status = payload.status
        if payload.vendor_id is not None:
            rec.vendor_id = payload.vendor_id
        if payload.quoted_amount is not None:
            rec.quoted_amount = Decimal(f"{payload.quoted_amount:.4f}")
        if payload.notes is not None:
            rec.notes = payload.notes.strip()
        await session.flush()
        return _to_rfq_dto(rec)


async def list_progress_updates(
    factory: async_sessionmaker[AsyncSession], *, principal: ProjectPrincipal
) -> list[ProgressUpdateDTO]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(ProgressUpdateRecord)
                .where(
                    ProgressUpdateRecord.org_id == org_id,
                    ProgressUpdateRecord.project_id == principal.project_id,
                )
                .order_by(desc(ProgressUpdateRecord.reported_at))
                .limit(100)
            )
        ).all()
        return [
            ProgressUpdateDTO(
                id=r.id,
                project_id=r.project_id,
                model_id=r.model_id,
                wbs_code=r.wbs_code,
                task_name=r.task_name,
                percent_complete=r.percent_complete,
                status=r.status,
                notes=r.notes,
                reported_by_user_id=r.reported_by_user_id,
                reported_at=r.reported_at,
            )
            for r in rows
        ]


async def create_progress_update(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    payload: CreateProgressUpdateRequest,
) -> ProgressUpdateDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = ProgressUpdateRecord(
            id=new_uuid7(),
            org_id=org_id,
            project_id=principal.project_id,
            model_id=payload.model_id,
            wbs_code=payload.wbs_code.strip(),
            task_name=payload.task_name.strip(),
            percent_complete=payload.percent_complete,
            status=payload.status,
            notes=payload.notes.strip(),
            reported_by_user_id=user_id,
        )
        session.add(rec)
        await session.flush()
        return ProgressUpdateDTO(
            id=rec.id,
            project_id=rec.project_id,
            model_id=rec.model_id,
            wbs_code=rec.wbs_code,
            task_name=rec.task_name,
            percent_complete=rec.percent_complete,
            status=rec.status,
            notes=rec.notes,
            reported_by_user_id=rec.reported_by_user_id,
            reported_at=rec.reported_at,
        )
