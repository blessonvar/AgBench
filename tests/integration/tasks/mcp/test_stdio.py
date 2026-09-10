"""Validate the stdio protocol of workload-local MCP servers."""

import os
from pathlib import Path
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent


REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
SERVER_PATHS = (
    REPOSITORY_ROOT
    / "tasks/tests/read-hello-two-node/mcp/main.py",
)


@pytest.fixture
def anyio_backend() -> str:
    """Run asynchronous tests with asyncio."""

    return "asyncio"


@pytest.mark.parametrize("server_path", SERVER_PATHS)
@pytest.mark.anyio
async def test_lists_and_executes_exact_read_tool(
    tmp_path: Path,
    server_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "hello.md").write_text(
        "hello tunmo\n",
        encoding="utf-8",
    )
    server = StdioServerParameters(
        command=sys.executable,
        args=[str(server_path)],
        env={
            **os.environ,
            "AGBENCH_WORKSPACE_ROOT": str(workspace),
        },
    )

    async with stdio_client(server) as (
        read_stream,
        write_stream,
    ):
        async with ClientSession(
            read_stream,
            write_stream,
        ) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert [
                tool.name
                for tool in tools.tools
            ] == ["read"]

            result = await session.call_tool(
                "read",
                {
                    "path": "hello.md",
                    "offset": 1,
                    "limit": 2000,
                },
            )

    assert result.isError is not True
    assert [
        block.text
        for block in result.content
        if isinstance(block, TextContent)
    ] == ["hello tunmo\n"]
