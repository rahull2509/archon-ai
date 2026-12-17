"""FastAPI routes for AI Architect runs, proposal approval, Phase 6 intelligence & project memory."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response, status

from archon_ai import WhatIfScenario
from archon_api.core.db.dependencies import get_session_factory
from archon_api.core.rate_limit import rate_limit
from archon_api.modules.ai.intelligence_service import (
    create_project_memory,
    delete_project_memory,
    list_analyses,
    list_project_memories,
    run_and_store_analysis,
    run_performance_optimization,
    run_plan_extraction,
    run_what_if,
)
from archon_api.modules.ai.schemas import (
    AIProposalDTO,
    AIRunResponse,
    AnalysisRecordResponse,
    CreateAIRunRequest,
    CreateMemoryRequest,
    DesignMemoryDTO,
    ExtractPlanRequest,
    ExtractPlanResponse,
    OptimizeRequest,
    WhatIfRequest,
)
from archon_api.modules.ai.service import (
    accept_ai_proposal,
    create_ai_run,
    list_ai_runs,
    reject_ai_proposal,
)
from archon_api.modules.design.schemas import CommandExecutionResponse
from archon_api.modules.tenancy.api import Permission, ProjectPrincipal, require_project_permission

router = APIRouter(
    prefix="/v1/orgs/{org_id}/projects/{project_id}",
    tags=["ai-architect"],
)


@router.post(
    "/models/{model_id}/ai/runs",
    response_model=AIRunResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(bucket="ai_runs", limit=20, window_seconds=60))],
)
async def post_ai_run(
    request: Request,
    model_id: uuid.UUID,
    payload: CreateAIRunRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> AIRunResponse:
    req_id = getattr(request.state, "request_id", "")
    return await create_ai_run(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        prompt=payload.prompt,
        active_level_id=payload.active_level_id,
        num_candidates=payload.num_candidates,
        seed=payload.seed,
        request_id=str(req_id),
    )


@router.get("/models/{model_id}/ai/runs", response_model=list[AIRunResponse])
async def get_ai_runs(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> list[AIRunResponse]:
    return await list_ai_runs(get_session_factory(request), principal=principal, model_id=model_id)


@router.post("/models/{model_id}/ai/proposals/{proposal_id}/accept", response_model=CommandExecutionResponse)
async def post_accept_proposal(
    request: Request,
    model_id: uuid.UUID,
    proposal_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> CommandExecutionResponse:
    return await accept_ai_proposal(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        proposal_id=proposal_id,
    )


@router.post("/models/{model_id}/ai/proposals/{proposal_id}/reject", response_model=AIProposalDTO)
async def post_reject_proposal(
    request: Request,
    model_id: uuid.UUID,
    proposal_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> AIProposalDTO:
    return await reject_ai_proposal(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        proposal_id=proposal_id,
    )


# --- Phase 6: Engineering Performance Analysis, What-If, Optimization & Multimodal Plan Extraction ---


@router.post(
    "/models/{model_id}/ai/analyze",
    response_model=AnalysisRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_analyze_model(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> AnalysisRecordResponse:
    return await run_and_store_analysis(get_session_factory(request), principal=principal, model_id=model_id)


@router.get("/models/{model_id}/ai/analyses", response_model=list[AnalysisRecordResponse])
async def get_model_analyses(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> list[AnalysisRecordResponse]:
    return await list_analyses(get_session_factory(request), principal=principal, model_id=model_id)


@router.post("/models/{model_id}/ai/what-if")
async def post_what_if(
    request: Request,
    model_id: uuid.UUID,
    payload: WhatIfRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> dict[str, Any]:
    scenario = WhatIfScenario.model_validate(payload.model_dump())
    return await run_what_if(
        get_session_factory(request), principal=principal, model_id=model_id, scenario=scenario
    )


@router.post(
    "/models/{model_id}/ai/optimize",
    response_model=AIRunResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_optimize_model(
    request: Request,
    model_id: uuid.UUID,
    payload: OptimizeRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> AIRunResponse:
    res: AIRunResponse = await run_performance_optimization(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        active_level_id=payload.active_level_id,
    )
    return res


@router.post(
    "/models/{model_id}/ai/extract-plan",
    response_model=ExtractPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_extract_plan(
    request: Request,
    model_id: uuid.UUID,
    payload: ExtractPlanRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> ExtractPlanResponse:
    return await run_plan_extraction(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        svg_content=payload.svg_content,
        filename=payload.filename,
        active_level_id=payload.active_level_id,
    )


# --- Phase 6: Per-Project Design Memory (Tenant-Isolated, User-Visible & Deletable) ---


@router.get("/ai/memories", response_model=list[DesignMemoryDTO])
async def get_memories(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_VIEW))],
) -> list[DesignMemoryDTO]:
    return await list_project_memories(get_session_factory(request), principal=principal)


@router.post("/ai/memories", response_model=DesignMemoryDTO, status_code=status.HTTP_201_CREATED)
async def post_memory(
    request: Request,
    payload: CreateMemoryRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> DesignMemoryDTO:
    return await create_project_memory(
        get_session_factory(request),
        principal=principal,
        kind=payload.kind,
        content=payload.content,
        tags=payload.tags,
        source_revision=payload.source_revision,
    )


@router.delete("/ai/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    request: Request,
    memory_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> Response:
    await delete_project_memory(get_session_factory(request), principal=principal, memory_id=memory_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
