"""FastAPI dependency for provider resilience controls."""
from fastapi import HTTPException, Request, status

from app.security.provider_resilience import RedisProviderResilience

def get_provider_resilience(request: Request) -> RedisProviderResilience:
    """Return the process-wide Redis guard or fail closed."""
    guard = getattr(request.app.state, "provider_resilience", None)
    if not isinstance(guard, RedisProviderResilience):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Proteção compartilhada de provedores indisponível.",
        )
    return guard
