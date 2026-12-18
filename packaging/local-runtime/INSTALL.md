# Local Inference Runtime — install / update / remove

Model weights are **never** included in this package. Install models via Local AI Manager or Runtime registry APIs after install.

## Install (developer / beta)

```bash
# From AI-HUB workspace
uv sync --all-packages
# or wheel:
python scripts/packaging/build_local_runtime.py
pip install dist/local-runtime/ai_hub_local_runtime-*.whl
```

```bash
aihub-local-runtime serve --adapter fixture   # smoke
aihub-local-runtime diagnose --json
```

Default bind: `127.0.0.1:8741`. Data dir: `~/.aihub/local-runtime/`.

## IDE integration

1. Install AI-HUB IDE extension (`extensions/ai-hub`).
2. Start Local Runtime on the same machine (loopback only).
3. Open **AI Hub: Local AI Manager** — extension discovers Runtime via loopback + bootstrap secret file; it does **not** run inference in Extension Host.

## Update

```bash
pip install --upgrade dist/local-runtime/ai_hub_local_runtime-*.whl
# or uv sync after pulling the repo
aihub-local-runtime diagnose
```

## Uninstall

```bash
pip uninstall ai-hub-local-runtime
# Optional: remove data (models, secret, logs)
# rm -rf ~/.aihub/local-runtime
```

## Recovery

| Symptom | Action |
|---------|--------|
| Port in use | `diagnose`; stop other Runtime; check `locks/runtime.lock` |
| `not_ready` | Check disk free; `adapter` health; restart `serve` |
| IDE offline | Confirm loopback URL; re-mint token; Runtime running |
| Corrupt model | Uninstall model in Manager; re-download with checksum |

## Supported packaging targets (honest)

| Target | Wheel build | Runtime verified |
|--------|-------------|------------------|
| Windows x64 | Yes (host) | Yes (this project’s Stage tests) |
| Linux x64 | Yes (CI job) | Fixture/process tests in CI |
| Windows ARM64 | Recipe only | **NOT VERIFIED** |
| Linux ARM64 | Recipe only | **NOT VERIFIED** |
| macOS Apple Silicon | Recipe only | **NOT VERIFIED** |
| macOS Intel | Recipe only | **NOT VERIFIED** |

Do not claim a platform “supported” until CI build + smoke tests are green for that runner.
