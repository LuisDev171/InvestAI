"""CI-only recovery smoke test that restarts isolated GitHub Actions services."""
from __future__ import annotations

import os
import subprocess
import time

from fastapi.testclient import TestClient

from app.main import app
from app.security.provider_resilience import ProviderResilienceUnavailable


def service_container(image: str) -> str:
    result = subprocess.run(
        ["docker", "ps", "--filter", f"ancestor={image}", "--format", "{{.ID}}"],
        check=True, capture_output=True, text=True,
    )
    matches = result.stdout.splitlines()
    if len(matches) != 1:
        raise RuntimeError(f"Esperado exatamente um container {image}; encontrados: {len(matches)}")
    return matches[0]


def docker(action: str, container_id: str) -> None:
    subprocess.run(["docker", action, container_id], check=True, capture_output=True, text=True)


def wait_until(check, description: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except Exception as exc:  # polling a dependency during recovery
            last_error = exc
        time.sleep(0.25)
    raise AssertionError(f"Dependência não recuperou: {description}; último erro={last_error!r}")


def main() -> None:
    if os.getenv("CI") != "true" or not os.getenv("REDIS_URL"):
        raise RuntimeError("Este teste só pode ser executado no CI isolado com REDIS_URL.")

    redis_id = service_container("redis:7-alpine")
    postgres_id = service_container("postgres:16-alpine")

    with TestClient(app) as client:
        redis = app.state.redis_client
        guard = app.state.provider_resilience

        docker("stop", redis_id)
        try:
            try:
                guard.acquire("ci-recovery-smoke")
            except ProviderResilienceUnavailable:
                pass
            else:
                raise AssertionError("A proteção não bloqueou chamadas durante a queda real do Redis.")
        finally:
            docker("start", redis_id)

        wait_until(lambda: redis.ping() is True, "Redis após restart")
        permit = guard.acquire("ci-recovery-smoke")
        assert permit.allowed, "Redis voltou, mas a proteção não retomou as chamadas."
        guard.record_success("ci-recovery-smoke", permit)

        docker("stop", postgres_id)
        try:
            response = client.get("/ready")
            assert response.status_code == 503, response.text
            assert response.json().get("dependency") == "postgresql", response.text
        finally:
            docker("start", postgres_id)

        wait_until(
            lambda: client.get("/ready").status_code == 200,
            "PostgreSQL e readiness após restart",
        )


if __name__ == "__main__":
    main()
