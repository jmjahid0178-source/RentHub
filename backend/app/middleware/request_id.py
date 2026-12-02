"""
RentHub Backend — Request ID Middleware

Injects a unique X-Request-ID header into every request and response.
This allows distributed tracing and log correlation.

If the client provides an X-Request-ID, it is reused.
Otherwise a new UUID4 is generated.
"""

from __future__ import annotations

import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

REQUEST_ID_HEADER = "X-Request-ID"
VERIFICATION_PATH_PREFIX = "/api/v1/identity-verification"


class RequestIDMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        # Reuse client-provided ID or generate a new one
        request_id = request.headers.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
        is_verification_path = request.url.path.startswith(VERIFICATION_PATH_PREFIX)

        # Bind to structlog context; omit query params & suppress payload capture on verification paths
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            **(
                {"privacy_redacted": True, "exclude_request_body": True}
                if is_verification_path
                else {}
            ),
        )

        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request_id
        if is_verification_path:
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
            response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        return response
