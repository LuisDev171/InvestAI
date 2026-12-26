"""Pinned-IP HTTPS transport for future provider adapters.

This module intentionally supports only bounded JSON GET responses with an explicit
Content-Length. It connects to an IP returned by the endpoint preflight, while TLS
certificate validation and SNI continue to use the allowlisted hostname.
"""
from __future__ import annotations

import json
import re
import socket
import ssl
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
        resolver: Callable = socket.getaddrinfo,
        connector: Callable = socket.create_connection,
        tls_context: ssl.SSLContext | None = None,
    ) -> None:
        if connect_timeout <= 0 or read_timeout <= 0:
            raise ValueError("Timeouts devem ser positivos.")
        if max_response_bytes <= 0 or max_header_bytes <= 0:
            raise ValueError("Limites de resposta devem ser positivos.")
        self.allowed_hosts = frozenset(allowed_hosts)
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.max_response_bytes = max_response_bytes
        self.max_header_bytes = max_header_bytes
        self.resolver = resolver
        self.connector = connector
        self.tls_context = tls_context or ssl.create_default_context()
        if tls_context is None:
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
            endpoint = validate_provider_endpoint(
                base_url,
                allowed_hosts=self.allowed_hosts,
                resolver=self.resolver,
            )
            base_path = urlsplit(base_url).path.rstrip("/")
            request_target = self._validate_request_path(base_path + validated_path)
        except (ProviderEndpointError, ValueError) as exc:
            raise ProviderTransportError(str(exc)) from exc

        last_error: Exception | None = None
        for address in endpoint.addresses:
            raw_socket = None
            tls_socket = None
            try:
                # Connect to the literal validated IP: no DNS lookup occurs here.
                raw_socket = self.connector((address, endpoint.port), timeout=self.connect_timeout)
                raw_socket.settimeout(self.connect_timeout)
                tls_socket = self.tls_context.wrap_socket(raw_socket, server_hostname=endpoint.hostname)
                tls_socket.settimeout(self.read_timeout)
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
            except (OSError, ssl.SSLError, json.JSONDecodeError, UnicodeDecodeError) as exc:
                last_error = exc
            finally:
                if tls_socket is not None:
                    tls_socket.close()
                elif raw_socket is not None:
                    raw_socket.close()
        raise ProviderTransportError("Não foi possível concluir uma conexão HTTPS segura com os IPs validados.") from last_error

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
        reserved = {"host", "connection", "content-length", "transfer-encoding", "accept-encoding"}
        for name, value in headers.items():
            if not isinstance(name, str) or not isinstance(value, str):
                raise ProviderTransportError("Cabeçalhos devem conter nomes e valores textuais.")
            if not name or any(ch in name for ch in "\r\n:") or any(ord(ch) < 33 or ord(ch) > 126 for ch in name):
                raise ProviderTransportError("Nome de cabeçalho inválido.")
            if name.lower() in reserved:
                raise ProviderTransportError("Cabeçalho reservado não pode ser sobrescrito.")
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
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii"))

    def _read_json_response(self, sock: Any) -> bytes:
        # Explicitly close the buffered file wrapper before the underlying TLS socket.
        with sock.makefile("rb") as stream:
            return self._parse_json_stream(stream)

    def _parse_json_stream(self, stream: Any) -> bytes:
        consumed = 0

        def read_header_line() -> bytes:
            nonlocal consumed
            line = stream.readline(self.max_header_bytes - consumed + 1)
            consumed += len(line)
            if not line or consumed > self.max_header_bytes or not line.endswith(b"\r\n"):
                raise ProviderTransportError("Cabeçalhos HTTP ausentes, incompletos ou acima do limite.")
            return line

        status_line = read_header_line().decode("iso-8859-1").strip()
        parts = status_line.split(" ", 2)
        if (
            len(parts) < 2
            or parts[0] not in {"HTTP/1.0", "HTTP/1.1"}
            or len(parts[1]) != 3
            or not parts[1].isdigit()
        ):
            raise ProviderTransportError("Status line HTTP inválida.")
        status_code = int(parts[1])
        if 300 <= status_code < 400:
            raise ProviderTransportError("Redirecionamentos HTTP são proibidos.")
        if not 200 <= status_code < 300:
            raise ProviderTransportError(f"O provedor respondeu com status HTTP {status_code}.")

        response_headers: dict[str, list[str]] = {}
        while True:
            line = read_header_line()
            if line == b"\r\n":
                break
            if line[:1] in (b" ", b"\t") or b":" not in line:
                raise ProviderTransportError("Cabeçalho HTTP malformado.")
            name, value = line[:-2].split(b":", 1)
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
        if media_type != "application/json" and not (
            media_type.startswith("application/") and media_type.endswith("+json")
        ):
            raise ProviderTransportError("O provedor não retornou um Content-Type JSON.")
        body = stream.read(content_length)
        if len(body) != content_length:
            raise ProviderTransportError("Corpo HTTP truncado: Content-Length não foi atendido.")
        try:
            body.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProviderTransportError("O corpo JSON deve estar codificado em UTF-8.") from exc
        return body
