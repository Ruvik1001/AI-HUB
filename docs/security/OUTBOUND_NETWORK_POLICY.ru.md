# Политика исходящей сети (SSRF / DNS rebinding / redirects)

**Code:** `packages/core/src/ai_hub_core/outbound_policy.py` · MCP transport `packages/mcp_manager/.../secure_http.py`  
**Related:** [MCP_AUTHORIZATION.ru.md](MCP_AUTHORIZATION.ru.md), baseline risk **R-04**

## Scope

| Path | Policy |
|------|--------|
| MCP Streamable HTTP / SSE | Full: authorize + **pin peer IP** on connect + no auto-redirect; SSE использует ту же factory |
| Assistant `http_request` / `web_fetch` | Общая IP/host classification; post-redirect host re-check (Operator `_allow_private` только для http_request) |
| LLM provider / GitHub OAuth | Фиксированные vendor URLs — не user-controlled (вне SSRF threat model здесь) |

## Defaults

- Schemes: **HTTPS** для public destinations; HTTP только с `allow_insecure_http` или matching **egress allowlist**.
- Block: loopback, RFC1918, link-local, multicast, reserved, unspecified, cloud metadata IPs/hosts, `.local`/`.internal`/… кроме allowlisted hostname.
- Без URL embedded credentials; без secrets в query keys.
- **Нет** глобального `AIHUB_MCP_ALLOW_PRIVATE` / request `allow_private` для MCP (игнорируется, если задан).

## Per-server LAN allowlist

В `config` MCP server:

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

Rules точные: allowlist `10.0.0.5:8443` **не** разрешает `10.0.0.6` или другие порты. IPv4 CIDR шире `/24` (IPv6 шире `/64`) отклоняется при parse time.

Audit grant/server changes должны фиксировать `owner` / `note`, когда есть (ops process).

## Контроль DNS rebinding

1. Resolve hostname → candidate IPs.  
2. Фильтр через policy (+ allowlist).  
3. **Pin** первый allowed IP в socket connect URL.  
4. Сохранить original hostname для `Host` + TLS SNI (`sni_hostname`).  

Поздний DNS answer на private IP не меняет уже закреплённый peer.

## Redirects

MCP clients используют `follow_redirects=False`. Manual helper `safe_follow_redirects`:

- Макс. 3 hops.
- Re-authorize каждый `Location`.
- Strip `Authorization` / `Cookie` на cross-origin hops.
- Policy denials **не** ретраятся как network errors (`retryable=False`).

## Timeouts и size

| Limit | Default |
|-------|---------|
| Connect | 10s |
| Read | из server `timeout` (min 30s) |
| Total pool | 120s |
| Response body (helpers) | 8 MiB |
| Headers | 64 KiB |

## Errors

| Code | Значение | User-visible |
|------|---------|--------------|
| `ssrf_blocked` | Private/metadata/blocked dest | `outbound_blocked` |
| `invalid_url` | Scheme/credentials/form | `outbound_blocked` / short message |
| `dns_failed` | Resolution failure | safe message |
| `redirect_loop` / `redirect_invalid` | Redirect abuse | safe message |
| `response_too_large` | Size limits | safe message |

Policy denials логируют `mcp_outbound_denied` с `code` — **без secrets, без internal IP в public message**.

## Deployment: egress firewall / proxy

Defense in depth — app policy необходима, но недостаточна:

1. **Egress allowlist на network edge** (cloud SG / iptables / service mesh): Hub API/worker могут достигать только LLM providers, allowlisted MCP CIDRs и package registries по необходимости.  
2. **No instance metadata** из app subnets (deny `169.254.169.254`).  
3. Опциональный **forward proxy** со своим destination ACL; явный proxy в config позже (client сегодня `trust_env=False`, чтобы избежать accidental env proxy bypass).  
4. Запускайте MCP HTTP только на **allowlisted** lab endpoints; предпочитайте sandboxed STDIO/memory для untrusted tools (см. [MCP_STDIO_SANDBOX.ru.md](MCP_STDIO_SANDBOX.ru.md)).  
5. Алерт на повторяющийся объём audit/log `mcp_outbound_denied` / `ssrf_blocked`.

## Tests

- `tests/test_outbound_policy.py`  
- `tests/test_mcp_network_security.py`  
- Существующий `test_mcp_ssrf_blocked` в `test_mcp_chat_loop.py`