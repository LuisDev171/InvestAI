"""Redis-backed rate limits for credential endpoints; fail closed on Redis errors."""
import hashlib
from fastapi import HTTPException, Request
from redis.exceptions import RedisError

_INCREMENT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
local ttl = redis.call('TTL', KEYS[1])
return {count, ttl}
"""

def enforce_auth_rate_limit(request: Request, *, action: str, identity: str,
                            limit: int, window_seconds: int) -> None:
    """Apply an atomic fixed-window limit scoped to remote IP and identity."""
    client = getattr(request.app.state, "redis_client", None)
    if client is None:
        raise HTTPException(status_code=503, detail="Proteção de autenticação indisponível.")
    remote_ip = request.client.host if request.client else "unknown"
    material = f"{action}\0{remote_ip}\0{identity.strip().lower()}"
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    key = f"investai:auth:rate:{action}:{digest}"
    try:
        count, ttl = client.eval(_INCREMENT, 1, key, window_seconds)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Proteção de autenticação indisponível.") from exc
    if int(count) > limit:
        raise HTTPException(status_code=429, detail="Muitas tentativas. Tente novamente mais tarde.",
                            headers={"Retry-After": str(max(1, int(ttl)))})
