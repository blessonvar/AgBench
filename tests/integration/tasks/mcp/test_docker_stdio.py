"""Validate the MCP stdio boundary inside a workload container."""

import os

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent


CONTAINER_NAME = os.environ.get(
    "AGBENCH_TEST_WORKLOAD_CONTAINER"
)


@pytest.fixture
def anyio_backend() -> str:
    """Run asynchronous tests with asyncio."""

    return "asyncio"


@pytest.mark.skipif(
    not CONTAINER_NAME,
    reason="AGBENCH_TEST_WORKLOAD_CONTAINER is not set",
)
@pytest.mark.anyio
async def test_read_tool_executes_inside_docker() -> None:
    server = StdioServerParameters(
        command="docker",
        args=[
            "exec",
            "--interactive",
            CONTAINER_NAME,
            "node",
            "/opt/agbench/workload-mcp/dist/src/main.js",
        ],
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
            ] == ["read", "bash", "edit", "write"]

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
