"""Application lifespan and shared infrastructure clients."""
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from redis import Redis

from app.core.config import get_settings
from app.security.provider_resilience import RedisProviderResilience


@asynccontextmanager
async def application_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create one Redis client per API process and expose fail-closed controls."""
    settings = get_settings()
    client = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=1.0,
        socket_timeout=1.0,
        health_check_interval=30,
    )
    app.state.redis_client = client
    app.state.provider_resilience = RedisProviderResilience(client)
    try:
        yield
    finally:
        try:
            client.close()
        finally:
            for attribute in ("redis_client", "provider_resilience"):
                if hasattr(app.state, attribute):
                    delattr(app.state, attribute)
