"""FastAPI routes for Phase 8 Professional Workflows (collab, approvals, diff, interop, docs, contractors)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status

from archon_api.core.db.dependencies import get_session_factory
from archon_api.modules.tenancy.api import (
    OrgPrincipal,
    Permission,
    ProjectPrincipal,
    require_org_permission,
    require_project_permission,
)
from archon_api.modules.workflows import collab_service, interop_service
from archon_api.modules.workflows.schemas import (
    RFQDTO,
    ApprovalDTO,
    CommentDTO,
    CommentThreadDTO,
    CreateApprovalRequest,
    CreateCommentRequest,
    CreateDocumentRequest,
    CreateProgressUpdateRequest,
    CreateRFQRequest,
    CreateThreadRequest,
    CreateVendorRequest,
    DecideApprovalRequest,
    DocumentDTO,
    ImportIFC4Request,
    ImportIFC4Response,
    ProgressUpdateDTO,
    UpdateRFQRequest,
    UpdateThreadStatusRequest,
    VendorDTO,
)

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["workflows"])


# --- Comments & Entity-Pinned Threads


@router.get(
    "/projects/{project_id}/models/{model_id}/threads",
    response_model=list[CommentThreadDTO],
)
async def get_threads(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> list[CommentThreadDTO]:
    return await collab_service.list_threads(
        get_session_factory(request), principal=principal, model_id=model_id
    )


@router.post(
    "/projects/{project_id}/models/{model_id}/threads",
    response_model=CommentThreadDTO,
    status_code=status.HTTP_201_CREATED,
)
async def post_thread(
    request: Request,
    model_id: uuid.UUID,
    payload: CreateThreadRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> CommentThreadDTO:
    return await collab_service.create_thread(
        get_session_factory(request), principal=principal, model_id=model_id, payload=payload
    )


@router.post(
    "/projects/{project_id}/models/{model_id}/threads/{thread_id}/comments",
    response_model=CommentDTO,
    status_code=status.HTTP_201_CREATED,
)
async def post_comment(
    request: Request,
    model_id: uuid.UUID,
    thread_id: uuid.UUID,
    payload: CreateCommentRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> CommentDTO:
    return await collab_service.add_comment(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        thread_id=thread_id,
        body=payload.body,
    )


@router.patch(
    "/projects/{project_id}/models/{model_id}/threads/{thread_id}",
    response_model=CommentThreadDTO,
)
async def patch_thread(
    request: Request,
    model_id: uuid.UUID,
    thread_id: uuid.UUID,
    payload: UpdateThreadStatusRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> CommentThreadDTO:
    return await collab_service.update_thread_status(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        thread_id=thread_id,
        status_val=payload.status,
    )


# --- Approval Workflows


@router.get(
    "/projects/{project_id}/models/{model_id}/approvals",
    response_model=list[ApprovalDTO],
)
async def get_approvals(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> list[ApprovalDTO]:
    return await collab_service.list_approvals(
        get_session_factory(request), principal=principal, model_id=model_id
    )


@router.post(
    "/projects/{project_id}/models/{model_id}/approvals",
    response_model=ApprovalDTO,
    status_code=status.HTTP_201_CREATED,
)
async def post_approval(
    request: Request,
    model_id: uuid.UUID,
    payload: CreateApprovalRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> ApprovalDTO:
    return await collab_service.create_approval(
        get_session_factory(request), principal=principal, model_id=model_id, payload=payload
    )


@router.post(
    "/projects/{project_id}/models/{model_id}/approvals/{approval_id}/decide",
    response_model=ApprovalDTO,
)
async def post_decide_approval(
    request: Request,
    model_id: uuid.UUID,
    approval_id: uuid.UUID,
    payload: DecideApprovalRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_APPROVE))],
) -> ApprovalDTO:
    return await collab_service.decide_approval(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        approval_id=approval_id,
        payload=payload,
    )


# --- Revision Visual Diff & CAD/BIM Interoperability


@router.get("/projects/{project_id}/models/{model_id}/diff")
async def get_model_diff(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
    from_rev: Annotated[int, Query(ge=0)],
    to_rev: Annotated[int, Query(ge=0)],
) -> dict[str, Any]:
    return await interop_service.get_revision_visual_diff(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        from_rev=from_rev,
        to_rev=to_rev,
    )


@router.get("/projects/{project_id}/models/{model_id}/exports/dxf")
async def get_dxf_export(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
    level_id: Annotated[str | None, Query()] = None,
) -> Response:
    filename, dxf_text = await interop_service.export_model_dxf(
        get_session_factory(request), principal=principal, model_id=model_id, level_id=level_id
    )
    return Response(
        content=dxf_text,
        media_type="application/dxf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/projects/{project_id}/models/{model_id}/exports/ifc4")
async def get_ifc4_export(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
) -> Response:
    filename, ifc_text = await interop_service.export_model_ifc4(
        get_session_factory(request), principal=principal, model_id=model_id
    )
    return Response(
        content=ifc_text,
        media_type="application/x-step",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/projects/{project_id}/models/{model_id}/exports/pdf-sheet")
async def get_pdf_sheet_export(
    request: Request,
    model_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_VIEW))],
    level_id: Annotated[str | None, Query()] = None,
) -> Response:
    filename, pdf_bytes = await interop_service.export_model_pdf_sheet(
        get_session_factory(request), principal=principal, model_id=model_id, level_id=level_id
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/projects/{project_id}/models/{model_id}/imports/ifc4",
    response_model=ImportIFC4Response,
)
async def post_ifc4_import(
    request: Request,
    model_id: uuid.UUID,
    payload: ImportIFC4Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> ImportIFC4Response:
    return await interop_service.import_model_ifc4(
        get_session_factory(request),
        principal=principal,
        model_id=model_id,
        filename=payload.filename,
        ifc_content=payload.ifc_content,
        level_id=payload.level_id,
    )


# --- Document Vault


@router.get("/projects/{project_id}/documents", response_model=list[DocumentDTO])
async def get_documents(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_VIEW))],
) -> list[DocumentDTO]:
    return await collab_service.list_documents(get_session_factory(request), principal=principal)


@router.post(
    "/projects/{project_id}/documents",
    response_model=DocumentDTO,
    status_code=status.HTTP_201_CREATED,
)
async def post_document(
    request: Request,
    payload: CreateDocumentRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> DocumentDTO:
    return await collab_service.create_document(
        get_session_factory(request), principal=principal, payload=payload
    )


@router.get("/projects/{project_id}/documents/{document_id}/download")
async def get_document_download(
    request: Request,
    document_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_VIEW))],
) -> Response:
    filename, mime, content = await collab_service.download_document(
        get_session_factory(request), principal=principal, document_id=document_id
    )
    return Response(
        content=content,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/projects/{project_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_document(
    request: Request,
    document_id: uuid.UUID,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.DESIGN_EDIT))],
) -> Response:
    await collab_service.delete_document(
        get_session_factory(request), principal=principal, document_id=document_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Contractor Workflows (Vendors, RFQs, Site Progress)


@router.get("/construction/vendors", response_model=list[VendorDTO])
async def get_vendors(
    request: Request,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ESTIMATE_VIEW))],
) -> list[VendorDTO]:
    return await collab_service.list_vendors(get_session_factory(request), principal=principal)


@router.post("/construction/vendors", response_model=VendorDTO, status_code=status.HTTP_201_CREATED)
async def post_vendor(
    request: Request,
    payload: CreateVendorRequest,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ESTIMATE_EDIT))],
) -> VendorDTO:
    return await collab_service.create_vendor(
        get_session_factory(request), principal=principal, payload=payload
    )


@router.delete("/construction/vendors/{vendor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_org_vendor(
    request: Request,
    vendor_id: uuid.UUID,
    principal: Annotated[OrgPrincipal, Depends(require_org_permission(Permission.ESTIMATE_EDIT))],
) -> Response:
    await collab_service.delete_vendor(get_session_factory(request), principal=principal, vendor_id=vendor_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/projects/{project_id}/construction/rfqs", response_model=list[RFQDTO])
async def get_rfqs(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_VIEW))],
) -> list[RFQDTO]:
    return await collab_service.list_rfqs(get_session_factory(request), principal=principal)


@router.post(
    "/projects/{project_id}/construction/rfqs",
    response_model=RFQDTO,
    status_code=status.HTTP_201_CREATED,
)
async def post_rfq(
    request: Request,
    payload: CreateRFQRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_EDIT))],
) -> RFQDTO:
    return await collab_service.create_rfq(get_session_factory(request), principal=principal, payload=payload)


@router.patch("/projects/{project_id}/construction/rfqs/{rfq_id}", response_model=RFQDTO)
async def patch_rfq(
    request: Request,
    rfq_id: uuid.UUID,
    payload: UpdateRFQRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_EDIT))],
) -> RFQDTO:
    return await collab_service.update_rfq(
        get_session_factory(request), principal=principal, rfq_id=rfq_id, payload=payload
    )


@router.get("/projects/{project_id}/construction/progress", response_model=list[ProgressUpdateDTO])
async def get_progress_updates(
    request: Request,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.PROJECTS_VIEW))],
) -> list[ProgressUpdateDTO]:
    return await collab_service.list_progress_updates(get_session_factory(request), principal=principal)


@router.post(
    "/projects/{project_id}/construction/progress",
    response_model=ProgressUpdateDTO,
    status_code=status.HTTP_201_CREATED,
)
async def post_progress_update(
    request: Request,
    payload: CreateProgressUpdateRequest,
    principal: Annotated[ProjectPrincipal, Depends(require_project_permission(Permission.ESTIMATE_VIEW))],
) -> ProgressUpdateDTO:
    return await collab_service.create_progress_update(
        get_session_factory(request), principal=principal, payload=payload
    )
