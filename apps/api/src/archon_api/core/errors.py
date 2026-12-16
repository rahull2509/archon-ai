"""RFC 9457 (application/problem+json) error hierarchy and FastAPI exception handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from starlette.exceptions import HTTPException as StarletteHTTPException

from archon_api.core.logging import request_id_var

logger = logging.getLogger(__name__)

PROBLEM_CONTENT_TYPE = "application/problem+json"
PROBLEM_TYPE_BASE = "https://errors.archon.ai"


class ArchonError(Exception):
    """Base application error mapped deterministically to RFC 9457 Problem Details."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: str = "INTERNAL_ERROR"
    title: str = "Internal Server Error"

    def __init__(
        self,
        detail: str,
        *,
        code: str | None = None,
        title: str | None = None,
        status_code: int | None = None,
        issues: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        if code is not None:
            self.code = code
        if title is not None:
            self.title = title
        if status_code is not None:
            self.status_code = status_code
        self.issues = issues or []
        self.headers = headers or {}


class BadRequestError(ArchonError):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "BAD_REQUEST"
    title = "Bad Request"


class UnauthorizedError(ArchonError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "UNAUTHORIZED"
    title = "Unauthorized"


class ForbiddenError(ArchonError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "FORBIDDEN"
    title = "Forbidden"


class TenantContextRequiredError(ArchonError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "TENANT_CONTEXT_REQUIRED"
    title = "Tenant Context Required"


class NotFoundError(ArchonError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"
    title = "Resource Not Found"


class ConflictError(ArchonError):
    status_code = status.HTTP_409_CONFLICT
    code = "CONFLICT"
    title = "Conflict"


class ValidationProblemError(ArchonError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "VALIDATION_ERROR"
    title = "Validation Error"


class ServiceUnavailableError(ArchonError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "SERVICE_UNAVAILABLE"
    title = "Service Unavailable"


def problem_response(
    *,
    status_code: int,
    code: str,
    title: str,
    detail: str,
    request_id: str | None = None,
    issues: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build an RFC 9457 application/problem+json response."""
    rid = request_id or request_id_var.get()
    body: dict[str, Any] = {
        "type": f"{PROBLEM_TYPE_BASE}/{code.lower().replace('_', '-')}",
        "title": title,
        "status": status_code,
        "detail": detail,
        "code": code,
    }
    if rid is not None:
        body["request_id"] = rid
    if issues:
        body["issues"] = issues
    return JSONResponse(
        status_code=status_code,
        content=body,
        media_type=PROBLEM_CONTENT_TYPE,
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach RFC 9457 exception handlers to the FastAPI instance."""

    @app.exception_handler(ArchonError)
    async def _handle_archon_error(_request: Request, exc: ArchonError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("archon_error", extra={"code": exc.code, "status": exc.status_code}, exc_info=exc)
        else:
            logger.info("archon_client_error", extra={"code": exc.code, "status": exc.status_code})
        return problem_response(
            status_code=exc.status_code,
            code=exc.code,
            title=exc.title,
            detail=exc.detail,
            issues=exc.issues,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        issues = [
            {
                "loc": list(err.get("loc", ())),
                "message": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return problem_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="REQUEST_VALIDATION_ERROR",
            title="Request Validation Error",
            detail="One or more request parameters failed validation.",
            issues=issues,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "HTTP error"
        return problem_response(
            status_code=exc.status_code,
            code=f"HTTP_{exc.status_code}",
            title=detail if exc.status_code < 500 else "Server Error",
            detail=detail,
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(IntegrityError)
    async def _handle_integrity_error(_request: Request, exc: IntegrityError) -> JSONResponse:
        logger.warning("db_integrity_error", exc_info=exc)
        return problem_response(
            status_code=status.HTTP_409_CONFLICT,
            code="DATABASE_CONFLICT",
            title="Database Conflict",
            detail="The operation violated a data integrity or uniqueness constraint.",
        )

    @app.exception_handler(OperationalError)
    async def _handle_operational_error(_request: Request, exc: OperationalError) -> JSONResponse:
        logger.error("db_operational_error", exc_info=exc)
        return problem_response(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="DATABASE_UNAVAILABLE",
            title="Database Unavailable",
            detail="The database is temporarily unavailable. Please retry.",
            headers={"Retry-After": "5"},
        )

    @app.exception_handler(ProgrammingError)
    async def _handle_programming_error(_request: Request, exc: ProgrammingError) -> JSONResponse:
        # Insufficient privilege (e.g. RLS violation or immutable audit table mutation)
        sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
        if sqlstate == "42501":
            logger.warning("db_permission_denied", extra={"sqlstate": sqlstate})
            return problem_response(
                status_code=status.HTTP_403_FORBIDDEN,
                code="ACCESS_DENIED",
                title="Access Denied",
                detail="Operation is not permitted for the current security context.",
            )
        logger.error("db_programming_error", exc_info=exc)
        return problem_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_ERROR",
            title="Internal Server Error",
            detail="An unexpected internal error occurred.",
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_exception", exc_info=exc)
        return problem_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_ERROR",
            title="Internal Server Error",
            detail="An unexpected internal error occurred.",
        )
