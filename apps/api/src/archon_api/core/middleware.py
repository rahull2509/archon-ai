"""HTTP middleware: request correlation ID, access logging, body-size limit, security headers."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from archon_api.core.errors import problem_response
from archon_api.core.ids import new_uuid7
from archon_api.core.logging import org_id_var, request_id_var
from archon_api.core.observability import MetricsRegistry

logger = logging.getLogger("archon_api.access")

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,128}$")

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attaches a request ID, enforces body size limits, records metrics, and sets security headers."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_request_body_bytes: int,
        hsts_max_age_seconds: int = 63072000,
    ) -> None:
        super().__init__(app)
        self._max_body_bytes = max_request_body_bytes
        self._hsts_value = (
            f"max-age={hsts_max_age_seconds}; includeSubDomains" if hsts_max_age_seconds > 0 else None
        )

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        req_id = incoming_id if _REQUEST_ID_RE.match(incoming_id) else str(new_uuid7())

        req_token = request_id_var.set(req_id)
        org_token = org_id_var.set(None)
        started = time.perf_counter()
        metrics: MetricsRegistry | None = getattr(request.app.state, "metrics", None)
        if metrics is not None:
            metrics.inc_in_flight()
        status_code = 500
        try:
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    length_int = int(content_length)
                except ValueError:
                    err_resp = problem_response(
                        status_code=400,
                        code="INVALID_CONTENT_LENGTH",
                        title="Invalid Content-Length",
                        detail="Content-Length header must be a non-negative integer.",
                        request_id=req_id,
                    )
                    status_code = 400
                    self._apply_headers(err_resp, req_id)
                    return err_resp
                if length_int > self._max_body_bytes:
                    err_resp = problem_response(
                        status_code=413,
                        code="PAYLOAD_TOO_LARGE",
                        title="Payload Too Large",
                        detail=f"Request body exceeds maximum allowed size of {self._max_body_bytes} bytes.",
                        request_id=req_id,
                    )
                    status_code = 413
                    self._apply_headers(err_resp, req_id)
                    return err_resp

            response = await call_next(request)
            status_code = response.status_code
            self._apply_headers(response, req_id)
            duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
            logger.info(
                "http_request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
        finally:
            if metrics is not None:
                duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
                metrics.observe_request(
                    method=request.method,
                    path=request.url.path,
                    status_code=status_code,
                    duration_ms=duration_ms,
                )
                metrics.dec_in_flight()
            request_id_var.reset(req_token)
            org_id_var.reset(org_token)

    def _apply_headers(self, response: Response, req_id: str) -> None:
        response.headers["X-Request-ID"] = req_id
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        if self._hsts_value:
            response.headers.setdefault("Strict-Transport-Security", self._hsts_value)
