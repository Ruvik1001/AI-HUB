# Cost-first setup (team of ~5)

Goal: controlled pay-per-token usage instead of five flat Cursor Pro seats.

## Recommended API keys

| Priority | Provider | Why |
|---|---|---|
| 1 | **OpenRouter** | Single key, many models, simpler accounting |
| 2 | DeepSeek / Gemini / Anthropic / OpenAI | Optional direct billing if cheaper |
| 3 | Embeddings via OpenRouter or `text-embedding-3-small` | Memory search |
| 4 | Local Ollama/vLLM | Zero API cost for Ask / nano |

Store keys only in `instances/<id>/secrets.env` or via the Secrets wizard. Never commit them.

## Model tiers

| Tier | Use | Example upstream class |
|---|---|---|
| `nano` | Router, short Ask | Flash / cheap chat |
| `cheap` | Drafts, hotfix, Debug explore | DeepSeek Flash / Qwen Coder |
| `standard` | Day-to-day Agent coding | Mid coder models |
| `strong` | Architecture, security, final Plan | Sonnet / GPT / Gemini Pro — rare |
| `embed` | Memory | Small embedding model |

## Policies (defaults for Shared)

- 80–90% traffic on nano/cheap/standard
- Soft + hard daily/monthly budgets per user; hub monthly cap
- Alerts at 70% / 90%; hard-stop at 100%
- Ask/Plan stay cheap; Boost / agent tier lifts to strong
- Export usage CSV/JSON from the dashboard for review

## Where to configure

- `instances/<id>/hub.yaml` — budgets, default mode, hub mode
- LiteLLM config under `deploy/docker/litellm/` — upstream model map
- Web: Settings → Budget / Usage
