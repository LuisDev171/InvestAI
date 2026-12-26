"""Pinned-IP HTTPS transport for future provider adapters.

This module intentionally supports only bounded JSON GET responses with an explicit
Content-Length. It connects to an IP returned by the endpoint preflight, while TLS
certificate validation and SNI continue to use the allowlisted hostname.
"""
from __future__ import annotations

import json
import re
import select
import socket
import time
import ssl
import queue
import threading
import math
from collections.abc import Callable, Collection, Mapping
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, ValidationError

from app.security.provider_endpoint import (
    ProviderEndpointError,
    validate_provider_endpoint,
)


class ProviderTransportError(RuntimeError):
    """A provider response or connection violated the transport contract."""


_DNS_WORKERS = threading.BoundedSemaphore(4)
_MAX_RESPONSE_BYTES_HARD_CAP = 10_000_000
_MAX_HEADER_BYTES_HARD_CAP = 65_536


class SafeProviderTransport:
    """Small synchronous HTTPS client with DNS pinning and strict response bounds.

    No redirects, proxies, cookies, compression, chunked transfer, or implicit
    second DNS lookup are used. Each connection targets a prevalidated IP directly.
    """

    def __init__(
        self,
        *,
        allowed_hosts: Collection[str],
        connect_timeout: float = 3.0,
        read_timeout: float = 5.0,
        max_response_bytes: int = 1_000_000,
        max_header_bytes: int = 16_384,
        resolver_timeout: float = 2.0,
        _test_resolver: Callable | None = None,
        _test_connector: Callable | None = None,
        _test_tls_context: ssl.SSLContext | None = None,
        _test_readiness_waiter: Callable | None = None,
    ) -> None:
        timeouts = (connect_timeout, read_timeout, resolver_timeout)
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or (isinstance(value, float) and not math.isfinite(value))
            or value <= 0
            or value > 60
            for value in timeouts
        ):
            raise ValueError("Todos os timeouts devem ser números finitos, positivos e de no máximo 60 segundos.")
        if (isinstance(max_response_bytes, bool) or not isinstance(max_response_bytes, int)
                or isinstance(max_header_bytes, bool) or not isinstance(max_header_bytes, int)
                or not 0 < max_response_bytes <= _MAX_RESPONSE_BYTES_HARD_CAP
                or not 0 < max_header_bytes <= _MAX_HEADER_BYTES_HARD_CAP):
            raise ValueError("Limites de resposta devem ser inteiros positivos e respeitar os limites absolutos.")
        if isinstance(allowed_hosts, (str, bytes)) or not allowed_hosts:
            raise ValueError("A allowlist deve ser uma coleção não vazia de hostnames.")
        if any(not isinstance(host, str) or not host.strip() for host in allowed_hosts):
            raise ValueError("A allowlist contém hostname inválido.")
        self.allowed_hosts = frozenset(allowed_hosts)
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.max_response_bytes = max_response_bytes
        self.max_header_bytes = max_header_bytes
        self.resolver_timeout = resolver_timeout
        # Private seams exist solely for deterministic unit/integration tests.
        self._resolver = _test_resolver or socket.getaddrinfo
        self._connector = _test_connector or socket.create_connection
        self._readiness_waiter = _test_readiness_waiter or select.select
        self.tls_context = _test_tls_context or ssl.create_default_context()
        if _test_tls_context is None:
            self.tls_context.minimum_version = ssl.TLSVersion.TLSv1_2
        if isinstance(self.tls_context, ssl.SSLContext):
            if (
                self.tls_context.verify_mode != ssl.CERT_REQUIRED
                or not self.tls_context.check_hostname
                or self.tls_context.minimum_version < ssl.TLSVersion.TLSv1_2
            ):
                raise ValueError("O contexto TLS deve validar hostname/certificado e exigir TLS 1.2 ou superior.")

    @staticmethod
    def _validate_request_path(path: str) -> str:
        if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
            raise ProviderTransportError("O caminho da requisição deve ser relativo à origem e começar com uma única barra.")
        if not path.isascii() or any(ord(char) < 33 or ord(char) > 126 for char in path) or "\\" in path:
            raise ProviderTransportError("O caminho deve usar ASCII visível, sem espaços, controles ou barras invertidas.")
        parsed = urlsplit(path)
        if parsed.scheme or parsed.netloc or parsed.fragment:
            raise ProviderTransportError("O caminho não pode trocar a origem nem conter fragmento.")
        return parsed.path + (("?" + parsed.query) if parsed.query else "")

    def get_json(
        self,
        base_url: str,
        path: str,
        *,
        response_model: type[BaseModel] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Any:
        """Perform a bounded GET and optionally validate its JSON against Pydantic."""
        safe_headers = self._validate_headers(headers or {})
        validated_path = self._validate_request_path(path)
        try:
            endpoint = self._validate_endpoint_with_deadline(base_url)
            base_path = urlsplit(base_url).path.rstrip("/")
            request_target = self._validate_request_path(base_path + validated_path)
        except (ProviderEndpointError, ValueError) as exc:
            raise ProviderTransportError(str(exc)) from exc

        last_error: Exception | None = None
        connection_deadline = time.monotonic() + self.connect_timeout
        for address in endpoint.addresses:
            remaining = connection_deadline - time.monotonic()
            if remaining <= 0:
                break
            attempt_timeout = min(self.connect_timeout, remaining)
            raw_socket = None
            tls_socket = None
            try:
                # Connect to the literal validated IP: no DNS lookup occurs here.
                raw_socket = self._connector((address, endpoint.port), timeout=attempt_timeout)
                remaining = connection_deadline - time.monotonic()
                if remaining <= 0:
                    raise ProviderTransportError("Prazo total de conexão HTTPS excedido.")
                raw_socket.settimeout(remaining)
                tls_socket = self.tls_context.wrap_socket(raw_socket, server_hostname=endpoint.hostname)
                remaining = connection_deadline - time.monotonic()
                if remaining <= 0:
                    raise ProviderTransportError("Prazo total de conexão HTTPS excedido.")
                tls_socket.settimeout(remaining)
                self._send_request(tls_socket, endpoint.hostname, request_target, safe_headers)
                payload = self._read_json_response(tls_socket)
                decoded = json.loads(
                    payload,
                    parse_constant=self._reject_json_constant,
                    object_pairs_hook=self._reject_duplicate_json_keys,
                )
                if response_model is not None:
                    try:
                        return response_model.model_validate(decoded)
                    except ValidationError as exc:
                        raise ProviderTransportError("A resposta JSON não corresponde ao schema esperado.") from exc
                return decoded
            except ProviderTransportError:
                raise
            except (OSError, ssl.SSLError, json.JSONDecodeError, UnicodeDecodeError, RecursionError) as exc:
                last_error = exc
                if time.monotonic() >= connection_deadline:
                    break
            finally:
                if tls_socket is not None:
                    tls_socket.close()
                elif raw_socket is not None:
                    raw_socket.close()
        raise ProviderTransportError("Não foi possível concluir uma conexão HTTPS segura com os IPs validados.") from last_error

    def _validate_endpoint_with_deadline(self, base_url: str):
        """Run blocking system DNS behind a bounded, process-wide worker budget.

        Timed-out resolver threads are daemonized and retain their semaphore slot
        until they exit, so a stuck system resolver cannot create unbounded threads.
        """
        dns_deadline = time.monotonic() + self.resolver_timeout
        if not _DNS_WORKERS.acquire(timeout=max(0.0, dns_deadline - time.monotonic())):
            raise ProviderTransportError("Limite global de consultas DNS concorrentes atingido.")
        result_queue: queue.Queue = queue.Queue(maxsize=1)

        def resolve() -> None:
            try:
                result_queue.put((True, validate_provider_endpoint(
                    base_url, allowed_hosts=self.allowed_hosts, resolver=self._resolver
                )))
            except Exception as exc:
                result_queue.put((False, exc))
            finally:
                _DNS_WORKERS.release()

        worker = threading.Thread(target=resolve, name="investai-provider-dns", daemon=True)
        try:
            worker.start()
        except RuntimeError as exc:
            _DNS_WORKERS.release()
            raise ProviderTransportError("Não foi possível iniciar a resolução DNS isolada.") from exc
        try:
            remaining = dns_deadline - time.monotonic()
            if remaining <= 0:
                raise queue.Empty
            succeeded, result = result_queue.get(timeout=remaining)
            if time.monotonic() > dns_deadline:
                raise queue.Empty
        except queue.Empty as exc:
            raise ProviderTransportError("Prazo máximo de resolução DNS excedido.") from exc
        if not succeeded:
            if isinstance(result, ProviderEndpointError):
                raise result
            raise ProviderTransportError("Falha inesperada na resolução DNS.") from result
        return result

    @staticmethod
    def _reject_json_constant(value: str) -> Any:
        raise ProviderTransportError(f"Constante JSON não permitida: {value}.")

    @staticmethod
    def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ProviderTransportError(f"Chave JSON duplicada: {key}.")
            result[key] = value
        return result

    @staticmethod
    def _validate_headers(headers: Mapping[str, str]) -> dict[str, str]:
        result: dict[str, str] = {}
        reserved = {"host", "connection", "content-length", "transfer-encoding", "accept-encoding", "authorization", "proxy-authorization", "cookie", "set-cookie"}
        for name, value in headers.items():
            if not isinstance(name, str) or not isinstance(value, str):
                raise ProviderTransportError("Cabeçalhos devem conter nomes e valores textuais.")
            if not name or any(ch in name for ch in "\r\n:") or any(ord(ch) < 33 or ord(ch) > 126 for ch in name):
                raise ProviderTransportError("Nome de cabeçalho inválido.")
            if name.lower() in reserved:
                raise ProviderTransportError("Cabeçalho reservado ou de credencial não pode ser enviado sem integração com gestor de segredos.")
            if name.lower() in {key.lower() for key in result}:
                raise ProviderTransportError("Cabeçalhos duplicados sem distinção de maiúsculas/minúsculas não são permitidos.")
            if any(ord(char) < 32 or ord(char) > 126 for char in value):
                raise ProviderTransportError("Valor de cabeçalho deve conter somente caracteres ASCII visíveis.")
            result[name] = value
        return result

    @staticmethod
    def _send_request(sock: Any, hostname: str, target: str, headers: Mapping[str, str]) -> None:
        lines = [
            f"GET {target} HTTP/1.1",
            f"Host: {hostname}",
            "Accept: application/json",
            "Accept-Encoding: identity",
            "Connection: close",
            "User-Agent: InvestAI-SafeTransport/1.0",
        ]
        lines.extend(f"{name}: {value}" for name, value in headers.items())
        request_bytes = ("\r\n".join(lines) + "\r\n\r\n").encode("ascii")
        if len(request_bytes) > 16_384:
            raise ProviderTransportError("Cabeçalhos da requisição excedem o limite de 16 KiB.")
        sock.sendall(request_bytes)

    def _read_json_response(self, sock: Any) -> bytes:
        """Read one bounded response under a single absolute read deadline."""
        deadline = time.monotonic() + self.read_timeout
        received = bytearray()
        header_end = -1
        while header_end < 0:
            if len(received) > self.max_header_bytes:
                raise ProviderTransportError("Cabeçalhos HTTP acima do limite.")
            chunk = self._recv_before_deadline(sock, min(4096, self.max_header_bytes + 1 - len(received)), deadline)
            if not chunk:
                raise ProviderTransportError("Cabeçalhos HTTP ausentes ou incompletos.")
            received.extend(chunk)
            header_end = received.find(b"\r\n\r\n")
            if header_end < 0 and len(received) > self.max_header_bytes:
                raise ProviderTransportError("Cabeçalhos HTTP acima do limite.")
            if header_end >= 0 and header_end + 4 > self.max_header_bytes:
                raise ProviderTransportError("Cabeçalhos HTTP acima do limite.")
        header_block = bytes(received[:header_end])
        body = bytearray(received[header_end + 4:])
        content_length = self._parse_response_headers(header_block)
        if len(body) > content_length:
            raise ProviderTransportError("A resposta contém bytes excedentes após o Content-Length.")
        while len(body) < content_length:
            chunk = self._recv_before_deadline(sock, content_length - len(body), deadline)
            if not chunk:
                raise ProviderTransportError("Corpo HTTP truncado: Content-Length não foi atendido.")
            body.extend(chunk)
        try:
            bytes(body).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProviderTransportError("O corpo JSON deve estar codificado em UTF-8.") from exc
        return bytes(body)

    def _recv_before_deadline(self, sock: Any, max_bytes: int, deadline: float) -> bytes:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ProviderTransportError("Tempo total de leitura da resposta excedido.")
        pending = getattr(sock, "pending", None)
        if callable(pending) and pending() > 0:
            return sock.recv(max_bytes)
        try:
            readable, _, _ = self._readiness_waiter([sock], [], [], remaining)
        except OSError as exc:
            raise ProviderTransportError("Falha ao aguardar dados HTTPS.") from exc
        if not readable or time.monotonic() >= deadline:
            raise ProviderTransportError("Tempo total de leitura da resposta excedido.")
        return sock.recv(max_bytes)

    def _parse_response_headers(self, header_block: bytes) -> int:
        lines = header_block.split(b"\r\n")
        try:
            status_line = lines[0].decode("iso-8859-1").strip()
        except (IndexError, UnicodeDecodeError) as exc:
            raise ProviderTransportError("Status line HTTP inválida.") from exc
        parts = status_line.split(" ", 2)
        if (len(parts) < 2 or parts[0] not in {"HTTP/1.0", "HTTP/1.1"} or len(parts[1]) != 3 or not parts[1].isdigit()):
            raise ProviderTransportError("Status line HTTP inválida.")
        status_code = int(parts[1])
        if 300 <= status_code < 400:
            raise ProviderTransportError("Redirecionamentos HTTP são proibidos.")
        if not 200 <= status_code < 300:
            raise ProviderTransportError(f"O provedor respondeu com status HTTP {status_code}.")
        response_headers: dict[str, list[str]] = {}
        for line in lines[1:]:
            if not line or line[:1] in (b" ", b"\t") or b":" not in line:
                raise ProviderTransportError("Cabeçalho HTTP malformado.")
            name, value = line.split(b":", 1)
            try:
                decoded_name = name.decode("ascii", "strict")
            except UnicodeDecodeError as exc:
                raise ProviderTransportError("Nome de cabeçalho HTTP não ASCII.") from exc
            if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", decoded_name):
                raise ProviderTransportError("Nome de cabeçalho HTTP inválido.")
            if any(byte < 32 and byte != 9 or byte == 127 for byte in value):
                raise ProviderTransportError("Valor de cabeçalho HTTP contém caracteres de controle.")
            key = decoded_name.lower()
            response_headers.setdefault(key, []).append(value.decode("iso-8859-1").strip())
        if "transfer-encoding" in response_headers:
            raise ProviderTransportError("Transfer-Encoding não é aceito; Content-Length explícito é obrigatório.")
        lengths = response_headers.get("content-length", [])
        if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > len(str(self.max_response_bytes)):
            raise ProviderTransportError("A resposta deve conter um único Content-Length válido e dentro do limite.")
        content_length = int(lengths[0])
        if content_length > self.max_response_bytes:
            raise ProviderTransportError("A resposta excede o limite máximo de bytes.")
        content_encoding = response_headers.get("content-encoding", ["identity"])
        if len(content_encoding) != 1 or content_encoding[0].lower() != "identity":
            raise ProviderTransportError("Respostas comprimidas não são aceitas.")
        content_types = response_headers.get("content-type", [])
        if len(content_types) != 1:
            raise ProviderTransportError("A resposta deve conter exatamente um Content-Type.")
        media_type = content_types[0].split(";", 1)[0].strip().lower()
        if media_type != "application/json" and not (media_type == "application/problem+json" or (media_type.startswith("application/") and media_type.endswith("+json"))):
            raise ProviderTransportError("O provedor não retornou um Content-Type JSON.")
        return content_length

