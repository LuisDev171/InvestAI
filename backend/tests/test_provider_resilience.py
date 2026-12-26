import os
import time
import pytest
from redis import Redis
from app.security.provider_resilience import ProviderResilienceUnavailable, RedisProviderResilience

@pytest.fixture()
def redis_client():
    url=os.getenv("REDIS_URL")
    if not url: pytest.skip("REDIS_URL não configurada.")
    client=Redis.from_url(url,decode_responses=True,socket_timeout=2)
    try: client.ping()
    except Exception as exc: pytest.skip(f"Redis indisponível: {exc}")
    client.flushdb()
    yield client
    client.flushdb(); client.close()

def test_rate_limit_shared_between_instances(redis_client):
    a=RedisProviderResilience(redis_client,rate_capacity=2,rate_refill_per_second=0.001)
    b=RedisProviderResilience(redis_client,rate_capacity=2,rate_refill_per_second=0.001)
    assert a.acquire("provider").allowed
    assert b.acquire("provider").allowed
    assert not a.acquire("provider").allowed

def test_circuit_opens_after_failure_threshold(redis_client):
    g=RedisProviderResilience(redis_client,rate_capacity=20,circuit_failure_threshold=2)
    for _ in range(2):
        p=g.acquire("provider"); assert p.allowed; g.record_failure("provider",p)
    denied=g.acquire("provider")
    assert not denied.allowed and denied.circuit_state=="open"

def test_half_open_allows_one_probe_and_closes_on_success(redis_client):
    g=RedisProviderResilience(redis_client,rate_capacity=20,circuit_failure_threshold=1,circuit_reset_seconds=.03,half_open_lease_seconds=1)
    p=g.acquire("provider"); g.record_failure("provider",p); time.sleep(.05)
    probe=g.acquire("provider"); other=g.acquire("provider")
    assert probe.allowed and probe.circuit_state=="half_open"
    assert not other.allowed
    g.record_success("provider",probe)
    recovered=g.acquire("provider")
    assert recovered.allowed and recovered.circuit_state=="closed"

def test_half_open_failure_reopens(redis_client):
    g=RedisProviderResilience(redis_client,rate_capacity=20,circuit_failure_threshold=1,circuit_reset_seconds=.03)
    p=g.acquire("provider"); g.record_failure("provider",p); time.sleep(.05)
    probe=g.acquire("provider"); assert probe.allowed
    g.record_failure("provider",probe)
    assert g.acquire("provider").circuit_state=="open"

def test_stale_inflight_result_cannot_close_open_circuit(redis_client):
    g=RedisProviderResilience(redis_client,rate_capacity=20,circuit_failure_threshold=1)
    older=g.acquire("provider"); failing=g.acquire("provider")
    g.record_failure("provider",failing); g.record_success("provider",older)
    denied=g.acquire("provider")
    assert not denied.allowed and denied.circuit_state=="open"

def test_redis_outage_fails_closed():
    class Broken:
        def eval(self,*args,**kwargs): raise OSError("offline")
    with pytest.raises(ProviderResilienceUnavailable):
        RedisProviderResilience(Broken()).acquire("provider")

@pytest.mark.parametrize("kwargs",[{"rate_capacity":True},{"rate_refill_per_second":float("inf")},{"circuit_failure_threshold":0},{"circuit_reset_seconds":0}])
def test_invalid_policy_rejected(redis_client,kwargs):
    with pytest.raises(ValueError): RedisProviderResilience(redis_client,**kwargs)

def test_concurrent_requests_never_exceed_shared_bucket(redis_client):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    guards=[RedisProviderResilience(redis_client,rate_capacity=7,rate_refill_per_second=0.001) for _ in range(4)]
    results=[]; lock=threading.Lock()
    def attempt(index):
        result=guards[index % len(guards)].acquire("provider-concurrent")
        with lock: results.append(result.allowed)
    with ThreadPoolExecutor(max_workers=20) as pool:
        futures=[pool.submit(attempt,i) for i in range(40)]
        for future in futures: future.result()
    assert sum(results)==7

def test_corrupted_circuit_state_fails_closed(redis_client):
    guard=RedisProviderResilience(redis_client)
    _,circuit_key,_=guard._keys("provider-corrupt")
    redis_client.hset(circuit_key,"state","unknown")
    with pytest.raises(ProviderResilienceUnavailable):
        guard.acquire("provider-corrupt")


def test_concurrent_half_open_requests_allow_exactly_one_probe(redis_client):
    from concurrent.futures import ThreadPoolExecutor

    guard = RedisProviderResilience(
        redis_client,
        rate_capacity=30,
        circuit_failure_threshold=1,
        circuit_reset_seconds=0.03,
        half_open_lease_seconds=1,
    )
    failed = guard.acquire("provider-half-open-race")
    guard.record_failure("provider-half-open-race", failed)
    time.sleep(0.05)

    def attempt(_):
        return guard.acquire("provider-half-open-race")

    with ThreadPoolExecutor(max_workers=16) as pool:
        permits = list(pool.map(attempt, range(32)))

    probes = [permit for permit in permits if permit.allowed]
    assert len(probes) == 1
    assert probes[0].circuit_state == "half_open"
    guard.record_success("provider-half-open-race", probes[0])
    recovered = guard.acquire("provider-half-open-race")
    assert recovered.allowed and recovered.circuit_state == "closed"
