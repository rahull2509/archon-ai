"""FastAPI routes for Phase 7 Construction Engine (materials, price books, BOQ, VE & CPM)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status

from archon_api.core.db.dependencies import get_session_factory
from archon_api.modules.construction.schemas import (
    BudgetOptimizeRequest,
    CreateEstimateRequest,
    CreatePriceBookRequest,
    CreateScheduleRequest,
    EstimateRecordResponse,
    PriceBookSummaryDTO,
    ScheduleRecordResponse,
)
from archon_api.modules.construction.service import (
    create_price_book,
    delete_price_book,
    export_estimate_csv,
    list_estimates,
    list_materials_catalog_dicts,
    list_price_books,
    list_schedules,
    run_and_store_estimate,
    run_and_store_schedule,
    run_budget_optimization,
)
from archon_api.modules.tenancy.api import (
    OrgPrincipal,
    Permission,
    ProjectPrincipal,
    require_org_permission,
    require_project_permission,
)

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["construction"])


@router.get("/construction/materials")
async def get_material_database(
    _principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ESTIMATE_VIEW))],
    category: Annotated[str | None, Query()] = None,
    trade: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
) -> list[dict[str, Any]]:
    return list_materials_catalog_dicts(category=category, trade=trade, query=q)


@router.get("/construction/price-books", response_model=list[PriceBookSummaryDTO])
async def get_price_books(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ESTIMATE_VIEW))],
) -> list[PriceBookSummaryDTO]:
    return await list_price_books(get_session_factory(request), principal=principal)


@router.post(
    "/construction/price-books",
    response_model=PriceBookSummaryDTO,
    status_code=status.HTTP_201_CREATED,
)
async def post_price_book(
    request: Request,
    payload: CreatePriceBookRequest,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ESTIMATE_EDIT))],
) -> PriceBookSummaryDTO:
    return await create_price_book(get_session_factory(request), principal=principal, payload=payload)


@router.delete("/construction/price-books/{price_book_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_org_price_book(
    request: Request,
    price_book_id: uuid.UUID,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ESTIMATE_EDIT))],
) -> Response:
    await delete_price_book(get_session_factory(request), principal=principal, price_book_id=price_book_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/projects/{project_id}/models/{model_id}/construction/estimate",
    response_model=EstimateRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_estimate(
    request: Request,
    model_id: uuid.UUID,
    payload: CreateEstimateRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_VIEW))],
) -> EstimateRecordResponse:
    return await run_and_store_estimate(
        get_session_factory(request), principal=principal, model_id=model_id, payload=payload
    )


@router.get(
    "/projects/{project_id}/models/{model_id}/construction/estimates",
    response_model=list[EstimateRecordResponse],
)
async def get_estimates(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_VIEW))],
) -> list[EstimateRecordResponse]:
    return await list_estimates(get_session_factory(request), principal=principal, model_id=model_id)


@router.get("/projects/{project_id}/models/{model_id}/construction/estimates/{estimate_id}/export.csv")
async def get_estimate_csv(
    request: Request,
    model_id: uuid.UUID,
    estimate_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_VIEW))],
) -> Response:
    filename, csv_text = await export_estimate_csv(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        estimate_id=estimate_id,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/projects/{project_id}/models/{model_id}/construction/budget-optimize")
async def post_budget_optimize(
    request: Request,
    model_id: uuid.UUID,
    payload: BudgetOptimizeRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_VIEW))],
) -> dict[str, Any]:
    return await run_budget_optimization(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        target_budget=payload.target_budget,
        region_code=payload.region_code,
        price_book_id=payload.price_book_id,
    )


@router.post(
    "/projects/{project_id}/models/{model_id}/construction/schedule",
    response_model=ScheduleRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_schedule(
    request: Request,
    model_id: uuid.UUID,
    payload: CreateScheduleRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_VIEW))],
) -> ScheduleRecordResponse:
    return await run_and_store_schedule(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        start_date=payload.start_date,
        region_code=payload.region_code,
    )


@router.get(
    "/projects/{project_id}/models/{model_id}/construction/schedules",
    response_model=list[ScheduleRecordResponse],
)
async def get_schedules(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_VIEW))],
) -> list[ScheduleRecordResponse]:
    return await list_schedules(get_session_factory(request), principal=principal, model_id=model_id)
