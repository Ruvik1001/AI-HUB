# Privacy — Local AI

Policies (`ai_hub_llm.privacy_policies`):

| Policy | Cloud inference |
|--------|-----------------|
| `local_only` | Forbidden |
| `local_preferred` | Only with explicit `allow_cloud_fallback` |
| `cloud_ok` / defaults | Allowed per Hub config |

Device Gateway default: `participate_in_server_tasks=false`. Empty project allowlist denies Hub jobs.

Runtime chat does **not** execute tools. Logs/metrics omit prompt bodies and secrets (correlation IDs only).

See also Hub [privacy.md](../privacy.md) if present.
