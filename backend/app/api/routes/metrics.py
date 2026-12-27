"""Prometheus scrape endpoint protected by the ADMIN role."""
from typing import Annotated
from fastapi import APIRouter, Depends, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from app.api.dependencies.auth import require_roles

router = APIRouter(tags=["observability"])

@router.get("/metrics", include_in_schema=False)
async def metrics(_admin: Annotated[object, Depends(require_roles("ADMIN"))]) -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
