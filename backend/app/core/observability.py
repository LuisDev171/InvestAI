"""Structured HTTP access logs and low-cardinality Prometheus metrics."""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Any, Awaitable, Callable

from prometheus_client import Counter, Histogram

REQUEST_COUNT = Counter(
    "investai_http_requests_total",
    "Total HTTP requests handled by the InvestAI API.",
    ("method", "route", "status"),
)
REQUEST_DURATION = Histogram(
    "investai_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
)
logging.basicConfig(level=logging.INFO, format="%(message)s")
_ACCESS_LOG = logging.getLogger("investai.access")
_ACCESS_LOG.setLevel(logging.INFO)
_SAFE_METHOD = re.compile(r"^[A-Z]{1,16}$")


class ObservabilityMiddleware:
    """ASGI middleware that never records query strings, headers, or request bodies."""

    def __init__(self, app: Callable[..., Awaitable[None]]) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Callable[..., Awaitable[Any]],
                       send: Callable[..., Awaitable[None]]) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid.uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        raw_method = str(scope.get("method", "UNKNOWN")).upper()
        method = raw_method if _SAFE_METHOD.fullmatch(raw_method) else "OTHER"
        started = time.perf_counter()
        status_code = 500
        route_name = "unmatched"

        async def send_with_request_id(message: dict[str, Any]) -> None:
            nonlocal status_code, route_name
            if message.get("type") == "http.response.start":
                status_code = int(message.get("status", 500))
                route = scope.get("route")
                candidate = getattr(route, "path", None)
                if isinstance(candidate, str) and candidate.startswith("/"):
                    route_name = candidate
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            status_code = 500
            raise
        finally:
            duration = max(0.0, time.perf_counter() - started)
            REQUEST_COUNT.labels(method=method, route=route_name, status=str(status_code)).inc()
            REQUEST_DURATION.labels(method=method, route=route_name).observe(duration)
            record = {
                "event": "http_request",
                "request_id": request_id,
                "method": method,
                "route": route_name,
                "status_code": status_code,
                "duration_seconds": round(duration, 6),
            }
            message = json.dumps(record, separators=(",", ":"), sort_keys=True)
            if status_code >= 500:
                _ACCESS_LOG.error(message)
            else:
                _ACCESS_LOG.info(message)
