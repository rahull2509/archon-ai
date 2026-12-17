"""Phase 6 intelligence services: Performance Analysis, What-If, Optimization, Extraction & Design Memory."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_ai import (
    WhatIfScenario,
    extract_plan_from_svg,
    optimize_model_performance,
    run_full_performance_analysis,
    simulate_what_if,
)
from archon_api.core.db.tenancy import TenantContext, tenant_transaction
from archon_api.core.errors import BadRequestError, NotFoundError
from archon_api.core.ids import new_uuid7
from archon_api.modules.ai.models import AIAnalysisRecord, AIDesignMemory, AIProposal, AIRun
from archon_api.modules.ai.schemas import (
    AnalysisRecordResponse,
    DesignMemoryDTO,
    ExtractPlanResponse,
)
from archon_api.modules.ai.service import _serialize_run
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.design.models import DesignModel
from archon_api.modules.tenancy.api import ProjectPrincipal
from archon_cbm import BuildingModel


async def _load_model_doc(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> tuple[BuildingModel, int, str]:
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
        return BuildingModel.model_validate(dm.document), dm.head_revision, dm.content_hash


async def run_and_store_analysis(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
) -> AnalysisRecordResponse:
    cbm, rev, ch = await _load_model_doc(factory, principal=principal, model_id=model_id)
    report = run_full_performance_analysis(cbm)

    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        rec = AIAnalysisRecord(
            id=new_uuid7(),
            org_id=org_id,
            model_id=model_id,
            model_revision=rev,
            content_hash=ch,
            overall_score=report.overall_performance_score,
            report=report.model_dump(mode="json"),
            created_by_user_id=user_id,
        )
        session.add(rec)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="ai.analysis.executed",
            resource_type="ai_analysis",
            resource_id=str(rec.id),
            details={"model_id": str(model_id), "overall_score": report.overall_performance_score},
        )
        await session.flush()
        return AnalysisRecordResponse.model_validate(rec)


async def list_analyses(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    limit: int = 10,
) -> list[AnalysisRecordResponse]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = list(
            (
                await session.scalars(
                    select(AIAnalysisRecord)
                    .where(AIAnalysisRecord.org_id == org_id, AIAnalysisRecord.model_id == model_id)
                    .order_by(desc(AIAnalysisRecord.created_at))
                    .limit(limit)
                )
            ).all()
        )
        return [AnalysisRecordResponse.model_validate(r) for r in rows]


async def run_what_if(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    scenario: WhatIfScenario,
) -> dict[str, Any]:
    cbm, _rev, _ch = await _load_model_doc(factory, principal=principal, model_id=model_id)
    result = simulate_what_if(cbm, scenario)
    return result.model_dump(mode="json")


async def run_performance_optimization(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    active_level_id: str | None = None,
) -> Any:
    cbm, rev, _ch = await _load_model_doc(factory, principal=principal, model_id=model_id)
    target_level = (
        active_level_id if (active_level_id and active_level_id in cbm.levels) else next(iter(cbm.levels))
    )
    prop = optimize_model_performance(cbm, level_id=target_level)

    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    now = datetime.now(tz=UTC)
    async with tenant_transaction(factory, ctx) as session:
        run_row = AIRun(
            id=new_uuid7(),
            org_id=org_id,
            project_id=principal.project_id,
            model_id=model_id,
            user_id=user_id,
            prompt="Optimize envelope daylight, operable ventilation, and egress widths",
            intent="edit",
            status="awaiting_approval",
            provider="deterministic",
            model_name="archon-optimizer-v1",
            summary=prop.rationale,
            advisory_notice=prop.advisory_notice,
            plan=[
                {
                    "step_id": "opt1",
                    "agent": "OptimizationAgent",
                    "tool": "optimize_layout",
                    "status": "completed",
                }
            ],
            finished_at=now,
        )
        session.add(run_row)
        await session.flush()

        prop_row = AIProposal(
            id=new_uuid7(),
            org_id=org_id,
            run_id=run_row.id,
            model_id=model_id,
            base_revision=rev,
            proposal_key=prop.proposal_key,
            title=prop.title,
            strategy=prop.strategy,
            seed=prop.seed,
            rationale=prop.rationale,
            advisory_notice=prop.advisory_notice,
            metrics=prop.metrics.model_dump(mode="json"),
            rooms=[],
            changeset=prop.changeset,
            validation_issues=prop.validation_issues,
            status="pending",
        )
        session.add(prop_row)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="ai.optimize.executed",
            resource_type="ai_proposal",
            resource_id=str(prop_row.id),
            details={"model_id": str(model_id), "score": prop.metrics.overall_score},
        )
        await session.flush()
        return _serialize_run(run_row, [prop_row], [])


async def run_plan_extraction(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    svg_content: str,
    filename: str,
    active_level_id: str | None = None,
) -> ExtractPlanResponse:
    cbm, rev, _ch = await _load_model_doc(factory, principal=principal, model_id=model_id)
    target_level = (
        active_level_id if (active_level_id and active_level_id in cbm.levels) else next(iter(cbm.levels))
    )
    try:
        extracted = extract_plan_from_svg(
            cbm, level_id=target_level, svg_content=svg_content, source_filename=filename
        )
    except ValueError as exc:
        raise BadRequestError(str(exc), code="PLAN_EXTRACTION_INVALID") from exc

    prop = extracted.proposal
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    now = datetime.now(tz=UTC)
    async with tenant_transaction(factory, ctx) as session:
        run_row = AIRun(
            id=new_uuid7(),
            org_id=org_id,
            project_id=principal.project_id,
            model_id=model_id,
            user_id=user_id,
            prompt=f"Extract floor plan from {filename}",
            intent="generate",
            status="awaiting_approval",
            provider=extracted.extractor,
            model_name=extracted.extractor,
            summary=(
                f"Extracted {len(extracted.extracted_rooms)} room(s) from {filename} "
                f"(confidence {int(extracted.confidence * 100)}%). Human confirmation required before commit."
            ),
            advisory_notice=prop.advisory_notice,
            finished_at=now,
        )
        session.add(run_row)
        await session.flush()

        prop_row = AIProposal(
            id=new_uuid7(),
            org_id=org_id,
            run_id=run_row.id,
            model_id=model_id,
            base_revision=rev,
            proposal_key=prop.proposal_key,
            title=prop.title,
            strategy=prop.strategy,
            seed=prop.seed,
            rationale=prop.rationale,
            advisory_notice=prop.advisory_notice,
            metrics=prop.metrics.model_dump(mode="json"),
            rooms=[r.model_dump(mode="json") for r in extracted.extracted_rooms],
            changeset=prop.changeset,
            validation_issues=prop.validation_issues,
            status="pending",
        )
        session.add(prop_row)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="ai.plan_extraction.executed",
            resource_type="ai_proposal",
            resource_id=str(prop_row.id),
            details={"filename": filename, "confidence": extracted.confidence},
        )
        await session.flush()
        return ExtractPlanResponse(
            source_filename=extracted.source_filename,
            extractor=extracted.extractor,
            confidence=extracted.confidence,
            requires_human_confirmation=extracted.requires_human_confirmation,
            warnings=extracted.warnings,
            run=_serialize_run(run_row, [prop_row], []),
        )


async def list_project_memories(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
) -> list[DesignMemoryDTO]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        rows = list(
            (
                await session.scalars(
                    select(AIDesignMemory)
                    .where(
                        AIDesignMemory.org_id == org_id,
                        AIDesignMemory.project_id == principal.project_id,
                    )
                    .order_by(desc(AIDesignMemory.created_at))
                )
            ).all()
        )
        return [DesignMemoryDTO.model_validate(r) for r in rows]


async def create_project_memory(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    kind: str,
    content: str,
    tags: list[str],
    source_revision: int | None,
) -> DesignMemoryDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        row = AIDesignMemory(
            id=new_uuid7(),
            org_id=org_id,
            project_id=principal.project_id,
            kind=kind,
            content=content,
            tags=[t.strip().lower() for t in tags if t.strip()],
            source_revision=source_revision,
            created_by_user_id=user_id,
        )
        session.add(row)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="ai.memory.created",
            resource_type="ai_memory",
            resource_id=str(row.id),
            details={"kind": kind},
        )
        await session.flush()
        return DesignMemoryDTO.model_validate(row)


async def delete_project_memory(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    memory_id: uuid.UUID,
) -> None:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        existing = await session.scalar(
            select(AIDesignMemory).where(
                AIDesignMemory.id == memory_id,
                AIDesignMemory.org_id == org_id,
                AIDesignMemory.project_id == principal.project_id,
            )
        )
        if existing is None:
            raise NotFoundError("Design memory not found.", code="MEMORY_NOT_FOUND")
        await session.execute(
            delete(AIDesignMemory).where(
                AIDesignMemory.id == memory_id,
                AIDesignMemory.org_id == org_id,
            )
        )
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="ai.memory.deleted",
            resource_type="ai_memory",
            resource_id=str(memory_id),
        )
