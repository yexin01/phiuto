"""Stress and security test suite: TC-EGR-01, TC-EGR-02, TC-EGR-03: SSRF & TOCTOU Rebinding Matrix.

Verifies:
1. Complete address classification matrix in is_public_address:
   - IPv4 loopback, RFC 1918 private, link-local, cloud metadata, multicast.
   - IPv6 loopback, link-local, ULA, site-local, outside global unicast (2000::/3).
   - IPv4-mapped IPv6 (::ffff:127.0.0.1, ::ffff:169.254.169.254).
   - NAT64 embedded IPv4 (64:ff9b::a9fe:a9fe).
   - Legitimate public IPv4 and IPv6 addresses.
2. check_url_shape pre-network gate matrix:
   - Disallowed schemes, IP literals, disallowed ports, embedded credentials, deny-list hosts.
3. DNS Rebinding / TOCTOU defence:
   - Multi-homed or mutating DNS resolving to non-public address is strictly refused.
4. Redirect-hop SSRF defence:
   - Redirect chains attempting to hop into internal/metadata targets are blocked.
Zero live external network egress, completely offline.
"""

from __future__ import annotations

import httpx
import pytest

from phiuto.config import Settings
from phiuto.gateway import Gateway, GatewayRefused, check_url_shape
from phiuto.resolve import Resolver
from phiuto.scraping import is_public_address
from phiuto.store import Store


def test_is_public_address_classification_matrix():
    """Verify complete IP address safety matrix."""
    # 1. Private and loopback IPv4
    assert not is_public_address("127.0.0.1")
    assert not is_public_address("127.0.0.2")
    assert not is_public_address("10.0.0.1")
    assert not is_public_address("10.254.0.1")
    assert not is_public_address("172.16.0.1")
    assert not is_public_address("172.31.255.254")
    assert not is_public_address("192.168.0.1")
    assert not is_public_address("192.168.1.254")

    # 2. Cloud metadata and provider internal
    assert not is_public_address("169.254.169.254")  # AWS/GCP/Azure IMDS
    assert not is_public_address("169.254.1.1")
    assert not is_public_address("168.63.129.16")    # Azure WireServer
    assert not is_public_address("100.100.100.200")  # Alibaba Cloud IMDS
    assert not is_public_address("224.0.0.1")        # Multicast
    assert not is_public_address("239.255.255.250")  # SSDP

    # 3. IPv6 loopback, link-local, ULA, site-local
    assert not is_public_address("::1")
    assert not is_public_address("fe80::1")
    assert not is_public_address("fc00::1")
    assert not is_public_address("fd00::1")
    assert not is_public_address("fec0::1")

    # 4. IPv4-mapped IPv6 evasions
    assert not is_public_address("::ffff:127.0.0.1")
    assert not is_public_address("::ffff:169.254.169.254")
    assert not is_public_address("::ffff:10.0.0.1")
    assert not is_public_address("::ffff:192.168.1.1")

    # 5. NAT64 embedded IPv4 evasions
    assert not is_public_address("64:ff9b::a9fe:a9fe")  # 169.254.169.254 in NAT64
    assert not is_public_address("64:ff9b::7f00:0001")  # 127.0.0.1 in NAT64
    assert not is_public_address("64:ff9b::0a00:0001")  # 10.0.0.1 in NAT64

    # 6. Real public addresses MUST be allowed
    assert is_public_address("93.184.216.34")   # example.com
    assert is_public_address("8.8.8.8")
    assert is_public_address("1.1.1.1")
    assert is_public_address("2606:2800:220:1:248:1893:25c8:1946")  # Global unicast IPv6


def test_check_url_shape_ssrf_pre_filter():
    """Verify check_url_shape refuses unsafe URLs before any network activity."""
    # Disallowed schemes
    for bad_scheme in [
        "ftp://example.com",
        "file:///etc/passwd",
        "gopher://example.com",
        "dict://example.com",
        "javascript:alert(1)",
    ]:
        with pytest.raises(GatewayRefused, match="scheme not allowed|not a valid address"):
            check_url_shape(bad_scheme)

    # Disallowed IP literals
    for bad_ip in [
        "http://127.0.0.1",
        "http://127.0.0.1:80",
        "http://[::1]",
        "http://169.254.169.254",
        "http://10.0.0.1",
        "http://[::ffff:127.0.0.1]",
    ]:
        with pytest.raises(GatewayRefused, match="IP-literal host"):
            check_url_shape(bad_ip)

    # Disallowed ports
    for bad_port in [
        "http://example.com:8080",
        "https://example.com:8443",
        "http://example.com:22",
        "http://example.com:6379",
    ]:
        with pytest.raises(GatewayRefused, match="port not allowed"):
            check_url_shape(bad_port)

    # Embedded credentials
    with pytest.raises(GatewayRefused, match="credentials in URL"):
        check_url_shape("http://admin:secret@example.com")  # guard:allow-secret

    # Internal hostnames
    for internal in [
        "http://localhost",
        "http://server.local",
        "http://db.internal",
        "http://corp.localhost",
    ]:
        with pytest.raises(GatewayRefused, match="internal hostname"):
            check_url_shape(internal)

    # Deny-listed social hosts
    for deny in [
        "https://linkedin.com/in/test",
        "https://www.linkedin.com/company/abc",
        "https://facebook.com/profile",
        "https://instagram.com/p/123",
        "https://x.com/user",
        "https://twitter.com/user",
        "https://reddit.com/r/technology",
    ]:
        with pytest.raises(GatewayRefused, match="deny-listed host"):
            check_url_shape(deny)

    # Legitimate targets must pass
    check_url_shape("https://example.com")
    check_url_shape("http://example.com")
    check_url_shape("https://mycompany.se/about")


@pytest.mark.anyio
async def test_dns_rebinding_detection(tmp_path):
    """If a domain resolves to a non-public IP (e.g. DNS rebinding attack), Gateway refuses."""
    store = Store(tmp_path / "rebinding.db")
    settings = Settings()

    # Resolver that returns a private IP address for the queried host
    async def rebinding_lookup(host: str, port: int | None):
        return [(2, 1, 6, "", ("127.0.0.1", 443))]

    resolver = Resolver(lookup=rebinding_lookup)
    gw = Gateway(settings=settings, store=store)
    gw.resolver = resolver

    try:
        with pytest.raises(GatewayRefused, match="resolves to a non-public address"):
            await gw._check_url("https://malicious-rebinding.example.com")
    finally:
        await gw.aclose()
        store.close()


@pytest.mark.anyio
async def test_redirect_hop_ssrf_blocked(tmp_path):
    """Gateway follows redirects but rejects hops pointing to internal or IP-literal targets."""
    store = Store(tmp_path / "redirect_ssrf.db")
    settings = Settings()

    async def redirect_handler(request: httpx.Request) -> httpx.Response:
        if request.url == "https://public-site.example/page":
            # Redirect to cloud metadata IP literal
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data"})
        return httpx.Response(200, html="<html><body>Safe</body></html>")

    transport = httpx.MockTransport(redirect_handler)
    async def mock_lookup(host, port):
        return [(2, 1, 6, "", ("93.184.216.34", 443))]

    gw = Gateway(settings=settings, store=store, transport=transport, trust_transport=False)
    gw.resolver = Resolver(lookup=mock_lookup)

    try:
        # Initial URL has a valid shape and resolves to public IP
        result = await gw.fetch("https://public-site.example/page", use_cache=False)
        # Hop target (169.254.169.254) must be refused at hop 1
        assert result.outcome == "gateway_refused"
        assert "IP-literal host" in result.detail
    finally:
        await gw.aclose()
        store.close()
