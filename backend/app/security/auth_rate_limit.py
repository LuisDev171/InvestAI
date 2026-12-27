"""Redis-backed per-IP and per-identity limits for credential endpoints."""
import hashlib
from fastapi import HTTPException, Request
from redis.exceptions import RedisError

_INCREMENT = """
local ip_count = redis.call('INCR', KEYS[1])
if ip_count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
local ip_ttl = redis.call('TTL', KEYS[1])
local identity_count = redis.call('INCR', KEYS[2])
if identity_count == 1 then redis.call('EXPIRE', KEYS[2], ARGV[2]) end
local identity_ttl = redis.call('TTL', KEYS[2])
return {ip_count, ip_ttl, identity_count, identity_ttl}
"""

def enforce_auth_rate_limit(request: Request, *, action: str, identity: str,
                            limit: int, window_seconds: int,
                            ip_limit: int, ip_window_seconds: int) -> None:
    """Apply two atomic fixed-window buckets and fail closed if Redis is unavailable."""
    client = getattr(request.app.state, "redis_client", None)
    if client is None:
        raise HTTPException(status_code=503, detail="Proteção de autenticação indisponível.")
    remote_ip = request.client.host if request.client else "unknown"
    ip_digest = hashlib.sha256(f"{action}\\0{remote_ip}".encode("utf-8")).hexdigest()
    identity_digest = hashlib.sha256(
        f"{action}\\0{remote_ip}\\0{identity.strip().lower()}".encode("utf-8")
    ).hexdigest()
    ip_key = f"investai:auth:rate:{{{ip_digest}}}:{action}:ip"
    identity_key = f"investai:auth:rate:{{{ip_digest}}}:{action}:identity:{identity_digest}"
    try:
        ip_count, ip_ttl, identity_count, identity_ttl = client.eval(
            _INCREMENT, 2, ip_key, identity_key, ip_window_seconds, window_seconds
        )
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Proteção de autenticação indisponível.") from exc
    retry_after = 0
    if int(ip_count) > ip_limit:
        retry_after = max(retry_after, int(ip_ttl))
    if int(identity_count) > limit:
        retry_after = max(retry_after, int(identity_ttl))
    if retry_after:
        raise HTTPException(status_code=429, detail="Muitas tentativas. Tente novamente mais tarde.",
                            headers={"Retry-After": str(max(1, retry_after))})
