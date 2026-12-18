"""Shared outbound policy — SSRF, allowlist, DNS inject, URL edge cases."""

from __future__ import annotations

import ipaddress

import pytest
from ai_hub_core.outbound_policy import (
    EgressAllowlist,
    OutboundPolicyError,
    authorize_url,
    is_blocked_ip,
    parse_host_as_ip,
    same_origin,
    strip_auth_headers_for_cross_origin,
    unwrap_ip,
)


def test_block_loopback_and_metadata():
    for url in (
        "https://127.0.0.1/mcp",
        "https://localhost/mcp",
        "https://[::1]/mcp",
        "https://169.254.169.254/latest",
        "http://10.0.0.1/",
        "https://192.168.1.1/",
        "https://172.16.0.5/",
    ):
        with pytest.raises(OutboundPolicyError) as ei:
            authorize_url(url)
        assert ei.value.code in {"ssrf_blocked", "invalid_url"}


def test_ipv4_mapped_ipv6_loopback():
    assert is_blocked_ip("::ffff:127.0.0.1")
    assert unwrap_ip(ipaddress.ip_address("::ffff:10.0.0.1")).is_private


def test_decimal_ipv4_loopback():
    # 2130706433 == 127.0.0.1
    lit = parse_host_as_ip("2130706433")
    assert lit is not None and is_blocked_ip(lit)
    with pytest.raises(OutboundPolicyError):
        authorize_url("https://2130706433/mcp")


def test_octal_like_rejected():
    with pytest.raises(OutboundPolicyError):
        parse_host_as_ip("0177.0.0.1")


def test_embedded_credentials_rejected():
    with pytest.raises(OutboundPolicyError) as ei:
        authorize_url("https://user:pass@example.com/mcp")
    assert ei.value.code == "invalid_url"


def test_http_scheme_blocked_by_default():
    with pytest.raises(OutboundPolicyError):
        authorize_url("http://example.com/mcp")


def test_public_hostname_resolving_to_private():
    def resolve(host: str, port: int) -> list[str]:
        return ["10.0.0.8"]

    with pytest.raises(OutboundPolicyError) as ei:
        authorize_url("https://evil.example/mcp", resolve=resolve)
    assert ei.value.code == "ssrf_blocked"
    assert "10.0.0.8" not in ei.value.public_message


def test_dns_pin_uses_resolved_public():
    def resolve(host: str, port: int) -> list[str]:
        return ["93.184.216.34"]  # example.com-ish public

    dest = authorize_url("https://example.com/mcp", resolve=resolve)
    assert dest.pinned_ip == "93.184.216.34"
    assert "93.184.216.34" in dest.connect_url()
    assert dest.hostname == "example.com"


def test_rebinding_second_lookup_ignored_by_pin():
    """Policy pins first authorized IP; later DNS change cannot alter pin."""
    calls: list[str] = []

    def resolve(host: str, port: int) -> list[str]:
        calls.append("call")
        if len(calls) == 1:
            return ["93.184.216.34"]
        return ["127.0.0.1"]

    dest = authorize_url("https://example.com/x", resolve=resolve)
    assert dest.pinned_ip == "93.184.216.34"
    # Second authorize with private answer fails closed
    with pytest.raises(OutboundPolicyError):
        authorize_url("https://example.com/x", resolve=resolve)


def test_allowlist_precise_ip_not_adjacent():
    al = EgressAllowlist.from_config(["10.0.0.5:8080"])

    def resolve_ok(host: str, port: int) -> list[str]:
        return ["10.0.0.5"]

    def resolve_adj(host: str, port: int) -> list[str]:
        return ["10.0.0.6"]

    dest = authorize_url(
        "https://10.0.0.5:8080/mcp",
        allowlist=al,
        schemes={"https", "http"},
        resolve=resolve_ok,
    )
    assert dest.allowlist_used and dest.pinned_ip == "10.0.0.5"

    with pytest.raises(OutboundPolicyError):
        authorize_url(
            "https://10.0.0.6:8080/mcp",
            allowlist=al,
            schemes={"https", "http"},
            resolve=resolve_adj,
        )


def test_allowlist_port_must_match():
    al = EgressAllowlist.from_config(["10.0.0.5:8080"])
    with pytest.raises(OutboundPolicyError):
        authorize_url(
            "https://10.0.0.5:9090/mcp",
            allowlist=al,
            schemes={"https", "http"},
            resolve=lambda h, p: ["10.0.0.5"],
        )


def test_strip_auth_cross_origin():
    h = strip_auth_headers_for_cross_origin(
        {"Authorization": "Bearer x", "Cookie": "a=1", "X-Trace": "1"}
    )
    assert "Authorization" not in h and "Cookie" not in h
    assert h["X-Trace"] == "1"
    assert same_origin("https", "a.com", 443, "https", "a.com", 443)
    assert not same_origin("https", "a.com", 443, "https", "b.com", 443)


def test_cidr_too_broad_rejected():
    with pytest.raises(OutboundPolicyError):
        EgressAllowlist.from_config([{"cidr": "10.0.0.0/8", "ports": [443]}])
