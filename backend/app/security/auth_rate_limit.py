"""Redis-backed per-IP and per-identity limits for credential endpoints."""
import hashlib

from fastapi import HTTPException, Request
from redis.exceptions import RedisError

# Both keys deliberately share the action hash-tag so the Lua script remains
# atomic on Redis Cluster. The identity bucket is global across source IPs.
_INCREMENT = """
local ip_count = redis.call('INCR', KEYS[1])
if ip_count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
local ip_ttl = redis.call('TTL', KEYS[1])
local identity_count = redis.call('INCR', KEYS[2])
if identity_count == 1 then redis.call('EXPIRE', KEYS[2], ARGV[2]) end
local identity_ttl = redis.call('TTL', KEYS[2])
return {ip_count, ip_ttl, identity_count, identity_ttl}
"""


def enforce_auth_rate_limit(
    request: Request,
    *,
    action: str,
    identity: str,
    limit: int,
    window_seconds: int,
    ip_limit: int,
    ip_window_seconds: int,
) -> None:
    """Apply atomic per-IP and global per-identity fixed windows.

    The identity bucket is intentionally independent of remote IP so rotating
    source addresses cannot reset the limit for one account/email/token.
    Redis failures fail closed; the API does not silently disable this control.
    """
    client = getattr(request.app.state, "redis_client", None)
    if client is None:
        raise HTTPException(status_code=503, detail="Proteção de autenticação indisponível.")

    remote_ip = request.client.host if request.client else "unknown"
    action_tag = hashlib.sha256(action.encode("utf-8")).hexdigest()[:16]
    ip_digest = hashlib.sha256(remote_ip.encode("utf-8")).hexdigest()
    identity_digest = hashlib.sha256(identity.strip().lower().encode("utf-8")).hexdigest()

    # Redis Cluster hashes only the text inside braces. Sharing the action tag
    # keeps both keys in one slot, which is required by the atomic Lua script.
    key_prefix = f"investai:auth:rate:{{{action_tag}}}:{action}"
    ip_key = f"{key_prefix}:ip:{ip_digest}"
    identity_key = f"{key_prefix}:identity:{identity_digest}"

    try:
        ip_count, ip_ttl, identity_count, identity_ttl = client.eval(
            _INCREMENT,
            2,
            ip_key,
            identity_key,
            ip_window_seconds,
            window_seconds,
        )
    except RedisError as exc:
        raise HTTPException(
            status_code=503,
            detail="Proteção de autenticação indisponível.",
        ) from exc

    retry_after = 0
    if int(ip_count) > ip_limit:
        retry_after = max(retry_after, int(ip_ttl))
    if int(identity_count) > limit:
        retry_after = max(retry_after, int(identity_ttl))
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail="Muitas tentativas. Tente novamente mais tarde.",
            headers={"Retry-After": str(max(1, retry_after))},
        )
