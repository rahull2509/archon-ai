"""Phase 8 Interoperability (DXF, IFC4 export/import, PDF sheet) & Revision Visual Diff service."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_api.core.db.tenancy import TenantContext, tenant_transaction
from archon_api.core.errors import BadRequestError, NotFoundError
from archon_api.core.ids import new_uuid7
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.design.models import (
    ChangesetRecord,
    DesignModel,
    RevisionRecord,
    SnapshotRecord,
)
from archon_api.modules.design.service import SNAPSHOT_INTERVAL, _sync_entity_projections
from archon_api.modules.projects.models import Project
from archon_api.modules.tenancy.api import ProjectPrincipal
from archon_api.modules.workflows.models import ApprovalRecord
from archon_api.modules.workflows.schemas import ImportIFC4Response
from archon_cbm import BuildingModel, ChangeSet, apply_changeset, content_hash
from archon_geometry import derive
from archon_interop import (
    compute_visual_diff,
    export_model_to_dxf,
    export_model_to_ifc4,
    export_model_to_pdf_sheet,
    import_ifc4_to_changeset,
)


async def _reconstruct_revision(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    dm: DesignModel,
    target_rev: int,
) -> BuildingModel:
    if target_rev == dm.head_revision:
        return BuildingModel.model_validate(dm.document)
    if target_rev < 0 or target_rev > dm.head_revision:
        raise BadRequestError(
            f"Revision {target_rev} out of range [0..{dm.head_revision}].",
            code="INVALID_REVISION",
        )

    # Find latest snapshot at or before target_rev
    snap_row = (
        await session.execute(
            select(RevisionRecord.number, SnapshotRecord.document)
            .join(SnapshotRecord, SnapshotRecord.revision_id == RevisionRecord.id)
            .where(
                RevisionRecord.org_id == org_id,
                RevisionRecord.model_id == dm.id,
                RevisionRecord.number <= target_rev,
            )
            .order_by(desc(RevisionRecord.number))
            .limit(1)
        )
    ).first()

    if snap_row is None:
        raise BadRequestError("No base snapshot found to reconstruct revision.", code="SNAPSHOT_MISSING")

    base_rev: int = int(snap_row[0])
    cur = BuildingModel.model_validate(snap_row[1])
    if base_rev == target_rev:
        return cur

    # Replay changesets forward from base_rev + 1 .. target_rev
    cs_rows = (
        await session.execute(
            select(
                RevisionRecord.number,
                RevisionRecord.summary,
                RevisionRecord.command_type,
                ChangesetRecord.ops,
            )
            .join(ChangesetRecord, ChangesetRecord.revision_id == RevisionRecord.id)
            .where(
                RevisionRecord.org_id == org_id,
                RevisionRecord.model_id == dm.id,
                RevisionRecord.number > base_rev,
                RevisionRecord.number <= target_rev,
            )
            .order_by(RevisionRecord.number)
        )
    ).all()

    for rev_num, summary, cmd_type, ops in cs_rows:
        cs = ChangeSet.model_validate(
            {
                "changeset_id": f"replay_{rev_num}",
                "base_revision": cur.revision,
                "summary": summary,
                "command_type": cmd_type,
                "ops": ops,
            }
        )
        cur = apply_changeset(cur, cs)
    return cur


async def get_revision_visual_diff(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    from_rev: int,
    to_rev: int,
) -> dict[str, Any]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        dm = await session.scalar(
            select(DesignModel).where(
                DesignModel.id == model_id,
                DesignModel.project_id == principal.project_id,
                DesignModel.org_id == org_id,
            )
        )
        if dm is None:
            raise NotFoundError("Design model not found.", code="MODEL_NOT_FOUND")
        before = await _reconstruct_revision(session, org_id=org_id, dm=dm, target_rev=from_rev)
        after = await _reconstruct_revision(session, org_id=org_id, dm=dm, target_rev=to_rev)
        return compute_visual_diff(before, after).model_dump(mode="json")


async def export_model_dxf(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    level_id: str | None = None,
) -> tuple[str, str]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        dm = await session.scalar(
            select(DesignModel).where(
                DesignModel.id == model_id,
                DesignModel.project_id == principal.project_id,
                DesignModel.org_id == org_id,
            )
        )
        if dm is None:
            raise NotFoundError("Design model not found.", code="MODEL_NOT_FOUND")
        cbm = BuildingModel.model_validate(dm.document)
        dxf_text = export_model_to_dxf(cbm, level_id=level_id)
        return f"archon-rev{dm.head_revision}.dxf", dxf_text


async def export_model_ifc4(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> tuple[str, str]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        dm = await session.scalar(
            select(DesignModel).where(
                DesignModel.id == model_id,
                DesignModel.project_id == principal.project_id,
                DesignModel.org_id == org_id,
            )
        )
        if dm is None:
            raise NotFoundError("Design model not found.", code="MODEL_NOT_FOUND")
        cbm = BuildingModel.model_validate(dm.document)
        ifc_text = export_model_to_ifc4(cbm)
        return f"archon-rev{dm.head_revision}.ifc", ifc_text


async def export_model_pdf_sheet(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    level_id: str | None = None,
) -> tuple[str, bytes]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        dm = await session.scalar(
            select(DesignModel).where(
                DesignModel.id == model_id,
                DesignModel.project_id == principal.project_id,
                DesignModel.org_id == org_id,
            )
        )
        if dm is None:
            raise NotFoundError("Design model not found.", code="MODEL_NOT_FOUND")
        proj = await session.scalar(
            select(Project).where(Project.id == principal.project_id, Project.org_id == org_id)
        )
        approved = await session.scalar(
            select(ApprovalRecord).where(
                ApprovalRecord.org_id == org_id,
                ApprovalRecord.model_id == model_id,
                ApprovalRecord.model_revision == dm.head_revision,
                ApprovalRecord.status == "approved",
            )
        )
        status_stamp = (
            f"APPROVED ({approved.stage.upper()})"
            if approved is not None
            else "PRELIMINARY - NOT FOR CONSTRUCTION"
        )
        cbm = BuildingModel.model_validate(dm.document)
        pdf_bytes = export_model_to_pdf_sheet(
            cbm,
            level_id=level_id,
            project_name=proj.name if proj else "ARCHON AI Project",
            approval_status=status_stamp,
        )
        return f"archon-sheet-rev{dm.head_revision}.pdf", pdf_bytes


async def import_model_ifc4(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    filename: str,
    ifc_content: str,
    level_id: str | None = None,
) -> ImportIFC4Response:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        dm = await session.scalar(
            select(DesignModel)
            .where(
                DesignModel.id == model_id,
                DesignModel.project_id == principal.project_id,
                DesignModel.org_id == org_id,
            )
            .with_for_update()
        )
        if dm is None:
            raise NotFoundError("Design model not found.", code="MODEL_NOT_FOUND")

        current = BuildingModel.model_validate(dm.document)
        try:
            imp = import_ifc4_to_changeset(current, ifc_text=ifc_content, level_id=level_id)
        except ValueError as exc:
            raise BadRequestError(str(exc), code="INVALID_IFC4") from exc

        updated = apply_changeset(current, imp.changeset)
        next_rev = dm.head_revision + 1
        doc: dict[str, Any] = updated.model_dump(mode="json")
        doc["revision"] = next_rev
        updated = BuildingModel.model_validate(doc)
        new_hash = content_hash(updated)

        rev_id = new_uuid7()
        session.add(
            RevisionRecord(
                id=rev_id,
                org_id=org_id,
                model_id=model_id,
                number=next_rev,
                parent_number=dm.head_revision,
                command_id=f"ifc4-import-{rev_id.hex}",
                command_type="import_ifc4",
                summary=f"Imported IFC4 '{filename}' ({imp.imported_walls} walls)",
                author_user_id=user_id,
                author_kind="user",
                content_hash=new_hash,
            )
        )
        await session.flush()

        cs_json = imp.changeset.model_dump(mode="json")
        session.add(
            ChangesetRecord(
                revision_id=rev_id,
                org_id=org_id,
                ops=cs_json["ops"],
                op_count=len(cs_json["ops"]),
                touched_ids=sorted({op["id"] for op in cs_json["ops"]}),
            )
        )
        if next_rev % SNAPSHOT_INTERVAL == 0:
            session.add(
                SnapshotRecord(
                    revision_id=rev_id,
                    org_id=org_id,
                    document=doc,
                    content_hash=new_hash,
                    size_bytes=len(json.dumps(doc).encode("utf-8")),
                )
            )
        dm.head_revision = next_rev
        dm.content_hash = new_hash
        dm.document = doc
        await _sync_entity_projections(
            session, org_id=org_id, db_model_id=model_id, cbm=updated, derived=derive(updated)
        )
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="interop.ifc4.imported",
            resource_type="design_model",
            resource_id=str(model_id),
            details={"filename": filename, "walls": imp.imported_walls, "revision": next_rev},
        )
        await session.flush()

        return ImportIFC4Response(
            imported_walls=imp.imported_walls,
            imported_doors=imp.imported_doors,
            imported_windows=imp.imported_windows,
            imported_rooms=imp.imported_rooms,
            warnings=imp.warnings,
            model_revision=next_rev,
            content_hash=new_hash,
            document=doc,
        )
