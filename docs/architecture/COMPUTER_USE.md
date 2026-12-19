# Computer-use MCP

Computer-use is an opt-in local MCP process on the user machine (`apps/computer-use/server.py`, JSON-RPC `POST /mcp`). It is not loaded inside the Hub API.

- Default: off. Bind is loopback only (`127.0.0.1:8742`).
- Start requires `--enable` and at least one `--allow` window title.
- Dangerous tools (`click`, `type`, `key`, `scroll`) require `confirm: true`.
- Hub stores grants in `computer_use_grants` after consent + allowlist. Execution stays on the workstation.
- Audit log: `~/.aihub/computer-use/audit.jsonl`.
- Kill switch: stop the process or revoke the grant.

This is control of the user's own PC. It is not remote control of other machines.
