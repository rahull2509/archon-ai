"""Transactional AI Architect orchestration, proposal persistence, and human-approval commit service."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from archon_ai import ArchonOrchestrator
from archon_api.core.db.tenancy import TenantContext, tenant_transaction
from archon_api.core.errors import ConflictError, NotFoundError, ValidationProblemError
from archon_api.core.ids import new_uuid7
from archon_api.modules.ai.models import AIProposal, AIRun, AIToolInvocation
from archon_api.modules.ai.schemas import AIProposalDTO, AIRunResponse, AIToolInvocationDTO
from archon_api.modules.audit.api import record_audit_event
from archon_api.modules.design.models import (
    ChangesetRecord,
    DesignModel,
    RevisionRecord,
    SnapshotRecord,
)
from archon_api.modules.design.schemas import CommandExecutionResponse
from archon_api.modules.design.service import (
    SNAPSHOT_INTERVAL,
    _sync_entity_projections,
    _to_derived_dto,
    _to_issues_dto,
    _undo_redo_flags,
)
from archon_api.modules.platform.models import OutboxEvent
from archon_api.modules.tenancy.api import ProjectPrincipal
from archon_cbm import BuildingModel, ChangeSet, apply_changeset, content_hash
from archon_geometry import derive, validate_geometry


def _serialize_run(
    run: AIRun,
    proposals: list[AIProposal],
    tools: list[AIToolInvocation],
) -> AIRunResponse:
    return AIRunResponse(
        id=run.id,
        org_id=run.org_id,
        project_id=run.project_id,
        model_id=run.model_id,
        prompt=run.prompt,
        intent=run.intent,
        status=run.status,
        provider=run.provider,
        model_name=run.model_name,
        summary=run.summary,
        advisory_notice=run.advisory_notice,
        brief=run.brief,
        plan=run.plan,
        comparison=run.comparison,
        token_usage=run.token_usage,
        cost_usd=run.cost_usd,
        error_code=run.error_code,
        error_message=run.error_message,
        created_at=run.created_at,
        finished_at=run.finished_at,
        proposals=[AIProposalDTO.model_validate(p) for p in proposals],
        tool_invocations=[AIToolInvocationDTO.model_validate(t) for t in tools],
    )


async def create_ai_run(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    prompt: str,
    active_level_id: str | None = None,
    num_candidates: int = 3,
    seed: int = 42,
    request_id: str = "",
    orchestrator: ArchonOrchestrator | None = None,
) -> AIRunResponse:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    project_id = principal.project_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)

    # 1. Read canonical model snapshot cleanly without holding a DB lock during AI/CP-SAT compute
    async with tenant_transaction(factory, ctx) as session:
        dm = await session.scalar(
            select(DesignModel).where(
                DesignModel.id == model_id,
                DesignModel.project_id == project_id,
                DesignModel.org_id == org_id,
            )
        )
        if dm is None:
            raise NotFoundError("Design model not found.", code="MODEL_NOT_FOUND")
        cbm = BuildingModel.model_validate(dm.document)
        base_revision = dm.head_revision

    target_level = (
        active_level_id if (active_level_id and active_level_id in cbm.levels) else next(iter(cbm.levels))
    )
    run_uuid = new_uuid7()
    orch = orchestrator or ArchonOrchestrator()

    # 2. Execute ARCHON_ORCHESTRATOR with the user's exact DB-verified RBAC permissions
    result = await orch.execute(
        prompt=prompt,
        model=cbm,
        active_level_id=target_level,
        org_id=str(org_id),
        user_id=str(user_id),
        permissions=principal.effective_permissions,
        num_candidates=num_candidates,
        seed=seed,
        run_id=str(run_uuid),
        request_id=request_id or str(run_uuid),
    )

    # 3. Persist run, tool invocation audit logs, candidate proposals, outbox & audit event
    now = datetime.now(tz=UTC)
    async with tenant_transaction(factory, ctx) as session:
        run_row = AIRun(
            id=run_uuid,
            org_id=org_id,
            project_id=project_id,
            model_id=model_id,
            user_id=user_id,
            prompt=prompt,
            intent=result.intent,
            status=result.status,
            provider=result.provider,
            model_name=result.model_name,
            summary=result.summary,
            advisory_notice=result.advisory_notice,
            brief=result.brief.model_dump(mode="json") if result.brief else None,
            plan=[s.model_dump(mode="json") for s in result.plan],
            comparison=result.comparison,
            token_usage=result.token_usage,
            cost_usd=result.cost_usd,
            error_code=result.error_code,
            error_message=result.error_message,
            finished_at=now,
        )
        session.add(run_row)
        await session.flush()

        tool_rows: list[AIToolInvocation] = []
        for log in result.tool_invocations:
            tr = AIToolInvocation(
                id=new_uuid7(),
                org_id=org_id,
                run_id=run_uuid,
                step_id=log.step_id,
                tool_name=log.tool_name,
                tool_version=log.tool_version,
                args=log.args,
                result_summary=log.result_summary,
                status=log.status,
                permission_decision=log.permission_decision,
                latency_ms=log.latency_ms,
            )
            session.add(tr)
            tool_rows.append(tr)

        prop_rows: list[AIProposal] = []
        for prop in result.proposals:
            pr = AIProposal(
                id=new_uuid7(),
                org_id=org_id,
                run_id=run_uuid,
                model_id=model_id,
                base_revision=base_revision,
                proposal_key=prop.proposal_key,
                title=prop.title,
                strategy=prop.strategy,
                seed=prop.seed,
                rationale=prop.rationale,
                advisory_notice=prop.advisory_notice,
                metrics=prop.metrics.model_dump(mode="json"),
                rooms=[r.model_dump(mode="json") for r in prop.rooms],
                changeset=prop.changeset,
                validation_issues=prop.validation_issues,
                repair_attempts=prop.repair_attempts,
                status="pending",
            )
            session.add(pr)
            prop_rows.append(pr)

        session.add(
            OutboxEvent(
                org_id=org_id,
                aggregate_type="ai_run",
                aggregate_id=str(run_uuid),
                event_type="ai.run.completed",
                payload={
                    "model_id": str(model_id),
                    "intent": result.intent,
                    "proposal_count": len(prop_rows),
                },
            )
        )
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="ai.run.executed",
            resource_type="ai_run",
            resource_id=str(run_uuid),
            details={"intent": result.intent, "status": result.status, "proposals": len(prop_rows)},
        )
        await session.flush()
        return _serialize_run(run_row, prop_rows, tool_rows)


async def list_ai_runs(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    limit: int = 15,
) -> list[AIRunResponse]:
    org_id = principal.org_principal.org_id
    ctx = TenantContext(org_id=org_id, user_id=principal.org_principal.user.user_id)
    async with tenant_transaction(factory, ctx) as session:
        runs = list(
            (
                await session.scalars(
                    select(AIRun)
                    .where(AIRun.org_id == org_id, AIRun.model_id == model_id)
                    .order_by(desc(AIRun.created_at))
                    .limit(limit)
                )
            ).all()
        )
        out: list[AIRunResponse] = []
        for run in runs:
            props = list(
                (
                    await session.scalars(
                        select(AIProposal).where(AIProposal.org_id == org_id, AIProposal.run_id == run.id)
                    )
                ).all()
            )
            tools = list(
                (
                    await session.scalars(
                        select(AIToolInvocation).where(
                            AIToolInvocation.org_id == org_id, AIToolInvocation.run_id == run.id
                        )
                    )
                ).all()
            )
            out.append(_serialize_run(run, props, tools))
        return out


async def accept_ai_proposal(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    proposal_id: uuid.UUID,
) -> CommandExecutionResponse:
    """Atomically commit a human-approved AI proposal as a new append-only CBM revision."""
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    project_id = principal.project_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)

    async with tenant_transaction(factory, ctx) as session:
        dm = await session.scalar(
            select(DesignModel)
            .where(
                DesignModel.id == model_id,
                DesignModel.project_id == project_id,
                DesignModel.org_id == org_id,
            )
            .with_for_update()
        )
        if dm is None:
            raise NotFoundError("Design model not found.", code="MODEL_NOT_FOUND")

        prop = await session.scalar(
            select(AIProposal)
            .where(
                AIProposal.id == proposal_id,
                AIProposal.model_id == model_id,
                AIProposal.org_id == org_id,
            )
            .with_for_update()
        )
        if prop is None:
            raise NotFoundError("AI proposal not found.", code="PROPOSAL_NOT_FOUND")
        if prop.status != "pending":
            raise ConflictError(f"Proposal has already been {prop.status}.", code="PROPOSAL_ALREADY_DECIDED")
        if dm.head_revision != prop.base_revision:
            raise ConflictError(
                f"Model advanced to revision {dm.head_revision} since proposal was generated at "
                f"revision {prop.base_revision}. Re-run AI Architect to rebase.",
                code="REVISION_CONFLICT",
            )

        return await _commit_approved_proposal(
            session, dm=dm, prop=prop, org_id=org_id, user_id=user_id, model_id=model_id
        )


async def _commit_approved_proposal(
    session: AsyncSession,
    *,
    dm: DesignModel,
    prop: AIProposal,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    model_id: uuid.UUID,
) -> CommandExecutionResponse:
    proposal_id = prop.id
    current = BuildingModel.model_validate(dm.document)
    cs = ChangeSet.model_validate(prop.changeset)
    candidate = apply_changeset(current, cs)
    derived = derive(candidate)
    report = validate_geometry(candidate, derived=derived)
    if not report.ok:
        raise ValidationProblemError(
            "AI proposal failed L3/L4 geometry validation at commit time; zero invalid commits allowed.",
            code="MODEL_INVALID",
            issues=[i.model_dump() for i in _to_issues_dto(report)],
        )

    next_rev = dm.head_revision + 1
    doc: dict[str, Any] = candidate.model_dump(mode="json")
    doc["revision"] = next_rev
    candidate = BuildingModel.model_validate(doc)
    new_hash = content_hash(candidate)

    rev_id = new_uuid7()
    session.add(
        RevisionRecord(
            id=rev_id,
            org_id=org_id,
            model_id=model_id,
            number=next_rev,
            parent_number=dm.head_revision,
            command_id=f"ai-accept-{proposal_id.hex}",
            command_type="ai.proposal.accepted",
            summary=f"Approved AI Proposal: {prop.title}",
            author_user_id=user_id,
            author_kind="ai",
            content_hash=new_hash,
        )
    )
    await session.flush()

    cs_json = cs.model_dump(mode="json")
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
        session, org_id=org_id, db_model_id=model_id, cbm=candidate, derived=derived
    )

    now = datetime.now(tz=UTC)
    prop.status = "accepted"
    prop.approved_by_user_id = user_id
    prop.committed_revision = next_rev
    prop.decided_at = now

    await session.execute(
        update(AIProposal)
        .where(
            AIProposal.org_id == org_id,
            AIProposal.run_id == prop.run_id,
            AIProposal.id != prop.id,
            AIProposal.status == "pending",
        )
        .values(status="rejected", decided_at=now)
    )
    await session.execute(
        update(AIRun)
        .where(AIRun.org_id == org_id, AIRun.id == prop.run_id)
        .values(status="completed", finished_at=now)
    )
    session.add(
        OutboxEvent(
            org_id=org_id,
            aggregate_type="design_model",
            aggregate_id=str(model_id),
            event_type="design.model.changed",
            payload={"revision": next_rev, "source": "ai_proposal", "proposal_id": str(proposal_id)},
        )
    )
    await record_audit_event(
        session,
        org_id=org_id,
        actor_user_id=user_id,
        actor_kind="user",
        action="ai.proposal.accepted",
        resource_type="ai_proposal",
        resource_id=str(proposal_id),
        details={"model_id": str(model_id), "committed_revision": next_rev, "title": prop.title},
    )
    await session.flush()
    can_undo, can_redo = await _undo_redo_flags(session, model_id)
    return CommandExecutionResponse(
        revision=next_rev,
        content_hash=new_hash,
        changeset=cs_json,
        document=doc,
        derived=_to_derived_dto(derived),
        validation_issues=_to_issues_dto(report),
        can_undo=can_undo,
        can_redo=can_redo,
    )


async def reject_ai_proposal(
    factory: async_sessionmaker[AsyncSession],
    *,
    principal: ProjectPrincipal,
    model_id: uuid.UUID,
    proposal_id: uuid.UUID,
) -> AIProposalDTO:
    org_id = principal.org_principal.org_id
    user_id = principal.org_principal.user.user_id
    ctx = TenantContext(org_id=org_id, user_id=user_id)
    async with tenant_transaction(factory, ctx) as session:
        prop = await session.scalar(
            select(AIProposal)
            .where(
                AIProposal.id == proposal_id,
                AIProposal.model_id == model_id,
                AIProposal.org_id == org_id,
            )
            .with_for_update()
        )
        if prop is None:
            raise NotFoundError("AI proposal not found.", code="PROPOSAL_NOT_FOUND")
        prop.status = "rejected"
        prop.decided_at = datetime.now(tz=UTC)
        await record_audit_event(
            session,
            org_id=org_id,
            actor_user_id=user_id,
            actor_kind="user",
            action="ai.proposal.rejected",
            resource_type="ai_proposal",
            resource_id=str(proposal_id),
            details={"model_id": str(model_id), "title": prop.title},
        )
        await session.flush()
        return AIProposalDTO.model_validate(prop)
