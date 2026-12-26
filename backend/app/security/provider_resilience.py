"""Redis-backed provider rate limiting and circuit breaking."""
from __future__ import annotations
import hashlib
import math
import secrets
from dataclasses import dataclass
from typing import Any, Protocol

class RedisEvaluator(Protocol):
    def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> Any: ...

class ProviderResilienceUnavailable(RuntimeError):
    """Redis protection unavailable; provider calls must fail closed."""

@dataclass(frozen=True, slots=True)
class ProviderPermit:
    allowed: bool
    circuit_state: str
    probe_token: str | None = None

_RATE = """
local k=KEYS[1]; local cap=tonumber(ARGV[1]); local refill=tonumber(ARGV[2]); local cost=tonumber(ARGV[3]); local ttl=tonumber(ARGV[4])
local t=redis.call('TIME'); local now=tonumber(t[1])+tonumber(t[2])/1000000
local v=redis.call('HMGET',k,'tokens','updated'); local tokens=tonumber(v[1]) or cap; local updated=tonumber(v[2]) or now
tokens=math.min(cap,tokens+math.max(0,now-updated)*refill)
local allowed=0; local retry=0
if tokens>=cost then tokens=tokens-cost; allowed=1 else retry=math.ceil(((cost-tokens)/refill)*1000) end
redis.call('HSET',k,'tokens',tokens,'updated',now); redis.call('PEXPIRE',k,ttl)
return {allowed,tokens,retry}
"""
_ACQUIRE = """
local s=KEYS[1]; local p=KEYS[2]; local reset=tonumber(ARGV[1]); local lease=tonumber(ARGV[2]); local token=ARGV[3]
local t=redis.call('TIME'); local now=tonumber(t[1])*1000+math.floor(tonumber(t[2])/1000)
local state=redis.call('HGET',s,'state') or 'closed'
if state~='closed' and state~='open' and state~='half_open' then return redis.error_reply('invalid circuit state') end
if state=='open' then
 local opened=tonumber(redis.call('HGET',s,'opened_at') or '0'); local remain=reset-(now-opened)
 if remain>0 then return {0,'open',remain} end
 redis.call('HSET',s,'state','half_open'); state='half_open'
end
if state=='half_open' then
 if redis.call('SET',p,token,'NX','PX',lease) then return {1,'half_open',0} end
 return {0,'half_open',lease}
end
return {1,'closed',0}
"""
_RECORD = """
local s=KEYS[1]; local p=KEYS[2]; local outcome=ARGV[1]; local threshold=tonumber(ARGV[2]); local token=ARGV[3]
local t=redis.call('TIME'); local now=tonumber(t[1])*1000+math.floor(tonumber(t[2])/1000)
local state=redis.call('HGET',s,'state') or 'closed'
if state~='closed' and state~='open' and state~='half_open' then return redis.error_reply('invalid circuit state') end
if state=='open' then return state end
if state=='half_open' then
 local current=redis.call('GET',p)
 if not current or current~=token or token=='' then return state end
 if outcome=='success' then redis.call('HSET',s,'state','closed','failures',0)
 else redis.call('HSET',s,'state','open','opened_at',now) end
 redis.call('DEL',p); return redis.call('HGET',s,'state')
end
if outcome=='success' then redis.call('HSET',s,'failures',0)
else local n=redis.call('HINCRBY',s,'failures',1); if n>=threshold then redis.call('HSET',s,'state','open','opened_at',now) end end
return redis.call('HGET',s,'state') or 'closed'
"""
_RELEASE = """
if ARGV[1]~='' and redis.call('GET',KEYS[1])==ARGV[1] then return redis.call('DEL',KEYS[1]) end
return 0
"""

class RedisProviderResilience:
    """Atomic controls shared across replicas through Redis Lua scripts."""
    def __init__(self, redis: RedisEvaluator, *, namespace: str="investai:provider",
                 rate_capacity: int=60, rate_refill_per_second: float=1.0,
                 circuit_failure_threshold: int=5, circuit_reset_seconds: float=30.0,
                 half_open_lease_seconds: float=30.0):
        if not isinstance(namespace,str) or not namespace or len(namespace)>64:
            raise ValueError("Namespace inválido.")
        if isinstance(rate_capacity,bool) or not isinstance(rate_capacity,int) or rate_capacity<1:
            raise ValueError("rate_capacity deve ser inteiro positivo.")
        if isinstance(rate_refill_per_second,bool) or not isinstance(rate_refill_per_second,(int,float)) or not math.isfinite(rate_refill_per_second) or rate_refill_per_second<=0:
            raise ValueError("rate_refill_per_second deve ser finito e positivo.")
        if isinstance(circuit_failure_threshold,bool) or not isinstance(circuit_failure_threshold,int) or circuit_failure_threshold<1:
            raise ValueError("circuit_failure_threshold deve ser inteiro positivo.")
        for value,name in ((circuit_reset_seconds,"circuit_reset_seconds"),(half_open_lease_seconds,"half_open_lease_seconds")):
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0 or value>3600:
                raise ValueError(f"{name} deve ser finito, positivo e de no máximo 3600 segundos.")
        self.redis=redis; self.namespace=namespace; self.rate_capacity=rate_capacity
        self.rate_refill_per_second=float(rate_refill_per_second)
        self.failure_threshold=circuit_failure_threshold
        self.reset_ms=math.ceil(circuit_reset_seconds*1000)
        self.lease_ms=math.ceil(half_open_lease_seconds*1000)

    def _keys(self, provider: str):
        if not isinstance(provider,str) or not provider.strip() or len(provider)>128:
            raise ValueError("Identificador do provedor inválido.")
        digest=hashlib.sha256(provider.strip().lower().encode()).hexdigest()
        root=f"{self.namespace}:{digest}"
        return f"{root}:rate",f"{root}:circuit",f"{root}:probe"

    def acquire(self, provider: str, *, cost: int=1) -> ProviderPermit:
        if isinstance(cost,bool) or not isinstance(cost,int) or cost<1 or cost>self.rate_capacity:
            raise ValueError("cost deve ser inteiro entre 1 e rate_capacity.")
        rate_key,circuit_key,probe_key=self._keys(provider); token=secrets.token_urlsafe(24)
        try:
            circuit=self.redis.eval(_ACQUIRE,2,circuit_key,probe_key,self.reset_ms,self.lease_ms,token)
            allowed,state=bool(int(circuit[0])),str(circuit[1])
            if not allowed: return ProviderPermit(False,state)
            ttl=max(60000,math.ceil(self.rate_capacity/self.rate_refill_per_second*2000))
            rate=self.redis.eval(_RATE,1,rate_key,self.rate_capacity,self.rate_refill_per_second,cost,ttl)
            if not bool(int(rate[0])):
                if state=="half_open": self.redis.eval(_RELEASE,1,probe_key,token)
                return ProviderPermit(False,"rate_limited")
            return ProviderPermit(True,state,token if state=="half_open" else None)
        except Exception as exc:
            raise ProviderResilienceUnavailable("Redis indisponível; chamada ao provedor bloqueada.") from exc

    def record_success(self,provider: str,permit: ProviderPermit): self._record(provider,permit,"success")
    def record_failure(self,provider: str,permit: ProviderPermit): self._record(provider,permit,"failure")

    def _record(self,provider: str,permit: ProviderPermit,outcome: str):
        if not permit.allowed: raise ValueError("Não é possível registrar resultado sem permissão válida.")
        _,circuit_key,probe_key=self._keys(provider)
        try:
            self.redis.eval(_RECORD,2,circuit_key,probe_key,outcome,self.failure_threshold,permit.probe_token or "")
        except Exception as exc:
            raise ProviderResilienceUnavailable("Não foi possível registrar o resultado no Redis.") from exc
