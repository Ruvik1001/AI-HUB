"""In-process MCP fixtures for tests and transport=memory servers."""

from __future__ import annotations

from typing import Callable

from mcp.server import MCPServer


def echo_server() -> MCPServer:
    """Minimal tool server used in E2E tests."""
    srv = MCPServer("aihub-echo")

    @srv.tool()
    def echo_msg(text: str) -> str:
        """Echo text back for Hub MCP integration tests."""
        return text

    @srv.tool()
    def add_numbers(a: int, b: int) -> int:
        """Add two integers."""
        return a + b

    return srv


FIXTURES: dict[str, Callable[[], MCPServer]] = {
    "echo": echo_server,
}


def get_fixture(name: str) -> MCPServer:
    factory = FIXTURES.get((name or "").strip().lower())
    if not factory:
        raise KeyError(f"unknown MCP fixture: {name}")
    return factory()
