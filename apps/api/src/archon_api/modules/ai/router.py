"""FastAPI routes for AI Architect runs, candidate comparison, and human proposal approval."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from archon_api.core.db.dependencies import get_session_factory
from archon_api.core.rate_limit import rate_limit
from archon_api.modules.ai.schemas import AIProposalDTO, AIRunResponse, CreateAIRunRequest
from archon_api.modules.ai.service import (
    accept_ai_proposal,
    create_ai_run,
    list_ai_runs,
    reject_ai_proposal,
)
from archon_api.modules.design.schemas import CommandExecutionResponse
from archon_api.modules.tenancy.api import Permission, ProjectPrincipal, require_project_permission

router = APIRouter(
    prefix="/v1/orgs/{org_id}/projects/{project_id}/models/{model_id}/ai",
    tags=["ai-architect"],
)


@router.post(
    "/runs",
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


@router.get("/runs", response_model=list[AIRunResponse])
async def get_ai_runs(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> list[AIRunResponse]:
    return await list_ai_runs(get_session_factory(request), principal=principal, model_id=model_id)


@router.post("/proposals/{proposal_id}/accept", response_model=CommandExecutionResponse)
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


@router.post("/proposals/{proposal_id}/reject", response_model=AIProposalDTO)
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
