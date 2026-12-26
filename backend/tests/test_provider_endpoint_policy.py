"""Tests for provider endpoint preflight policy; no network requests are made."""
import socket
import pytest
from app.security.provider_endpoint import ProviderEndpointError, validate_provider_endpoint


def resolver_for(*addresses):
    return lambda host, port, type: [
        (socket.AF_INET6 if ":" in address else socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))
        for address in addresses
    ]


def test_accepts_exact_allowlisted_host_with_public_dns():
    result = validate_provider_endpoint(
        "https://api.provider.example/v1", allowed_hosts={"api.provider.example"},
        resolver=resolver_for("8.8.8.8", "1.1.1.1"),
    )
    assert result.hostname == "api.provider.example"
    assert result.addresses == ("8.8.8.8", "1.1.1.1")
    assert result.port == 443


@pytest.mark.parametrize("url", [
    "http://api.provider.example", "https://user:pass@api.provider.example",
    "https://api.provider.example:8443", "https://api.provider.example:0", "https://api.provider.example?token=x",
    "https://api.provider.example#fragment", "https://127.0.0.1/api",
])
def test_rejects_unsafe_url_shapes(url):
    with pytest.raises(ProviderEndpointError):
        validate_provider_endpoint(url, allowed_hosts={"api.provider.example"}, resolver=resolver_for("8.8.8.8"))


def test_rejects_host_not_in_exact_allowlist():
    with pytest.raises(ProviderEndpointError, match="allowlist"):
        validate_provider_endpoint("https://evil.api.provider.example", allowed_hosts={"api.provider.example"}, resolver=resolver_for("8.8.8.8"))


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "192.168.1.10", "169.254.169.254", "::1", "fc00::1"])
def test_rejects_non_global_dns_answers(address):
    with pytest.raises(ProviderEndpointError, match="não é globalmente roteável"):
        validate_provider_endpoint("https://api.provider.example", allowed_hosts={"api.provider.example"}, resolver=resolver_for(address))


def test_rejects_mixed_public_and_private_dns_answers():
    with pytest.raises(ProviderEndpointError):
        validate_provider_endpoint("https://api.provider.example", allowed_hosts={"api.provider.example"}, resolver=resolver_for("8.8.8.8", "10.0.0.5"))


def test_rejects_empty_allowlist_and_empty_dns_response():
    with pytest.raises(ProviderEndpointError, match="allowlist"):
        validate_provider_endpoint("https://api.provider.example", allowed_hosts=set(), resolver=resolver_for("8.8.8.8"))
    with pytest.raises(ProviderEndpointError, match="DNS válidos"):
        validate_provider_endpoint("https://api.provider.example", allowed_hosts={"api.provider.example"}, resolver=lambda *args, **kwargs: [])


def test_rejects_dns_resolution_failure():
    def failed_resolver(*args, **kwargs):
        raise socket.gaierror("no DNS")
    with pytest.raises(ProviderEndpointError, match="resolver"):
        validate_provider_endpoint("https://api.provider.example", allowed_hosts={"api.provider.example"}, resolver=failed_resolver)



def test_rejects_excessive_dns_address_fanout():
    addresses = [f"8.8.8.{index}" for index in range(1, 18)]
    with pytest.raises(ProviderEndpointError, match="mais de 16"):
        validate_provider_endpoint(
            "https://api.provider.example",
            allowed_hosts={"api.provider.example"},
            resolver=resolver_for(*addresses),
        )
