"""Reference MCP servers for CI / staging E2E (not production templates).

- ``echo`` memory fixture (in-process)
- STDIO: ``python -m ai_hub_mcp_manager.reference_servers``
- Streamable HTTP: use ``echo_http_app()`` with uvicorn in tests
"""

from __future__ import annotations

from ai_hub_mcp_manager.fixtures import echo_server


def echo_http_app():
    """Starlette ASGI app exposing Streamable HTTP at ``/mcp``."""
    return echo_server().streamable_http_app()


def main() -> None:
    """Run reference STDIO echo server (official SDK)."""
    import anyio

    srv = echo_server()
    anyio.run(srv.run_stdio_async)


if __name__ == "__main__":
    main()
