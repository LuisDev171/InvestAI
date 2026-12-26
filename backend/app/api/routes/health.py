"""Liveness and dependency readiness probes."""
from fastapi import APIRouter, Request, Response, status
from starlette.concurrency import run_in_threadpool

router = APIRouter(tags=["health"])


@router.get("/health", summary="Application liveness check")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "investai-api"}


@router.get("/ready", summary="Application readiness check")
async def readiness_check(request: Request, response: Response) -> dict[str, str]:
    """Readiness requires the shared Redis protection dependency."""
    client = getattr(request.app.state, "redis_client", None)
    if client is None:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "dependency": "redis"}
    try:
        await run_in_threadpool(client.ping)
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "dependency": "redis"}
    return {"status": "ready", "dependency": "redis"}
