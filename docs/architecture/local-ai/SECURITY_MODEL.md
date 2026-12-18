# Local AI — security model

## Trust zones

| Zone | Trust |
|------|-------|
| Hub control plane | Trusted for authz/policy |
| Local Runtime | Semi-trusted user machine; sandboxed adapters |
| IDE Extension | Untrusted for secrets of cloud providers; holds user JWT only |
| Model files | Untrusted content — verify checksums on install |
| Cloud LLM | Existing SSRF/budget rules |

## Controls

1. **Outbound-only** device channel (long-poll/WebSocket client from Runtime).  
2. **Loopback-only** local inference API (`127.0.0.1` / `::1`); optional token.  
3. **Pairing**: user authenticates to Hub → issues device credentials scoped to `hub_id`, `user_id`, project allowlist.  
4. **Revocation**: Hub logout/device revoke; Runtime stops claiming.  
5. **Project grant**: device jobs only for allowed `project_id`s.  
6. **No cloud provider keys** on device for Hub cloud calls — Hub keeps keys.  
7. **Prompt privacy**: Scenario A may withhold prompts from Hub; Scenario B sends only what agent policy allows (redaction hooks).  
8. **Installer**: HTTPS + checksum; refuse unsigned/corrupt packs.  
9. **Do not** reuse `local-bridge` FS protocol for inference (keeps FS attack surface separate).  
10. **Logging**: no weights, no full prompts in Hub logs by default for local-only mode.

## Threats → mitigations

| Threat | Mitigation |
|--------|------------|
| LAN attacker hits inference port | Default bind localhost |
| Stolen device token | Short access TTL + refresh rotate; revoke list |
| Malicious model file | Checksums; optional eval gate |
| Extension compromise | Cannot read Runtime keychain if OS-isolated; still treat as user-equivalent |
| Hub SSRF via device callback URL | Device only calls Hub origin from pairing |

Related: [../../security/LOCAL_EXECUTION_THREAT_MODEL.md](../../security/LOCAL_EXECUTION_THREAT_MODEL.md) (FS/shell — complementary).

Russian: [SECURITY_MODEL.ru.md](SECURITY_MODEL.ru.md).
