"""Shared outbound URL / IP policy (SSRF, DNS rebinding inputs, egress allowlists).

Stdlib-only. Transports that pin peer IPs live in consumers (MCP secure_http, agents).
Never trust request parameters to disable checks — only explicit EgressAllowlist.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable
from urllib.parse import urlparse, urlunparse

# Cloud metadata / well-known SSRF targets (hostname or exact IP)
BLOCKED_HOSTNAMES = frozenset(
    {
        "metadata",
        "metadata.google.internal",
        "metadata.google.com",
        "kubernetes.default",
        "kubernetes.default.svc",
        "localhost",
    }
)
BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".lan", ".corp")
METADATA_IPS = frozenset(
    {
        ipaddress.ip_address("169.254.169.254"),
        ipaddress.ip_address("169.254.170.2"),  # AWS ECS task metadata
        ipaddress.ip_address("fd00:ec2::254"),
    }
)

DEFAULT_SCHEMES = frozenset({"https"})
RELAXED_SCHEMES = frozenset({"https", "http"})  # http only with explicit allowlist/server flag

ResolveFn = Callable[[str, int], list[str]]


class OutboundPolicyError(Exception):
    """Distinguishable policy denial (do not retry as network flake)."""

    def __init__(self, code: str, message: str, *, public_message: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        # Safe for end users — no internal IPs
        self.public_message = public_message or "outbound_blocked"


@dataclass(frozen=True)
class EgressRule:
    """Precise allow for private/LAN destinations."""

    # Exactly one of hostname / network
    hostname: str | None = None
    network: ipaddress.IPv4Network | ipaddress.IPv6Network | None = None
    ports: frozenset[int] = field(default_factory=lambda: frozenset({443}))

    def matches(self, *, hostname: str, ip: ipaddress._BaseAddress, port: int) -> bool:
        if port not in self.ports:
            return False
        if self.hostname:
            return hostname.lower().rstrip(".") == self.hostname.lower().rstrip(".")
        if self.network is not None:
            try:
                return ip in self.network
            except Exception:  # noqa: BLE001
                return False
        return False


@dataclass
class EgressAllowlist:
    rules: list[EgressRule] = field(default_factory=list)
    owner: str = ""
    note: str = ""

    @classmethod
    def from_config(cls, raw: Any) -> EgressAllowlist:
        """Parse server config egress_allowlist.

        Accepted forms:
          - ["10.0.0.5:8080", "mcp.lan:443", "10.1.0.0/24:443"]
          - [{"hostname": "mcp.lan", "ports": [443]}, {"cidr": "10.0.0.5/32", "ports": [8080]}]
          - {"rules": [...], "owner": "ops@", "note": "..."}
        """
        owner = ""
        note = ""
        items: list = []
        if raw is None:
            return cls()
        if isinstance(raw, dict) and "rules" in raw:
            owner = str(raw.get("owner") or "")
            note = str(raw.get("note") or "")
            items = list(raw.get("rules") or [])
        elif isinstance(raw, list):
            items = raw
        else:
            raise OutboundPolicyError("invalid_allowlist", "egress_allowlist must be list or {rules,...}")

        rules: list[EgressRule] = []
        for item in items:
            if isinstance(item, str):
                rules.append(_parse_rule_string(item))
            elif isinstance(item, dict):
                ports = item.get("ports") or [443]
                port_set = frozenset(int(p) for p in ports)
                if item.get("hostname"):
                    rules.append(
                        EgressRule(hostname=str(item["hostname"]).lower().rstrip("."), ports=port_set)
                    )
                elif item.get("cidr") or item.get("network"):
                    net = ipaddress.ip_network(str(item.get("cidr") or item.get("network")), strict=False)
                    # Reject overly broad private ranges unless /32 or /128 or explicit small prefix
                    if net.prefixlen < 24 and net.version == 4:
                        raise OutboundPolicyError(
                            "invalid_allowlist",
                            f"IPv4 CIDR too broad ({net}); use /24 or narrower",
                        )
                    if net.prefixlen < 64 and net.version == 6:
                        raise OutboundPolicyError(
                            "invalid_allowlist",
                            f"IPv6 CIDR too broad ({net}); use /64 or narrower",
                        )
                    rules.append(EgressRule(network=net, ports=port_set))
                else:
                    raise OutboundPolicyError("invalid_allowlist", "rule needs hostname or cidr")
            else:
                raise OutboundPolicyError("invalid_allowlist", f"bad rule type: {type(item)}")
        return cls(rules=rules, owner=owner, note=note)

    def allows(self, *, hostname: str, ip: ipaddress._BaseAddress, port: int) -> bool:
        return any(r.matches(hostname=hostname, ip=ip, port=port) for r in self.rules)


def _parse_rule_string(s: str) -> EgressRule:
    s = (s or "").strip()
    if not s:
        raise OutboundPolicyError("invalid_allowlist", "empty rule")
    # host:port or cidr:port
    if s.count(":") == 1 and "/" not in s.split(":")[0]:
        host, port_s = s.rsplit(":", 1)
        ports = frozenset({int(port_s)})
        try:
            net = ipaddress.ip_network(host, strict=False)
            return EgressRule(network=net, ports=ports)
        except ValueError:
            return EgressRule(hostname=host.lower().rstrip("."), ports=ports)
    # IPv6 [addr]:port
    m = re.fullmatch(r"\[([^\]]+)\]:(\d+)", s)
    if m:
        net = ipaddress.ip_network(m.group(1), strict=False)
        return EgressRule(network=net, ports=frozenset({int(m.group(2))}))
    if "/" in s:
        # cidr optional :port
        if s.rsplit(":", 1)[-1].isdigit() and s.count(":") >= 1:
            cidr, port_s = s.rsplit(":", 1)
            return EgressRule(
                network=ipaddress.ip_network(cidr, strict=False),
                ports=frozenset({int(port_s)}),
            )
        return EgressRule(network=ipaddress.ip_network(s, strict=False), ports=frozenset({443}))
    return EgressRule(hostname=s.lower().rstrip("."), ports=frozenset({443}))


def unwrap_ip(ip: ipaddress._BaseAddress) -> ipaddress._BaseAddress:
    """Map IPv4-mapped IPv6 to IPv4 for classification."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def is_blocked_ip(ip: ipaddress._BaseAddress | str) -> bool:
    try:
        addr = ipaddress.ip_address(ip) if isinstance(ip, str) else ip
    except ValueError:
        return True
    addr = unwrap_ip(addr)
    if addr in METADATA_IPS:
        return True
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_reserved
        or addr.is_multicast
        or addr.is_unspecified
    )


def parse_host_as_ip(host: str) -> ipaddress._BaseAddress | None:
    """Parse hostname as IP including unusual decimal / octal forms when Python supports them."""
    h = (host or "").strip().lower().rstrip(".")
    if not h:
        return None
    # Reject octal-looking dotted forms that browsers may reinterpret (e.g. 0177.0.0.1)
    if re.fullmatch(r"0\d+\.\d+\.\d+\.\d+", h):
        raise OutboundPolicyError("invalid_url", "octal-like IPv4 form rejected", public_message="outbound_blocked")
    # Decimal IPv4 (e.g. 2130706433 → 127.0.0.1)
    if re.fullmatch(r"\d{1,10}", h):
        try:
            n = int(h)
            if 0 <= n <= 0xFFFFFFFF:
                return ipaddress.IPv4Address(n)
        except (ValueError, OverflowError):
            pass
    try:
        return ipaddress.ip_address(h)
    except ValueError:
        return None


@dataclass(frozen=True)
class AuthorizedDestination:
    url: str
    scheme: str
    hostname: str
    port: int
    pinned_ip: str
    resolved_ips: tuple[str, ...]
    allowlist_used: bool = False

    @property
    def host_header(self) -> str:
        default = 443 if self.scheme == "https" else 80
        if self.port == default:
            return self.hostname
        return f"{self.hostname}:{self.port}"

    def connect_url(self) -> str:
        """URL with host replaced by pinned IP (for socket connect)."""
        parsed = urlparse(self.url)
        ip = ipaddress.ip_address(self.pinned_ip)
        host = f"[{ip.compressed}]" if ip.version == 6 else str(ip)
        netloc = f"{host}:{self.port}"
        return urlunparse((parsed.scheme, netloc, parsed.path or "/", parsed.params, parsed.query, ""))


def default_resolve(hostname: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise OutboundPolicyError("dns_failed", f"cannot resolve {hostname}: {exc}") from exc
    ips: list[str] = []
    for info in infos:
        ip_s = info[4][0]
        if ip_s not in ips:
            ips.append(ip_s)
    if not ips:
        raise OutboundPolicyError("dns_failed", f"no addresses for {hostname}")
    return ips


def idna_hostname(host: str) -> str:
    h = (host or "").strip().rstrip(".")
    if not h:
        raise OutboundPolicyError("invalid_url", "missing hostname")
    try:
        return h.encode("idna").decode("ascii").lower()
    except Exception as exc:  # noqa: BLE001
        raise OutboundPolicyError("invalid_url", f"invalid hostname: {exc}") from exc


def authorize_url(
    url: str,
    *,
    allowlist: EgressAllowlist | None = None,
    schemes: Iterable[str] | None = None,
    resolve: ResolveFn | None = None,
    prefer_https: bool = True,
) -> AuthorizedDestination:
    """Normalize + resolve + authorize. Raises OutboundPolicyError on deny."""
    raw = (url or "").strip()
    if not raw:
        raise OutboundPolicyError("invalid_url", "empty URL")

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    allowed_schemes = frozenset(s.lower() for s in (schemes or DEFAULT_SCHEMES))
    if prefer_https and not schemes:
        allowed_schemes = DEFAULT_SCHEMES
    if scheme not in allowed_schemes:
        raise OutboundPolicyError(
            "invalid_url",
            f"scheme {scheme!r} not allowed (allowed: {sorted(allowed_schemes)})",
        )

    if parsed.username is not None or parsed.password is not None:
        raise OutboundPolicyError("invalid_url", "embedded credentials not allowed")

    if not parsed.hostname:
        raise OutboundPolicyError("invalid_url", "missing hostname")

    hostname = idna_hostname(parsed.hostname)
    if hostname in BLOCKED_HOSTNAMES or any(hostname.endswith(suf) for suf in BLOCKED_HOST_SUFFIXES):
        # Allow if exact hostname is on allowlist (LAN .internal etc.)
        al = allowlist or EgressAllowlist()
        port_early = parsed.port or (443 if scheme == "https" else 80)
        if not any(r.hostname == hostname and port_early in r.ports for r in al.rules):
            raise OutboundPolicyError("ssrf_blocked", f"blocked hostname: {hostname}")

    # Query credentials
    if parsed.query and any(
        k.lower() in {"access_token", "token", "api_key", "password", "secret"}
        for k in (p.split("=")[0] for p in parsed.query.split("&") if p)
    ):
        raise OutboundPolicyError("invalid_url", "credentials must not appear in query string")

    port = parsed.port or (443 if scheme == "https" else 80)
    if not (1 <= port <= 65535):
        raise OutboundPolicyError("invalid_url", "invalid port")

    path = parsed.path or "/"
    netloc = f"{hostname}:{port}" if parsed.port else hostname
    # Always include explicit port when non-default for stable Host header pairing
    if (scheme == "https" and port != 443) or (scheme == "http" and port != 80):
        netloc = f"{hostname}:{port}"
    normalized = urlunparse((scheme, netloc, path, "", parsed.query, ""))

    literal = parse_host_as_ip(hostname)
    resolve_fn = resolve or default_resolve
    if literal is not None:
        ips = [str(unwrap_ip(literal))]
    else:
        ips = [str(unwrap_ip(ipaddress.ip_address(x))) for x in resolve_fn(hostname, port)]

    al = allowlist or EgressAllowlist()
    allowed_ips: list[str] = []
    allowlist_used = False
    for ip_s in ips:
        ip = unwrap_ip(ipaddress.ip_address(ip_s))
        if is_blocked_ip(ip):
            if al.allows(hostname=hostname, ip=ip, port=port):
                allowed_ips.append(str(ip))
                allowlist_used = True
            # else skip blocked
        else:
            # Public IP always ok (still subject to hostname blocklist above)
            allowed_ips.append(str(ip))

    if not allowed_ips:
        raise OutboundPolicyError(
            "ssrf_blocked",
            "destination resolves only to blocked addresses",
            public_message="outbound_blocked",
        )

    pinned = allowed_ips[0]
    return AuthorizedDestination(
        url=normalized,
        scheme=scheme,
        hostname=hostname,
        port=port,
        pinned_ip=pinned,
        resolved_ips=tuple(allowed_ips),
        allowlist_used=allowlist_used,
    )


def same_origin(a_scheme: str, a_host: str, a_port: int, b_scheme: str, b_host: str, b_port: int) -> bool:
    return (
        a_scheme.lower() == b_scheme.lower()
        and a_host.lower() == b_host.lower()
        and int(a_port) == int(b_port)
    )


def strip_auth_headers_for_cross_origin(headers: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in headers.items():
        if k.lower() in {"authorization", "cookie", "proxy-authorization"}:
            continue
        out[k] = v
    return out
