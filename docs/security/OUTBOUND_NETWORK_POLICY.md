# Outbound network policy (SSRF / DNS rebinding / redirects)

**Code:** `packages/core/src/ai_hub_core/outbound_policy.py` · MCP transport `packages/mcp_manager/.../secure_http.py`  
**Related:** [MCP_AUTHORIZATION.md](MCP_AUTHORIZATION.md), baseline risk **R-04**

## Scope

| Path | Policy |
|------|--------|
| MCP Streamable HTTP / SSE | Full: authorize + **pin peer IP** on connect + no auto-redirect; SSE uses same factory |
| Assistant `http_request` / `web_fetch` | Shared IP/host classification; post-redirect host re-check (Operator `_allow_private` only for http_request) |
| LLM provider / GitHub OAuth | Fixed vendor URLs — not user-controlled (out of SSRF threat model here) |

## Defaults

- Schemes: **HTTPS** for public destinations; HTTP only with `allow_insecure_http` or matching **egress allowlist**.
- Block: loopback, RFC1918, link-local, multicast, reserved, unspecified, cloud metadata IPs/hosts, `.local`/`.internal`/… unless allowlisted hostname.
- No URL embedded credentials; no secrets in query keys.
- **No** global `AIHUB_MCP_ALLOW_PRIVATE` / request `allow_private` for MCP (ignored if set).

## Per-server LAN allowlist

In MCP server `config`:

```json
{
  "url": "https://mcp.lab.example:8443/mcp",
  "allow_insecure_http": false,
  "egress_allowlist": {
    "owner": "platform-ops@example",
    "note": "Lab MCP on corp VLAN",
    "rules": [
      "10.0.0.5:8443",
      {"hostname": "mcp.lab.example", "ports": [8443]},
      {"cidr": "10.0.0.5/32", "ports": [8443]}
    ]
  }
}
```

Rules are precise: allowlisting `10.0.0.5:8443` does **not** permit `10.0.0.6` or other ports. IPv4 CIDR broader than `/24` (IPv6 broader than `/64`) is rejected at parse time.

Audit grant/server changes should record `owner` / `note` when present (ops process).

## DNS rebinding control

1. Resolve hostname → candidate IPs.  
2. Filter via policy (+ allowlist).  
3. **Pin** first allowed IP into the socket connect URL.  
4. Keep original hostname for `Host` + TLS SNI (`sni_hostname`).  

A later DNS answer that points to a private IP cannot change the already-pinned peer.

## Redirects

MCP clients use `follow_redirects=False`. Manual helper `safe_follow_redirects`:

- Max 3 hops.
- Re-authorize every `Location`.
- Strip `Authorization` / `Cookie` on cross-origin hops.
- Policy denials are **not** retried as network errors (`retryable=False`).

## Timeouts & size

| Limit | Default |
|-------|---------|
| Connect | 10s |
| Read | from server `timeout` (min 30s) |
| Total pool | 120s |
| Response body (helpers) | 8 MiB |
| Headers | 64 KiB |

## Errors

| Code | Meaning | User-visible |
|------|---------|--------------|
| `ssrf_blocked` | Private/metadata/blocked dest | `outbound_blocked` |
| `invalid_url` | Scheme/credentials/form | `outbound_blocked` / short message |
| `dns_failed` | Resolution failure | safe message |
| `redirect_loop` / `redirect_invalid` | Redirect abuse | safe message |
| `response_too_large` | Size limits | safe message |

Policy denials log `mcp_outbound_denied` with `code` — **no secrets, no internal IP in public message**.

## Deployment: egress firewall / proxy

Defense in depth — app policy is necessary but not sufficient:

1. **Egress allowlist at network edge** (cloud SG / iptables / service mesh): Hub API/worker may only reach LLM providers, allowlisted MCP CIDRs, and package registries as required.  
2. **No instance metadata** from app subnets (`169.254.169.254` deny).  
3. Optional **forward proxy** with its own destination ACL; set explicit proxy in config later (client uses `trust_env=False` today to avoid accidental env proxy bypass).  
4. Run MCP HTTP only against **allowlisted** lab endpoints; prefer sandboxed STDIO/memory for untrusted tools (see [MCP_STDIO_SANDBOX.md](MCP_STDIO_SANDBOX.md)).  
5. Alert on repeated `mcp_outbound_denied` / `ssrf_blocked` audit/log volume.

## Tests

- `tests/test_outbound_policy.py`  
- `tests/test_mcp_network_security.py`  
- Existing `test_mcp_ssrf_blocked` in `test_mcp_chat_loop.py`
