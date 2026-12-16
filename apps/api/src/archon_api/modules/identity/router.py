"""Identity HTTP endpoints (/v1/me, /v1/me/sessions)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from archon_api.core.db.dependencies import get_session_factory
from archon_api.core.db.tenancy import user_scoped_transaction
from archon_api.core.rate_limit import rate_limit
from archon_api.modules.identity.dependencies import get_current_user
from archon_api.modules.identity.schemas import (
    SessionResponse,
    UpdateProfileRequest,
    UserProfileResponse,
)
from archon_api.modules.identity.service import (
    AuthenticatedUser,
    get_user_record,
    list_user_sessions,
    update_user_profile,
)

router = APIRouter(prefix="/v1/me", tags=["identity"])


@router.get(
    "",
    response_model=UserProfileResponse,
    dependencies=[Depends(rate_limit(bucket="identity_me", limit=120, window_seconds=60))],
)
async def get_me(
    request: Request,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> UserProfileResponse:
    factory = get_session_factory(request)
    async with user_scoped_transaction(factory, current_user.user_id) as session:
        user = await get_user_record(session, current_user.user_id)
        return UserProfileResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            default_org_id=user.default_org_id,
            is_active=user.is_active,
            external_provider=current_user.external_provider,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


@router.patch(
    "",
    response_model=UserProfileResponse,
    dependencies=[Depends(rate_limit(bucket="identity_update", limit=30, window_seconds=60))],
)
async def patch_me(
    request: Request,
    payload: UpdateProfileRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> UserProfileResponse:
    factory = get_session_factory(request)
    fields_set = payload.model_fields_set
    async with user_scoped_transaction(factory, current_user.user_id) as session:
        user = await update_user_profile(
            session,
            user_id=current_user.user_id,
            full_name=payload.full_name,
            default_org_id=payload.default_org_id,
            set_full_name="full_name" in fields_set,
            set_default_org="default_org_id" in fields_set,
        )
        return UserProfileResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            default_org_id=user.default_org_id,
            is_active=user.is_active,
            external_provider=current_user.external_provider,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


@router.get("/sessions", response_model=list[SessionResponse])
async def get_my_sessions(
    request: Request,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> list[SessionResponse]:
    factory = get_session_factory(request)
    async with user_scoped_transaction(factory, current_user.user_id) as session:
        sessions = await list_user_sessions(session, current_user.user_id)
        return [SessionResponse.model_validate(s) for s in sessions]
