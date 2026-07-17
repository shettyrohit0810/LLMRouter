"""Request-logging + timing middleware: assigns a request ID, times the
request, and logs router/model selected when present in the response body."""

import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from backend.api.middleware.logging_context import request_id_var

logger = logging.getLogger("backend.requests")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())
        token = request_id_var.set(request_id)
        request.state.request_id = request_id
        start = time.time()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        elapsed = time.time() - start
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Execution-Time"] = f"{elapsed:.4f}"
        logger.info(
            "%s %s -> %s (%.4fs) [request_id=%s]",
            request.method,
            request.url.path,
            response.status_code,
            elapsed,
            request_id,
        )
        return response
