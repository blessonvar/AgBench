"""Validate architecture MCP deployment, routing, tools, and cancellation in real task containers."""

import asyncio
import json
import os
from pathlib import Path
import subprocess
import uuid

import pytest

from agbench_runner.agent import load_agent_config
from agbench_runner.docker import start_environment_containers, stop_environment_containers
from agbench_runner.mcp_bundle import prepare_mcp_bundle
from agbench_runner.mcp_gateway import McpGateway, create_mcp_gateway_routes
from agbench_runner.workload import BuildConfig, EnvironmentNode, Workload, VerifierConfig


IMAGE = os.environ.get("AGBENCH_TEST_MCP_GATEWAY_IMAGE")
ROOT = Path(__file__).parents[4]
BRIDGE = ROOT / "runtime/pi/mcp-adapter/gateway-stdio.mjs"


async def _request(process, document):
    process.stdin.write((json.dumps(document) + "\n").encode())
    await process.stdin.drain()
    while True:
        line = await asyncio.wait_for(process.stdout.readline(), timeout=30)
        if not line:
            stderr = await process.stderr.read()
            raise AssertionError(f"MCP bridge closed: {stderr.decode()}")
        response = json.loads(line)
        if response.get("id") == document.get("id"):
            return response


async def _connect(socket, token, node):
    process = await asyncio.create_subprocess_exec(
        "node", str(BRIDGE), str(socket), token, node,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    initialized = await _request(process, {
        "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "agbench-gateway-test", "version": "0.1.0"},
        },
    })
    assert "result" in initialized
    process.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
    await process.stdin.drain()
    return process


def _text(result):
    assert not result.get("isError"), result
    return "\n".join(block["text"] for block in result["content"] if block["type"] == "text")


async def _exercise_gateway(socket, workload, agent, containers):
    routes = create_mcp_gateway_routes(workload, agent, {c.node_id: c.name for c in containers})
    async with McpGateway(socket, routes, token="integration-capability") as gateway:
        for bad in ({"token": "wrong", "node": "one"}, {"token": gateway.token, "node": "missing"}):
            reader, writer = await asyncio.open_unix_connection(socket)
            writer.write((json.dumps({"schema_version": 1, **bad}) + "\n").encode())
            await writer.drain()
            assert await asyncio.wait_for(reader.read(), timeout=10) == b""
            writer.close()
            await writer.wait_closed()
        processes = []
        try:
            for node in ("one", "two"):
                process = await _connect(socket, gateway.token, node)
                processes.append(process)
                tools = await _request(process, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
                # MCP discovery is unordered; the adapter orders Agent-visible tools by the architecture declaration.
                assert sorted(tool["name"] for tool in tools["result"]["tools"]) == sorted(agent.mcp.tools)
                counter = 10

                async def call(name, arguments):
                    nonlocal counter
                    counter += 1
                    response = await _request(process, {
                        "jsonrpc": "2.0", "id": counter, "method": "tools/call",
                        "params": {"name": name, "arguments": arguments},
                    })
                    assert "result" in response, response
                    return response["result"]

                # The same relative path must resolve to distinct node workspaces.
                _text(await call("write", {"path": "sample.txt", "content": f"{node}\nneedle\nlast\n"}))
                assert _text(await call("read", {"path": "sample.txt", "offset": 2, "limit": 1})).startswith("needle")
                _text(await call("edit", {"path": "sample.txt", "edits": [{"oldText": "last", "newText": "edited"}]}))
                assert "sample.txt" in _text(await call("ls", {"path": "."}))
                assert "sample.txt" in _text(await call("find", {"pattern": "*.txt"}))
                assert "needle" in _text(await call("grep", {"pattern": "needle", "path": "."}))
                expected = "/workspace" if node == "one" else "/workspace-two"
                assert _text(await call("bash", {"command": "pwd; id -un", "timeout": 5})).strip() == expected + "\nbenchmark"
                denied = await call("write", {"path": "/opt/agbench/mcp/forbidden.txt", "content": "bad"})
                assert denied.get("isError") is True
                # Cancel the running bash command, prevent its later write, and keep the connection usable.
                cancellation_id = 100
                process.stdin.write((json.dumps({
                    "jsonrpc": "2.0", "id": cancellation_id, "method": "tools/call",
                    "params": {"name": "bash", "arguments": {
                        "command": "touch started; sleep 2; touch should-not-exist", "timeout": 10,
                    }},
                }) + "\n").encode())
                await process.stdin.drain()
                container = next(c for c in containers if c.node_id == node)
                for _ in range(50):
                    probe = await asyncio.to_thread(subprocess.run, ["docker", "exec", container.name, "test", "-f", expected + "/started"], capture_output=True)
                    if probe.returncode == 0:
                        break
                    await asyncio.sleep(0.02)
                assert probe.returncode == 0
                process.stdin.write((json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": cancellation_id, "reason": "integration test"}}) + "\n").encode())
                await process.stdin.drain()
                await asyncio.sleep(2.2)
                assert "should-not-exist" not in _text(await call("ls", {"path": "."}))
                assert _text(await call("read", {"path": "sample.txt"})).startswith(node + "\n")
        finally:
            for process in processes:
                if process.returncode is None:
                    process.stdin.close()
                    await process.stdin.wait_closed()
                    try:
                        await asyncio.wait_for(process.wait(), timeout=10)
                    except TimeoutError:
                        process.kill()
                        await process.wait()


@pytest.mark.skipif(not IMAGE, reason="AGBENCH_TEST_MCP_GATEWAY_IMAGE is not set")
@pytest.mark.parametrize("architecture", ["sl", "sc", "cl", "lc"])
def test_architecture_tools_execute_in_isolated_task_nodes(tmp_path, architecture):
    agent = load_agent_config(ROOT / "agents" / architecture / "agent.yaml")
    bundle = prepare_mcp_bundle(agent.mcp, tmp_path / "cache")
    nodes = tuple(EnvironmentNode(
        id=name, description=name, build=BuildConfig(context=tmp_path, dockerfile=tmp_path / "Dockerfile"),
        image=IMAGE, network="none", workspace=workspace,
    ) for name, workspace in (("one", "/workspace"), ("two", "/workspace-two")))
    workload = Workload(id="mcp-test", root=tmp_path, instruction_path=tmp_path / "instruction.md",
                        environments=nodes, verifier=VerifierConfig(node="one"))
    containers = start_environment_containers(workload, "mcp-test-" + uuid.uuid4().hex[:10], mcp_bundle=bundle.directory)
    try:
        # The fixture image has no Node or MCP; executable tools must come from the architecture bundle.
        probe = subprocess.run(["docker", "exec", containers[0].name, "sh", "-c", "command -v node"], capture_output=True)
        assert probe.returncode != 0
        asyncio.run(_exercise_gateway(tmp_path / "gateway.sock", workload, agent, containers))
    finally:
        stop_environment_containers(containers)
