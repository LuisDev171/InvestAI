"""Tests for pinned-IP provider transport; all network behavior is faked."""
import shutil
import socketserver
import subprocess
import tempfile
import threading
from pathlib import Path
import json
import time
import socket
import ssl

import pytest
from pydantic import BaseModel

from app.integrations.market_data.safe_transport import (
    ProviderTransportError,
    SafeProviderTransport,
)


class QuotePayload(BaseModel):
    symbol: str
    price: float


class FakeSocket:
    def __init__(self, response: bytes):
        self.response = response
        self.sent = b""
        self.timeout = None
        self.closed = False
        self.offset = 0

    def recv(self, max_bytes):
        chunk = self.response[self.offset:self.offset + max_bytes]
        self.offset += len(chunk)
        return chunk

    def settimeout(self, value):
        self.timeout = value

    def sendall(self, data):
        self.sent += data

    def makefile(self, mode):
        return io.BytesIO(self.response)

    def close(self):
        self.closed = True


class FakeTLSContext:
    def __init__(self):
        self.server_names = []

    def wrap_socket(self, sock, server_hostname):
        self.server_names.append(server_hostname)
        return sock


def dns_for(*addresses):
    return lambda host, port, type: [
        (socket.AF_INET6 if ":" in address else socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))
        for address in addresses
    ]


def http_response(body, *, status=200, content_type="application/json", extra_headers=""):
    encoded = body if isinstance(body, bytes) else body.encode()
    headers = f"HTTP/1.1 {status} Test\r\nContent-Type: {content_type}\r\nContent-Length: {len(encoded)}\r\n{extra_headers}\r\n"
    return headers.encode() + encoded


def make_transport(response, *, addresses=("8.8.8.8",), max_bytes=1024):
    fake_socket = FakeSocket(response)
    targets = []
    context = FakeTLSContext()

    def connector(address, timeout):
        targets.append((address, timeout))
        return fake_socket

    transport = SafeProviderTransport(
        allowed_hosts={"api.provider.example"},
        _test_resolver=dns_for(*addresses),
        _test_connector=connector,
        _test_tls_context=context,
        max_response_bytes=max_bytes,
        _test_readiness_waiter=lambda readable, writable, exceptional, timeout: (readable, [], []),
    )
    return transport, fake_socket, targets, context


def test_connects_to_validated_ip_and_keeps_hostname_for_tls_and_host_header():
    transport, sock, targets, context = make_transport(http_response('{"symbol":"ABC","price":12.5}'))
    result = transport.get_json("https://api.provider.example/v1", "/quotes", response_model=QuotePayload, headers={"X-Test": "included"})
    assert result.symbol == "ABC"
    assert len(targets) == 1
    assert targets[0][0] == ("8.8.8.8", 443)
    assert 0 < targets[0][1] <= 3.0
    assert context.server_names == ["api.provider.example"]
    assert b"Host: api.provider.example\r\n" in sock.sent
    assert b"GET /v1/quotes HTTP/1.1\r\n" in sock.sent
    assert b"X-Test: included" in sock.sent
    assert sock.closed


def test_dns_rebinding_after_preflight_cannot_change_connection_target():
    # The fake resolver returns the validated address; connector receives that literal
    # address directly and is never asked to resolve the hostname again.
    transport, _, targets, _ = make_transport(http_response("{}"), addresses=("8.8.4.4",))
    transport.get_json("https://api.provider.example", "/data")
    assert targets[0][0] == ("8.8.4.4", 443)


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_rejects_all_redirects(status):
    transport, *_ = make_transport(http_response("{}", status=status))
    with pytest.raises(ProviderTransportError, match="Redirecionamentos"):
        transport.get_json("https://api.provider.example", "/data")


def test_rejects_non_success_status():
    transport, *_ = make_transport(http_response("{}", status=503))
    with pytest.raises(ProviderTransportError, match="503"):
        transport.get_json("https://api.provider.example", "/data")


def test_rejects_invalid_status_and_excessively_long_content_length():
    invalid_status = b"HTTP/1.1 2000 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}"
    huge_length = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: " + (b"9" * 5000) + b"\r\n\r\n"
    for response in (invalid_status, huge_length):
        transport, *_ = make_transport(response)
        with pytest.raises(ProviderTransportError):
            transport.get_json("https://api.provider.example", "/data")


def test_rejects_missing_or_duplicate_content_length():
    for response in [
        b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{}",
        b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\nContent-Length: 2\r\n\r\n{}",
    ]:
        transport, *_ = make_transport(response)
        with pytest.raises(ProviderTransportError, match="Content-Length"):
            transport.get_json("https://api.provider.example", "/data")


def test_rejects_malformed_response_header_names_and_control_values():
    malformed_name = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length : 2\r\n\r\n{}"
    control_value = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nX-Test: bad\x01value\r\nContent-Length: 2\r\n\r\n{}"
    for response in (malformed_name, control_value):
        transport, *_ = make_transport(response)
        with pytest.raises(ProviderTransportError):
            transport.get_json("https://api.provider.example", "/data")


def test_rejects_chunked_and_compressed_responses():
    chunked = http_response("{}", extra_headers="Transfer-Encoding: chunked\r\n")
    compressed = http_response("{}", extra_headers="Content-Encoding: gzip\r\n")
    for response in (chunked, compressed):
        transport, *_ = make_transport(response)
        with pytest.raises(ProviderTransportError):
            transport.get_json("https://api.provider.example", "/data")


def test_rejects_truncated_body_and_oversized_headers():
    truncated = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 5\r\n\r\n{}"
    transport, *_ = make_transport(truncated)
    with pytest.raises(ProviderTransportError, match="truncado"):
        transport.get_json("https://api.provider.example", "/data")

    oversized = b"HTTP/1.1 200 OK\r\nX-Large: " + (b"a" * 128) + b"\r\nContent-Length: 2\r\nContent-Type: application/json\r\n\r\n{}"
    transport, *_ = make_transport(oversized)
    transport.max_header_bytes = 64
    with pytest.raises(ProviderTransportError, match="[Cc]abeçalhos"):
        transport.get_json("https://api.provider.example", "/data")


def test_rejects_oversized_body_before_reading_it():
    transport, *_ = make_transport(http_response("123456789"), max_bytes=8)
    with pytest.raises(ProviderTransportError, match="limite máximo"):
        transport.get_json("https://api.provider.example", "/data")


def test_rejects_wrong_content_type_and_malformed_json():
    wrong_type, *_ = make_transport(http_response("{}", content_type="text/html"))
    malformed, *_ = make_transport(http_response("{"))
    with pytest.raises(ProviderTransportError, match="Content-Type"):
        wrong_type.get_json("https://api.provider.example", "/data")
    with pytest.raises(ProviderTransportError):
        malformed.get_json("https://api.provider.example", "/data")


def test_rejects_non_utf8_json_body():
    invalid_utf8, *_ = make_transport(http_response(b"\xff"))
    with pytest.raises(ProviderTransportError, match="UTF-8"):
        invalid_utf8.get_json("https://api.provider.example", "/data")


def test_rejects_oversized_outbound_headers():
    transport, *_ = make_transport(http_response("{}"))
    with pytest.raises(ProviderTransportError, match="16 KiB"):
        transport.get_json(
            "https://api.provider.example",
            "/data",
            headers={"X-Large": "a" * 17_000},
        )


def test_rejects_nonstandard_json_constants_and_duplicate_keys():
    non_finite, *_ = make_transport(http_response('{"price": NaN}'))
    duplicate, *_ = make_transport(http_response('{"price": 10, "price": 20}'))
    with pytest.raises(ProviderTransportError, match="Constante JSON"):
        non_finite.get_json("https://api.provider.example", "/data")
    with pytest.raises(ProviderTransportError, match="duplicada"):
        duplicate.get_json("https://api.provider.example", "/data")


def test_validates_response_schema():
    transport, *_ = make_transport(http_response('{"symbol":"ABC"}'))
    with pytest.raises(ProviderTransportError, match="schema"):
        transport.get_json("https://api.provider.example", "/data", response_model=QuotePayload)


@pytest.mark.parametrize("path", ["https://evil.example/x", "//evil.example/x", "/x\r\nHost: evil", "/x#fragment"])
def test_rejects_origin_switch_and_header_injection_paths(path):
    transport, *_ = make_transport(http_response("{}"))
    with pytest.raises(ProviderTransportError):
        transport.get_json("https://api.provider.example", path)


def test_rejects_reserved_and_injected_request_headers():
    transport, *_ = make_transport(http_response("{}"))
    with pytest.raises(ProviderTransportError):
        transport.get_json("https://api.provider.example", "/data", headers={"Host": "evil.example"})
    with pytest.raises(ProviderTransportError):
        transport.get_json("https://api.provider.example", "/data", headers={"X-Test": "ok\r\nHost: evil"})


def test_default_tls_context_requires_certificate_and_hostname_validation():
    transport = SafeProviderTransport(allowed_hosts={"api.provider.example"})
    assert transport.tls_context.verify_mode == ssl.CERT_REQUIRED
    assert transport.tls_context.check_hostname
    assert transport.tls_context.minimum_version >= ssl.TLSVersion.TLSv1_2


def test_rejects_insecure_custom_tls_context():
    with pytest.raises(ValueError, match="contexto TLS"):
        SafeProviderTransport(
            allowed_hosts={"api.provider.example"},
            _test_tls_context=ssl._create_unverified_context(),
        )


def test_rejects_non_ascii_or_whitespace_request_paths_and_headers():
    transport, *_ = make_transport(http_response("{}"))
    for path in ("/cotação", "/path with space", "/back\\\\slash"):
        with pytest.raises(ProviderTransportError):
            transport.get_json("https://api.provider.example", path)
    with pytest.raises(ProviderTransportError, match="ASCII visíveis"):
        transport.get_json("https://api.provider.example", "/data", headers={"X-Name": "café"})


def test_enforces_one_absolute_response_read_deadline():
    fake_socket = FakeSocket(http_response("{}"))
    transport = SafeProviderTransport(
        allowed_hosts={"api.provider.example"},
        _test_resolver=dns_for("8.8.8.8"),
        _test_connector=lambda address, timeout: fake_socket,
        _test_tls_context=FakeTLSContext(),
        _test_readiness_waiter=lambda readable, writable, exceptional, timeout: ([], [], []),
        read_timeout=0.01,
    )
    with pytest.raises(ProviderTransportError, match="Tempo total de leitura"):
        transport.get_json("https://api.provider.example", "/data")


def test_rejects_private_dns_before_connecting():
    transport, *_ = make_transport(http_response("{}"), addresses=("127.0.0.1",))
    with pytest.raises(ProviderTransportError, match="globalmente roteável"):
        transport.get_json("https://api.provider.example", "/data")



def _start_controlled_https_server(cert_path, key_path, response):
    listener = socketserver.TCPServer(("127.0.0.1", 0), None)
    listener.timeout = 3
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(str(cert_path), str(key_path))
    observed = {"sni": [], "request": [], "errors": []}

    def capture_sni(_ssl_socket, server_name, _context):
        observed["sni"].append(server_name)

    server_context.set_servername_callback(capture_sni)

    def serve():
        try:
            raw, _ = listener.get_request()
            with raw:
                with server_context.wrap_socket(raw, server_side=True) as secure:
                    observed["request"].append(secure.recv(4096))
                    secure.sendall(response)
        except Exception as exc:
            observed["errors"].append(exc)
        finally:
            listener.server_close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return listener.server_address[1], thread, observed


def _create_test_certificate(directory):
    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("OpenSSL CLI is required for the controlled HTTPS integration test.")
    cert_path = Path(directory) / "server.crt"
    key_path = Path(directory) / "server.key"
    subprocess.run(
        [
            openssl, "req", "-x509", "-newkey", "rsa:2048",
            "-keyout", str(key_path), "-out", str(cert_path),
            "-days", "2", "-nodes", "-subj", "/CN=api.provider.example",
            "-addext", "subjectAltName=DNS:api.provider.example",
            "-addext", "basicConstraints=critical,CA:TRUE",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return cert_path, key_path


def test_real_tls_handshake_with_controlled_local_https_server():
    response = http_response('{"symbol":"TLS","price":42.0}')
    with tempfile.TemporaryDirectory() as directory:
        cert_path, key_path = _create_test_certificate(directory)
        port, thread, observed = _start_controlled_https_server(cert_path, key_path, response)
        client_context = ssl.create_default_context(cafile=str(cert_path))

        def pinned_test_connector(validated_address, timeout):
            assert validated_address == ("8.8.8.8", 443)
            # Test-only bridge: the preflight sees a public test IP, while this
            # connector maps it to the loopback TLS fixture without public egress.
            return socket.create_connection(("127.0.0.1", port), timeout=timeout)

        transport = SafeProviderTransport(
            allowed_hosts={"api.provider.example"},
            _test_resolver=dns_for("8.8.8.8"),
            _test_connector=pinned_test_connector,
            _test_tls_context=client_context,
        )
        result = transport.get_json(
            "https://api.provider.example",
            "/health",
            response_model=QuotePayload,
        )
        thread.join(timeout=3)

        assert result.symbol == "TLS"
        assert result.price == 42.0
        assert not thread.is_alive()
        assert observed["sni"] == ["api.provider.example"]
        assert b"Host: api.provider.example" in observed["request"][0]
        assert b"GET /health HTTP/1.1" in observed["request"][0]


def test_real_tls_handshake_rejects_hostname_mismatch():
    with tempfile.TemporaryDirectory() as directory:
        cert_path, key_path = _create_test_certificate(directory)
        port, thread, observed = _start_controlled_https_server(
            cert_path, key_path, http_response("{}")
        )
        client_context = ssl.create_default_context(cafile=str(cert_path))

        def pinned_test_connector(validated_address, timeout):
            assert validated_address == ("8.8.8.8", 443)
            return socket.create_connection(("127.0.0.1", port), timeout=timeout)

        transport = SafeProviderTransport(
            allowed_hosts={"wrong.provider.example"},
            _test_resolver=dns_for("8.8.8.8"),
            _test_connector=pinned_test_connector,
            _test_tls_context=client_context,
        )
        with pytest.raises(ProviderTransportError, match="conexão HTTPS segura"):
            transport.get_json("https://wrong.provider.example", "/health")
        thread.join(timeout=3)
        assert observed["sni"] == ["wrong.provider.example"]



def test_dns_resolution_has_a_hard_deadline_and_bounded_workers(monkeypatch):
    def blocked_dns(*args, **kwargs):
        time.sleep(0.15)
        return dns_for("8.8.8.8")(*args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", blocked_dns)
    transport = SafeProviderTransport(
        allowed_hosts={"api.provider.example"},
        resolver_timeout=0.02,
    )
    started = time.monotonic()
    with pytest.raises(ProviderTransportError, match="resolução DNS excedido"):
        transport.get_json("https://api.provider.example", "/data")
    assert time.monotonic() - started < 0.10


def test_total_connection_budget_is_shared_across_all_resolved_ips():
    attempts = []
    class TimeoutSocket(FakeSocket):
        pass

    def slow_connector(address, timeout):
        attempts.append((address, timeout))
        time.sleep(timeout)
        raise socket.timeout("connect budget exhausted")

    transport = SafeProviderTransport(
        allowed_hosts={"api.provider.example"},
        connect_timeout=0.03,
        _test_resolver=dns_for("8.8.8.8", "1.1.1.1", "9.9.9.9"),
        _test_connector=slow_connector,
    )
    started = time.monotonic()
    with pytest.raises(ProviderTransportError, match="conexão HTTPS segura"):
        transport.get_json("https://api.provider.example", "/data")
    elapsed = time.monotonic() - started
    assert len(attempts) == 1
    assert elapsed < 0.10


def test_production_constructor_does_not_accept_public_connector_or_resolver_hooks():
    import inspect
    parameters = inspect.signature(SafeProviderTransport).parameters
    assert "resolver" not in parameters
    assert "connector" not in parameters
    assert "readiness_waiter" not in parameters



def test_rejects_credentials_until_a_secret_manager_is_integrated():
    transport, *_ = make_transport(http_response("{}"))
    for header in ("Authorization", "Proxy-Authorization", "Cookie", "Set-Cookie"):
        with pytest.raises(ProviderTransportError, match="gestor de segredos"):
            transport.get_json(
                "https://api.provider.example",
                "/data",
                headers={header: "Bearer should-not-be-forwarded"},
            )


def test_rejects_duplicate_request_headers_case_insensitively():
    transport, *_ = make_transport(http_response("{}"))
    with pytest.raises(ProviderTransportError, match="duplicados"):
        transport.get_json(
            "https://api.provider.example",
            "/data",
            headers={"X-Trace": "one", "x-trace": "two"},
        )



@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan"), True])
def test_rejects_non_finite_or_invalid_timeouts(timeout):
    with pytest.raises(ValueError, match="finitos e positivos"):
        SafeProviderTransport(
            allowed_hosts={"api.provider.example"},
            connect_timeout=timeout,
        )


@pytest.mark.parametrize("limit", [0, -1, 10_000_001, True, 1.5])
def test_rejects_invalid_or_excessive_response_byte_limits(limit):
    with pytest.raises(ValueError, match="limites absolutos"):
        SafeProviderTransport(
            allowed_hosts={"api.provider.example"},
            max_response_bytes=limit,
        )


def test_rejects_excessive_header_byte_limit():
    with pytest.raises(ValueError, match="limites absolutos"):
        SafeProviderTransport(
            allowed_hosts={"api.provider.example"},
            max_header_bytes=65_537,
        )



def test_rejects_unbounded_timeout_and_invalid_allowlist_inputs():
    with pytest.raises(ValueError, match="no máximo 60"):
        SafeProviderTransport(
            allowed_hosts={"api.provider.example"},
            connect_timeout=10**1000,
        )
    for allowlist in (set(), "", {"api.provider.example", ""}, {"api.provider.example", None}):
        with pytest.raises(ValueError, match="allowlist"):
            SafeProviderTransport(allowed_hosts=allowlist)
