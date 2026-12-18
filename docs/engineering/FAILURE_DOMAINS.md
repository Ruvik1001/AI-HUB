# Failure domains

| Failure | Expected behavior | Evidence level |
|---------|-------------------|----------------|
| MCP tools unavailable | Chat continues; MCP actions gated `beta`/`config` | Code path in chat + capability report; chaos kill MCP **NOT RUN** |
| One STDIO MCP server crash | Other servers unaffected (sandbox per server) | Unit/sandbox design; live dind **NOT RUN** |
| Artifact worker crash | Task lease expires → another worker / DLQ | Unit lease recovery; live kill **NOT RUN** |
| Coding worker crash | Same lease model | Unit; live **NOT RUN** |
| Integration worker crash | Other pools continue | Role isolation unit **PASS** |
| Redis down | New background enqueue degraded; PG rows kept | Design; live Redis kill **NOT RUN** |
| One API instance down | LB to remaining (when multi-API deployed) | Topology docs; multi-API drill **NOT RUN** |
| Postgres down | Writes fail closed | `/readyz` DB required |
| Wrong worker pool gets job | `rejected_wrong_pool`; task stays queued | **PASS** unit Prompt 24 |

Russian: [FAILURE_DOMAINS.ru.md](FAILURE_DOMAINS.ru.md).
