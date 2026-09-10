"""Validate MCP gateway trusted routing and lifecycle boundaries."""

from pathlib import Path

import pytest

from agbench_runner.agent import AgentConfig, AgentMcp, AgentRuntime
from agbench_runner.mcp_gateway import (
    McpGateway,
    McpGatewayError,
    create_mcp_gateway_routes,
)
from agbench_runner.workload import (
    BuildConfig,
    EnvironmentNode,
    VerifierConfig,
    Workload,
)


def _agent() -> AgentConfig:
    return AgentConfig(
        id="fixture",
        root=Path("/unused"),
        runtime=AgentRuntime("fixture", "/agent", ("pi",), ()),
        mcp=AgentMcp(
            "fixture-mcp", "/source-bundle", ("bin/serve", "--literal", "a b"), ("read",),
        ),
    )


def _workload(*node_ids: str) -> Workload:
    return Workload(
        id="fixture",
        root=Path("/unused"),
        instruction_path=Path("/unused/instruction.md"),
        environments=tuple(
            EnvironmentNode(
                id=node_id,
                description=f"Purpose of {node_id}.",
                build=BuildConfig(
                    context=Path("/unused"),
                    dockerfile=Path("/unused/Dockerfile"),
                ),
                image="fixture",
                network="none",
                workspace=f"/app/{node_id}",
            )
            for node_id in node_ids
        ),
        verifier=VerifierConfig(node=node_ids[0]),
    )


def test_creates_ordered_host_trusted_routes() -> None:
    routes = create_mcp_gateway_routes(
        _workload("node_1", "node_2"),
        _agent(),
        {"node_2": "container-2", "node_1": "container-1"},
    )
    assert [route.node_id for route in routes] == ["node_1", "node_2"]
    assert routes[0].container == "container-1"
    assert routes[0].command == ("/opt/agbench/mcp/bin/serve", "--literal", "a b")
    assert routes[1].command == routes[0].command
    assert routes[0].workspace == "/app/node_1"
    assert routes[1].workspace == "/app/node_2"
    assert routes[0].environment == (
        ("AGBENCH_WORKSPACE_ROOT", "/app/node_1"), ("PI_OFFLINE", "1"),
    )


@pytest.mark.parametrize(
    ("containers", "message"),
    [
        ({"node_1": "one"}, "missing containers for nodes: node_2"),
        (
            {"node_1": "one", "node_2": "two", "other": "three"},
            "unknown container nodes: other",
        ),
        (
            {"node_1": "shared", "node_2": "shared"},
            "each node must use a distinct container",
        ),
        (
            {"node_1": "invalid name", "node_2": "two"},
            "invalid container name for node node_1",
        ),
    ],
)
def test_rejects_invalid_route_mapping(
    containers: dict[str, str], message: str
) -> None:
    with pytest.raises(McpGatewayError, match=message):
        create_mcp_gateway_routes(
            _workload("node_1", "node_2"), _agent(), containers
        )


def test_gateway_requires_non_empty_capability(tmp_path: Path) -> None:
    routes = create_mcp_gateway_routes(
        _workload("workspace"), _agent(), {"workspace": "container"}
    )
    with pytest.raises(McpGatewayError, match="non-empty string"):
        McpGateway(tmp_path / "gateway.sock", routes, token="")
