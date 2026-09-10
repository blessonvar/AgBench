"""Validate Agent-visible MCP runtime configuration and output boundaries."""

import json
from pathlib import Path

import pytest

from agbench_runner.agent import AgentConfig, AgentMcp, AgentRuntime
from agbench_runner.runtime_config import (
    RuntimeConfigError,
    create_runtime_mcp_config,
    write_runtime_mcp_config,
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
        mcp=AgentMcp("fixture-mcp", "/bundle", ("bin/serve",), ("read", "grep")),
    )


def _workload(*node_ids: str) -> Workload:
    return Workload(
        id="test-workload",
        root=Path("/unused"),
        instruction_path=Path("/unused/instruction.md"),
        environments=tuple(
            EnvironmentNode(
                id=node_id,
                description=f"Purpose of {node_id}.",
                build=BuildConfig(
                    context=Path(f"/unused/{node_id}"),
                    dockerfile=Path(f"/unused/{node_id}/Dockerfile"),
                ),
                image=f"agbench/{node_id}:dev",
                network="none",
                workspace="/app",
            )
            for node_id in node_ids
        ),
        verifier=VerifierConfig(node=node_ids[0]),
    )


def test_creates_ordered_authority_free_document() -> None:
    config = create_runtime_mcp_config(
        _workload("node_1", "node_2"),
        _agent(),
        "/run/agbench/runtime/mcp-gateway.sock",
        "fixture-token",
    )

    assert config.to_document() == {
        "schema_version": 2,
        "tools": ["read", "grep"],
        "gateway": {
            "transport": "unix",
            "socket": "/run/agbench/runtime/mcp-gateway.sock",
            "token": "fixture-token",
        },
        "nodes": [
            {"id": "node_1", "description": "Purpose of node_1."},
            {"id": "node_2", "description": "Purpose of node_2."},
        ],
    }
    document_text = json.dumps(config.to_document())
    assert "container" not in document_text
    assert "command" not in document_text


@pytest.mark.parametrize(
    ("socket_path", "token", "message"),
    [
        ("relative.sock", "token", "absolute POSIX path"),
        ("/run/gateway.sock", "", "non-empty string"),
    ],
)
def test_rejects_invalid_gateway(
    socket_path: str,
    token: str,
    message: str,
) -> None:
    with pytest.raises(RuntimeConfigError, match=message):
        create_runtime_mcp_config(
            _workload("workspace"), _agent(), socket_path, token
        )


def test_writes_runtime_document_atomically(tmp_path: Path) -> None:
    attempt_directory = tmp_path / "runtime"
    attempt_directory.mkdir()
    output_path = attempt_directory / "mcp-nodes.json"
    config = create_runtime_mcp_config(
        _workload("workspace"),
        _agent(),
        "/run/agbench/runtime/mcp-gateway.sock",
        "fixture-token",
    )

    written_path = write_runtime_mcp_config(config, output_path)

    assert written_path == output_path.resolve()
    assert json.loads(output_path.read_text(encoding="utf-8")) == (
        config.to_document()
    )
    assert output_path.read_bytes().endswith(b"\n")
    assert list(attempt_directory.glob(".mcp-nodes.json.*.tmp")) == []


def test_requires_existing_output_parent(tmp_path: Path) -> None:
    config = create_runtime_mcp_config(
        _workload("workspace"),
        _agent(),
        "/run/agbench/runtime/mcp-gateway.sock",
        "fixture-token",
    )
    with pytest.raises(
        RuntimeConfigError, match="parent directory does not exist"
    ):
        write_runtime_mcp_config(
            config, tmp_path / "missing/mcp-nodes.json"
        )
