"""Regression tests for the trusted reverse-proxy IP boundary."""
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware


def _client_ip_app():
    app = FastAPI()

    @app.get("/client-ip")
    async def client_ip(request: Request):
        return {"client_ip": request.client.host if request.client else None}

    return app


def test_trusted_proxy_forwards_the_original_client_ip():
    app = ProxyHeadersMiddleware(_client_ip_app(), trusted_hosts="172.30.250.2")
    client = TestClient(app, client=("172.30.250.2", 41000))

    response = client.get("/client-ip", headers={
        "X-Forwarded-For": "198.51.100.44, 203.0.113.27"
    })

    assert response.status_code == 200
    # The rightmost untrusted hop is the client address appended by Nginx.
    assert response.json()["client_ip"] == "203.0.113.27"


def test_untrusted_peer_cannot_spoof_client_ip_with_forwarded_header():
    app = ProxyHeadersMiddleware(_client_ip_app(), trusted_hosts="172.30.250.2")
    client = TestClient(app, client=("172.30.250.9", 41000))

    response = client.get("/client-ip", headers={
        "X-Forwarded-For": "198.51.100.99"
    })

    assert response.status_code == 200
    assert response.json()["client_ip"] == "172.30.250.9"
