"""Preflight policy for provider endpoints; this module performs DNS checks only.

It deliberately does not open network connections. A real HTTP adapter must pin the
validated address at connection time (or use equivalent egress controls) to prevent
DNS rebinding between this check and the actual connection.
"""
from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Collection
from dataclasses import dataclass
from urllib.parse import urlsplit


class ProviderEndpointError(ValueError):
    """Provider endpoint is outside the configured security policy."""


@dataclass(frozen=True, slots=True)
class ValidatedProviderEndpoint:
    hostname: str
    addresses: tuple[str, ...]
    port: int


def _normalize_hostname(hostname: str) -> str:
    try:
        normalized = hostname.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ProviderEndpointError("Hostname inválido.") from exc
    if not normalized or len(normalized) > 253:
        raise ProviderEndpointError("Hostname inválido.")
    return normalized


def validate_provider_endpoint(
    url: str,
    *,
    allowed_hosts: Collection[str],
    resolver: Callable = socket.getaddrinfo,
) -> ValidatedProviderEndpoint:
    """Validate HTTPS, exact host allowlist membership and globally routable DNS.

    This is a preflight check, not a safe HTTP transport. Callers must not assume
    that DNS results remain unchanged after this function returns.
    """
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port if parsed.port is not None else 443
    except (TypeError, ValueError) as exc:
        raise ProviderEndpointError("URL do provedor inválida.") from exc

    if parsed.scheme.lower() != "https" or not hostname:
        raise ProviderEndpointError("O endpoint deve usar HTTPS e possuir hostname.")
    if parsed.username is not None or parsed.password is not None:
        raise ProviderEndpointError("Credenciais não são permitidas na URL do provedor.")
    if parsed.query or parsed.fragment:
        raise ProviderEndpointError("Query string e fragmentos não são permitidos na URL base.")
    if port != 443:
        raise ProviderEndpointError("Somente a porta HTTPS padrão (443) é permitida.")

    normalized_host = _normalize_hostname(hostname)
    try:
        ipaddress.ip_address(normalized_host)
    except ValueError:
        pass
    else:
        raise ProviderEndpointError("IPs literais não são permitidos; use um hostname aprovado.")

    normalized_allowlist = {_normalize_hostname(host) for host in allowed_hosts if host.strip()}
    if not normalized_allowlist or normalized_host not in normalized_allowlist:
        raise ProviderEndpointError("Hostname não consta na allowlist de provedores.")

    try:
        records = resolver(normalized_host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ProviderEndpointError("Não foi possível resolver o hostname do provedor.") from exc
    addresses: list[str] = []
    for record in records:
        try:
            address = ipaddress.ip_address(record[4][0])
        except (ValueError, IndexError, TypeError) as exc:
            raise ProviderEndpointError("Resposta DNS inválida.") from exc
        if not address.is_global:
            raise ProviderEndpointError("O hostname resolveu para um endereço que não é globalmente roteável.")
        canonical = str(address)
        if canonical not in addresses:
            if len(addresses) >= 16:
                raise ProviderEndpointError("O hostname retornou mais de 16 endereços DNS; resolução recusada.")
            addresses.append(canonical)
    if not addresses:
        raise ProviderEndpointError("O hostname não possui endereços DNS válidos.")

    return ValidatedProviderEndpoint(hostname=normalized_host, addresses=tuple(addresses), port=443)
