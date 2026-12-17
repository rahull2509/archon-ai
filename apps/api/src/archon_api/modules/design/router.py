"""Design model, CAD command execution, undo/redo, and revision HTTP endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from archon_api.core.db.dependencies import get_session_factory
from archon_api.modules.design import service
from archon_api.modules.design.schemas import (
    CommandExecutionResponse,
    CreateDesignModelRequest,
    CreateNamedVersionRequest,
    DesignModelStateResponse,
    DesignModelSummary,
    ExecuteCommandRequest,
    NamedVersionResponse,
    RevisionResponse,
)
from archon_api.modules.tenancy.api import Permission, ProjectPrincipal, require_project_permission

router = APIRouter(prefix="/v1/orgs/{org_id}/projects/{project_id}/models", tags=["design"])


@router.post("", response_model=DesignModelStateResponse, status_code=status.HTTP_201_CREATED)
async def create_model(
    request: Request,
    payload: CreateDesignModelRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> DesignModelStateResponse:
    return await service.create_design_model(
        get_session_factory(request),
        principal=principal,
        name=payload.name,
        plot_width_mm=payload.plot_width_mm,
        plot_depth_mm=payload.plot_depth_mm,
        true_north_deg=payload.true_north_deg,
    )


@router.get("", response_model=list[DesignModelSummary])
async def list_models(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> list[DesignModelSummary]:
    return await service.list_design_models(get_session_factory(request), principal=principal)


@router.get("/{model_id}", response_model=DesignModelStateResponse)
async def get_model(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> DesignModelStateResponse:
    return await service.get_design_model(
        get_session_factory(request), principal=principal, model_id=model_id
    )


@router.post("/{model_id}/commands", response_model=CommandExecutionResponse)
async def post_command(
    request: Request,
    model_id: uuid.UUID,
    payload: ExecuteCommandRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> CommandExecutionResponse:
    return await service.execute_command(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        command_id=payload.command_id,
        command_type=payload.type,
        base_revision=payload.base_revision,
        payload=payload.payload,
    )


@router.post("/{model_id}/undo", response_model=CommandExecutionResponse)
async def post_undo(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> CommandExecutionResponse:
    return await service.undo_last_revision(
        get_session_factory(request), principal=principal, model_id=model_id
    )


@router.post("/{model_id}/redo", response_model=CommandExecutionResponse)
async def post_redo(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> CommandExecutionResponse:
    return await service.redo_last_undo(get_session_factory(request), principal=principal, model_id=model_id)


@router.get("/{model_id}/revisions", response_model=list[RevisionResponse])
async def get_revisions(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> list[RevisionResponse]:
    return await service.list_revisions(get_session_factory(request), principal=principal, model_id=model_id)


@router.post(
    "/{model_id}/named-versions",
    response_model=NamedVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_named_version(
    request: Request,
    model_id: uuid.UUID,
    payload: CreateNamedVersionRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> NamedVersionResponse:
    return await service.create_named_version(
        get_session_factory(request), principal=principal, model_id=model_id, label=payload.label
    )
