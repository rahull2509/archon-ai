"""Design model persistence, transactional command commit, undo/redo, and revision service."""

from __future__ import annotations

import json
import uuid
from typing import Any

from geoalchemy2.elements import WKTElement
from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_api.core.db.tenancy import TenantContext, tenant_transaction
from archon_api.core.errors import ConflictError, NotFoundError, ValidationProblemError
from archon_api.core.ids import new_uuid7
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.design.command_planner import plan_command
from archon_api.modules.design.models import (
    ChangesetRecord,
    DesignLevelRow,
    DesignModel,
    DesignRoomRow,
    DesignWallRow,
    NamedVersionRecord,
    RevisionRecord,
    SnapshotRecord,
)
from archon_api.modules.design.schemas import (
    CommandExecutionResponse,
    CommandType,
    DerivedPlotDTO,
    DerivedRoomDTO,
    DerivedSummaryDTO,
    DesignModelStateResponse,
    DesignModelSummary,
    NamedVersionResponse,
    RevisionResponse,
    ValidationIssueDTO,
)
from archon_api.modules.platform.models import OutboxEvent
from archon_api.modules.tenancy.api import ProjectPrincipal
from archon_cbm import (
    BuildingModel,
    ChangeSet,
    EntityKind,
    apply_changeset,
    content_hash,
    invert_changeset,
    new_id,
)
from archon_cbm.entities import (
    Appearance,
    AssemblyLayer,
    Building,
    LayerFunction,
    Level,
    Material,
    MaterialCategory,
    Plot,
    Setbacks,
    Site,
    WallAssembly,
)
from archon_cbm.model import ModelMetadata
from archon_cbm.primitives import Polygon2D
from archon_geometry import DerivedModel, GeometryValidationReport, derive, validate_geometry

SNAPSHOT_INTERVAL = 50


def _to_derived_dto(derived: DerivedModel) -> DerivedSummaryDTO:
    plot = derived.plot
    rooms_dto: dict[str, DerivedRoomDTO] = {}
    for dl in derived.levels.values():
        for rid, rt in dl.rooms.items():
            rooms_dto[rid] = DerivedRoomDTO(
                room_id=rid,
                level_id=rt.level_id,
                area_mm2=rt.area_mm2,
                area_m2=rt.area_m2,
                perimeter_mm=rt.perimeter_mm,
                min_width_mm=rt.min_width_mm,
                net_outer_ring=[[p[0], p[1]] for p in rt.net_rings[0]],
                adjacent_room_ids=list(rt.adjacent_room_ids),
                connected_room_ids=list(rt.connected_room_ids),
            )
    return DerivedSummaryDTO(
        plot=DerivedPlotDTO(
            area_mm2=plot.area_mm2,
            area_m2=plot.area_m2,
            perimeter_mm=plot.perimeter_mm,
            buildable_area_mm2=plot.buildable_area_mm2,
            buildable_area_m2=plot.buildable_area_m2,
            buildable_outer_ring=[[p[0], p[1]] for p in plot.buildable_rings[0]],
        ),
        rooms=rooms_dto,
    )


def _to_issues_dto(report: GeometryValidationReport) -> list[ValidationIssueDTO]:
    return [
        ValidationIssueDTO(
            code=i.code.value,
            severity="error" if i.severity.value == "error" else "warning",
            entity_id=i.entity_id,
            message=i.message,
            related_ids=list(i.related_ids),
            source_code=i.source_code,
        )
        for i in report.issues
    ]


async def _sync_entity_projections(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    db_model_id: uuid.UUID,
    cbm: BuildingModel,
    derived: DerivedModel,
) -> None:
    """Keep indexed ``design.levels``, ``design.walls`` (PostGIS), and ``design.rooms`` in sync."""
    await session.execute(delete(DesignWallRow).where(DesignWallRow.model_id == db_model_id))
    await session.execute(delete(DesignRoomRow).where(DesignRoomRow.model_id == db_model_id))
    await session.execute(delete(DesignLevelRow).where(DesignLevelRow.model_id == db_model_id))

    for lv in cbm.levels.values():
        session.add(
            DesignLevelRow(
                org_id=org_id,
                model_id=db_model_id,
                entity_id=lv.id,
                building_entity_id=lv.building_id,
                name=lv.name,
                idx=lv.index,
                elevation_mm=lv.elevation_mm,
                height_mm=lv.height_mm,
                default_wall_height_mm=lv.default_wall_height_mm,
            )
        )

    for w in cbm.walls.values():
        a = cbm.wall_joints[w.start_joint_id].position
        b = cbm.wall_joints[w.end_joint_id].position
        session.add(
            DesignWallRow(
                org_id=org_id,
                model_id=db_model_id,
                entity_id=w.id,
                level_entity_id=w.level_id,
                start_joint_entity_id=w.start_joint_id,
                end_joint_entity_id=w.end_joint_id,
                kind=w.kind.value,
                thickness_mm=w.thickness_mm,
                height_mm=w.height_mm,
                centerline=WKTElement(f"LINESTRING({a.x} {a.y}, {b.x} {b.y})", srid=0),
            )
        )

    for r in cbm.rooms.values():
        dl = derived.levels.get(r.level_id)
        rt = dl.rooms.get(r.id) if dl is not None else None
        session.add(
            DesignRoomRow(
                org_id=org_id,
                model_id=db_model_id,
                entity_id=r.id,
                level_entity_id=r.level_id,
                name=r.name,
                function=r.function.value,
                boundary_mode=r.boundary_mode.value,
                area_mm2=rt.area_mm2 if rt is not None else None,
                perimeter_mm=rt.perimeter_mm if rt is not None else None,
            )
        )


async def _undo_redo_flags(session: AsyncSession, model_id: uuid.UUID) -> tuple[bool, bool]:
    revs = list(
        (
            await session.scalars(
                select(RevisionRecord)
                .where(RevisionRecord.model_id == model_id)
                .order_by(desc(RevisionRecord.number))
                .limit(20)
            )
        ).all()
    )
    can_undo = any(r.number > 0 and r.command_type != "undo" for r in revs)
    can_redo = bool(revs and revs[0].command_type == "undo")
    return can_undo, can_redo


async def create_design_model(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    name: str,
    plot_width_mm: int,
    plot_depth_mm: int,
    true_north_deg: float,
) -> DesignModelStateResponse:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    project_id = principal.project_id

    db_model_id = new_uuid7()
    model_entity_id = new_id(EntityKind.MODEL)
    site_id = new_id(EntityKind.SITE)
    plot_id = new_id(EntityKind.PLOT)
    bld_id = new_id(EntityKind.BUILDING)
    lvl_id = new_id(EntityKind.LEVEL)

    mat_stucco_id = new_id(EntityKind.MATERIAL)
    mat_gypsum_id = new_id(EntityKind.MATERIAL)
    mat_oak_id = new_id(EntityKind.MATERIAL)
    mat_tile_id = new_id(EntityKind.MATERIAL)
    mat_concrete_id = new_id(EntityKind.MATERIAL)
    mat_slate_id = new_id(EntityKind.MATERIAL)
    asm_ext_id = new_id(EntityKind.WALL_ASSEMBLY)
    asm_int_id = new_id(EntityKind.WALL_ASSEMBLY)

    default_materials = {
        mat_stucco_id: Material(
            id=mat_stucco_id,
            name="Warm White Stucco",
            category=MaterialCategory.PLASTER,
            appearance=Appearance(base_color="#EDEBE4", roughness=0.82, metalness=0.0),
        ),
        mat_gypsum_id: Material(
            id=mat_gypsum_id,
            name="Interior Matte Gypsum",
            category=MaterialCategory.GYPSUM,
            appearance=Appearance(base_color="#F5F5F0", roughness=0.9, metalness=0.0),
        ),
        mat_oak_id: Material(
            id=mat_oak_id,
            name="Natural Oak Flooring",
            category=MaterialCategory.TIMBER,
            appearance=Appearance(base_color="#B88B5A", roughness=0.62, metalness=0.0),
        ),
        mat_tile_id: Material(
            id=mat_tile_id,
            name="Porcelain Stone Tile",
            category=MaterialCategory.TILE,
            appearance=Appearance(base_color="#CBD2D9", roughness=0.35, metalness=0.05),
        ),
        mat_concrete_id: Material(
            id=mat_concrete_id,
            name="Architectural Concrete",
            category=MaterialCategory.CONCRETE,
            appearance=Appearance(base_color="#9AA5B1", roughness=0.88, metalness=0.02),
        ),
        mat_slate_id: Material(
            id=mat_slate_id,
            name="Charcoal Slate Roof",
            category=MaterialCategory.STONE,
            appearance=Appearance(base_color="#3E4C59", roughness=0.72, metalness=0.08),
        ),
    }
    default_assemblies = {
        asm_ext_id: WallAssembly(
            id=asm_ext_id,
            name="Exterior Stucco Masonry",
            layers=[
                AssemblyLayer(
                    material_id=mat_stucco_id,
                    thickness_mm=20,
                    function=LayerFunction.FINISH_EXTERIOR,
                ),
                AssemblyLayer(
                    material_id=mat_concrete_id,
                    thickness_mm=160,
                    function=LayerFunction.STRUCTURE,
                ),
                AssemblyLayer(
                    material_id=mat_gypsum_id,
                    thickness_mm=20,
                    function=LayerFunction.FINISH_INTERIOR,
                ),
            ],
        ),
        asm_int_id: WallAssembly(
            id=asm_int_id,
            name="Interior Painted Partition",
            layers=[
                AssemblyLayer(
                    material_id=mat_gypsum_id,
                    thickness_mm=150,
                    function=LayerFunction.STRUCTURE,
                ),
            ],
        ),
    }

    cbm = BuildingModel(
        model_id=model_entity_id,
        project_id=str(project_id),
        revision=0,
        metadata=ModelMetadata(name=name),
        materials=default_materials,
        wall_assemblies=default_assemblies,
        site=Site(
            id=site_id,
            name=f"{name} Site",
            true_north_deg=true_north_deg,
            plot=Plot(
                id=plot_id,
                boundary=Polygon2D.from_coords(
                    [(0, 0), (plot_width_mm, 0), (plot_width_mm, plot_depth_mm), (0, plot_depth_mm)]
                ),
                setbacks=Setbacks(
                    front_edge_index=0,
                    front_mm=min(3000, plot_depth_mm // 6),
                    rear_mm=min(1500, plot_depth_mm // 8),
                    left_mm=min(1000, plot_width_mm // 8),
                    right_mm=min(1000, plot_width_mm // 8),
                ),
                road_edge_indices=[0],
            ),
        ),
        buildings={bld_id: Building(id=bld_id, site_id=site_id, name=name)},
        levels={
            lvl_id: Level(
                id=lvl_id,
                building_id=bld_id,
                name="Ground Floor",
                index=0,
                elevation_mm=0,
                height_mm=3200,
                default_wall_height_mm=3000,
            )
        },
    )
    derived = derive(cbm)
    report = validate_geometry(cbm, derived=derived)
    doc = cbm.model_dump(mode="json")
    ch = content_hash(cbm)
    size_bytes = len(json.dumps(doc).encode("utf-8"))

    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        row = DesignModel(
            id=db_model_id,
            org_id=org_id,
            project_id=project_id,
            model_entity_id=model_entity_id,
            name=name,
            schema_version=cbm.schema_version,
            head_revision=0,
            content_hash=ch,
            status="active",
            origin_kind="user",
            document=doc,
            created_by_user_id=user_id,
        )
        session.add(row)
        await session.flush()

        rev0 = RevisionRecord(
            org_id=org_id,
            model_id=db_model_id,
            number=0,
            parent_number=None,
            command_id=f"init-{db_model_id}",
            command_type="init_model",
            summary="Initialize design model",
            author_user_id=user_id,
            author_kind="user",
            content_hash=ch,
        )
        session.add(rev0)
        await session.flush()

        session.add(
            SnapshotRecord(
                revision_id=rev0.id,
                org_id=org_id,
                document=doc,
                content_hash=ch,
                size_bytes=size_bytes,
            )
        )
        await _sync_entity_projections(
            session, org_id=org_id, db_model_id=db_model_id, cbm=cbm, derived=derived
        )
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="design_model.created",
            resource_type="design_model",
            resource_id=str(db_model_id),
            details={"name": name, "model_entity_id": model_entity_id},
        )
        await session.flush()
        summary = DesignModelSummary.model_validate(row)

    return DesignModelStateResponse(
        summary=summary,
        document=doc,
        derived=_to_derived_dto(derived),
        validation_issues=_to_issues_dto(report),
        can_undo=False,
        can_redo=False,
    )


async def list_design_models(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
) -> list[DesignModelSummary]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(DesignModel)
                .where(DesignModel.org_id == org_id, DesignModel.project_id == principal.project_id)
                .order_by(desc(DesignModel.updated_at))
            )
        ).all()
        return [DesignModelSummary.model_validate(r) for r in rows]


async def get_design_model(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> DesignModelStateResponse:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        row = await session.scalar(
            select(DesignModel).where(
                DesignModel.id == model_id,
                DesignModel.org_id == org_id,
                DesignModel.project_id == principal.project_id,
            )
        )
        if row is None:
            raise NotFoundError("Design model not found.", code="DESIGN_MODEL_NOT_FOUND")
        cbm = BuildingModel.model_validate(row.document)
        derived = derive(cbm)
        report = validate_geometry(cbm, derived=derived)
        can_undo, can_redo = await _undo_redo_flags(session, row.id)
        return DesignModelStateResponse(
            summary=DesignModelSummary.model_validate(row),
            document=row.document,
            derived=_to_derived_dto(derived),
            validation_issues=_to_issues_dto(report),
            can_undo=can_undo,
            can_redo=can_redo,
        )


async def _commit_changeset_in_tx(
    session: AsyncSession,
    *,
    row: DesignModel,
    cbm: BuildingModel,
    changeset: ChangeSet,
    command_id: str,
    command_type: str,
    user_id: uuid.UUID,
) -> CommandExecutionResponse:
    next_cbm = apply_changeset(cbm, changeset)
    derived = derive(next_cbm)
    report = validate_geometry(next_cbm, derived=derived)
    if not report.ok:
        raise ValidationProblemError(
            "Command produced invalid building geometry.",
            code="MODEL_INVALID",
            issues=[i.model_dump() for i in _to_issues_dto(report)],
        )

    doc = next_cbm.model_dump(mode="json")
    ch = content_hash(next_cbm)
    cs_dump = changeset.model_dump(mode="json")
    touched = sorted({op.id for op in changeset.ops})

    rev = RevisionRecord(
        org_id=row.org_id,
        model_id=row.id,
        number=next_cbm.revision,
        parent_number=cbm.revision,
        command_id=command_id,
        command_type=command_type,
        summary=changeset.summary,
        author_user_id=user_id,
        author_kind="user",
        content_hash=ch,
    )
    session.add(rev)
    await session.flush()

    session.add(
        ChangesetRecord(
            revision_id=rev.id,
            org_id=row.org_id,
            ops=cs_dump["ops"],
            op_count=len(changeset.ops),
            touched_ids=touched,
        )
    )
    if next_cbm.revision % SNAPSHOT_INTERVAL == 0:
        session.add(
            SnapshotRecord(
                revision_id=rev.id,
                org_id=row.org_id,
                document=doc,
                content_hash=ch,
                size_bytes=len(json.dumps(doc).encode("utf-8")),
            )
        )

    row.head_revision = next_cbm.revision
    row.content_hash = ch
    row.document = doc
    await _sync_entity_projections(
        session, org_id=row.org_id, db_model_id=row.id, cbm=next_cbm, derived=derived
    )
    session.add(
        OutboxEvent(
            org_id=row.org_id,
            aggregate_type="design_model",
            aggregate_id=str(row.id),
            event_type="design.model.changed",
            payload={"model_id": str(row.id), "revision": next_cbm.revision, "touched_ids": touched},
        )
    )
    await record_audit_event(
        session,
        org_id=row.org_id,
        actor_user_id=user_id,
        actor_kind="user",
        action=f"design.{command_type}",
        resource_type="design_model",
        resource_id=str(row.id),
        details={"revision": next_cbm.revision, "op_count": len(changeset.ops)},
    )
    await session.flush()
    can_undo, can_redo = await _undo_redo_flags(session, row.id)

    return CommandExecutionResponse(
        revision=next_cbm.revision,
        content_hash=ch,
        changeset=cs_dump,
        document=doc,
        derived=_to_derived_dto(derived),
        validation_issues=_to_issues_dto(report),
        can_undo=can_undo,
        can_redo=can_redo,
    )


async def execute_command(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    command_id: str,
    command_type: CommandType,
    base_revision: int,
    payload: dict[str, Any],
) -> CommandExecutionResponse:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)

    async with tenant_transaction(factory, ctx) as session:
        row = await session.scalar(
            select(DesignModel)
            .where(
                DesignModel.id == model_id,
                DesignModel.org_id == org_id,
                DesignModel.project_id == principal.project_id,
            )
            .with_for_update()
        )
        if row is None:
            raise NotFoundError("Design model not found.", code="DESIGN_MODEL_NOT_FOUND")

        # Idempotent replay check
        existing_rev = await session.scalar(
            select(RevisionRecord).where(
                RevisionRecord.model_id == model_id, RevisionRecord.command_id == command_id
            )
        )
        if existing_rev is not None:
            cbm = BuildingModel.model_validate(row.document)
            derived = derive(cbm)
            report = validate_geometry(cbm, derived=derived)
            cs_rec = await session.get(ChangesetRecord, existing_rev.id)
            can_undo, can_redo = await _undo_redo_flags(session, row.id)
            return CommandExecutionResponse(
                revision=existing_rev.number,
                content_hash=existing_rev.content_hash,
                changeset={"changeset_id": command_id, "ops": cs_rec.ops if cs_rec else []},
                document=row.document,
                derived=_to_derived_dto(derived),
                validation_issues=_to_issues_dto(report),
                can_undo=can_undo,
                can_redo=can_redo,
            )

        if base_revision != row.head_revision:
            raise ConflictError(
                f"Stale revision {base_revision}; current head is {row.head_revision}. Reload and retry.",
                code="REVISION_CONFLICT",
            )

        cbm = BuildingModel.model_validate(row.document)
        changeset = plan_command(cbm, command_type=command_type, payload=payload, command_id=command_id)
        return await _commit_changeset_in_tx(
            session,
            row=row,
            cbm=cbm,
            changeset=changeset,
            command_id=command_id,
            command_type=command_type,
            user_id=user_id,
        )


async def undo_last_revision(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> CommandExecutionResponse:
    """Undo the latest non-undone ChangeSet as a new append-only revision."""
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)

    async with tenant_transaction(factory, ctx) as session:
        row = await session.scalar(
            select(DesignModel)
            .where(
                DesignModel.id == model_id,
                DesignModel.org_id == org_id,
                DesignModel.project_id == principal.project_id,
            )
            .with_for_update()
        )
        if row is None:
            raise NotFoundError("Design model not found.", code="DESIGN_MODEL_NOT_FOUND")
        if row.head_revision == 0:
            raise ConflictError("Nothing to undo at revision 0.", code="NOTHING_TO_UNDO")

        head_rev = await session.scalar(
            select(RevisionRecord).where(
                RevisionRecord.model_id == model_id, RevisionRecord.number == row.head_revision
            )
        )
        if head_rev is None:
            raise ConflictError("Head revision record missing.", code="NOTHING_TO_UNDO")
        cs_rec = await session.get(ChangesetRecord, head_rev.id)
        if cs_rec is None:
            raise ConflictError("No changeset available to undo.", code="NOTHING_TO_UNDO")

        original_cs = ChangeSet(
            changeset_id=head_rev.command_id,
            base_revision=head_rev.number - 1,
            summary=head_rev.summary,
            command_type=head_rev.command_type,
            ops=cs_rec.ops,  # type: ignore[arg-type]
        )
        undo_cmd_id = f"undo-{new_uuid7()}"
        inverse_cs = invert_changeset(original_cs, changeset_id=undo_cmd_id)
        cbm = BuildingModel.model_validate(row.document)
        return await _commit_changeset_in_tx(
            session,
            row=row,
            cbm=cbm,
            changeset=inverse_cs,
            command_id=undo_cmd_id,
            command_type="undo",
            user_id=user_id,
        )


async def redo_last_undo(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> CommandExecutionResponse:
    """Redo by inverting an immediately preceding ``undo`` revision as a new revision."""
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)

    async with tenant_transaction(factory, ctx) as session:
        row = await session.scalar(
            select(DesignModel)
            .where(
                DesignModel.id == model_id,
                DesignModel.org_id == org_id,
                DesignModel.project_id == principal.project_id,
            )
            .with_for_update()
        )
        if row is None:
            raise NotFoundError("Design model not found.", code="DESIGN_MODEL_NOT_FOUND")
        head_rev = await session.scalar(
            select(RevisionRecord).where(
                RevisionRecord.model_id == model_id, RevisionRecord.number == row.head_revision
            )
        )
        if head_rev is None or head_rev.command_type != "undo":
            raise ConflictError("Latest revision is not an undo; nothing to redo.", code="NOTHING_TO_REDO")
        cs_rec = await session.get(ChangesetRecord, head_rev.id)
        if cs_rec is None:
            raise ConflictError("No undo changeset found.", code="NOTHING_TO_REDO")

        undo_cs = ChangeSet(
            changeset_id=head_rev.command_id,
            base_revision=head_rev.number - 1,
            summary=head_rev.summary,
            command_type="undo",
            ops=cs_rec.ops,  # type: ignore[arg-type]
        )
        redo_cmd_id = f"redo-{new_uuid7()}"
        redo_cs = invert_changeset(undo_cs, changeset_id=redo_cmd_id, summary=f"Redo: {head_rev.summary}")
        cbm = BuildingModel.model_validate(row.document)
        return await _commit_changeset_in_tx(
            session,
            row=row,
            cbm=cbm,
            changeset=redo_cs,
            command_id=redo_cmd_id,
            command_type="redo",
            user_id=user_id,
        )


async def list_revisions(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> list[RevisionResponse]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = (
            await session.scalars(
                select(RevisionRecord)
                .where(RevisionRecord.org_id == org_id, RevisionRecord.model_id == model_id)
                .order_by(desc(RevisionRecord.number))
                .limit(100)
            )
        ).all()
        return [RevisionResponse.model_validate(r) for r in rows]


async def create_named_version(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    label: str,
) -> NamedVersionResponse:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        row = await session.scalar(
            select(DesignModel).where(
                DesignModel.id == model_id,
                DesignModel.org_id == org_id,
                DesignModel.project_id == principal.project_id,
            )
        )
        if row is None:
            raise NotFoundError("Design model not found.", code="DESIGN_MODEL_NOT_FOUND")
        rev = await session.scalar(
            select(RevisionRecord).where(
                RevisionRecord.model_id == model_id, RevisionRecord.number == row.head_revision
            )
        )
        if rev is None:
            raise NotFoundError("Head revision not found.", code="REVISION_NOT_FOUND")

        if await session.get(SnapshotRecord, rev.id) is None:
            session.add(
                SnapshotRecord(
                    revision_id=rev.id,
                    org_id=org_id,
                    document=row.document,
                    content_hash=row.content_hash,
                    size_bytes=len(json.dumps(row.document).encode("utf-8")),
                )
            )
        nv = NamedVersionRecord(
            org_id=org_id,
            model_id=model_id,
            revision_id=rev.id,
            label=label,
            created_by_user_id=user_id,
        )
        session.add(nv)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="design.named_version_created",
            resource_type="design_model",
            resource_id=str(model_id),
            details={"label": label, "revision": row.head_revision},
        )
        await session.flush()
        return NamedVersionResponse.model_validate(nv)
