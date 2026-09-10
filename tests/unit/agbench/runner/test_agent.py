"""Validate Agent declarations and controlled Pi RPC command construction."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from agbench_runner.agent import (
    AgentConfigError,
    build_pi_rpc_command,
    load_agent_config,
)


def _agent_document() -> dict[str, Any]:
    return {
        "schema_version": 3,
        "id": "test-agent",
        "model": "provider/declared-model",
        "mcp": {
            "image": "agbench/test-agent-mcp:dev",
            "bundle_path": "/opt/agbench/mcp",
            "command": ["bin/serve"],
            "tools": ["read", "ls", "find", "grep", "bash", "edit", "write"],
        },
        "runtime": {
            "image": "agbench/test-agent:dev",
            "working_directory": "/opt/agbench/agent",
            "command": ["node_modules/.bin/pi"],
            "extensions": ["extensions/subagent.ts"],
            "environment": {
                "PI_SUBAGENT_MODEL": "provider/child-model",
            },
            "inherit_environment": ["DEEPSEEK_API_KEY"],
            "network": "host",
        },
    }


def _write_agent(
    tmp_path: Path,
    document: dict[str, Any],
) -> Path:
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/pi").write_text(
        "executable fixture\n",
        encoding="utf-8",
    )
    (tmp_path / "extensions").mkdir()
    (tmp_path / "extensions/subagent.ts").write_text(
        "export default {};\n",
        encoding="utf-8",
    )

    config_path = tmp_path / "agent.yaml"
    config_path.write_text(
        yaml.safe_dump(document, sort_keys=False),
        encoding="utf-8",
    )
    return config_path


def test_loads_agent_and_resolves_paths(
    tmp_path: Path,
) -> None:
    config = load_agent_config(
        _write_agent(tmp_path, _agent_document())
    )

    assert config.id == "test-agent"
    assert config.root == tmp_path.resolve()
    assert config.runtime.image == "agbench/test-agent:dev"
    assert config.runtime.working_directory == "/opt/agbench/agent"
    assert config.runtime.command == ("node_modules/.bin/pi",)
    assert config.runtime.extensions == (
        "/opt/agbench/agent/extensions/subagent.ts",
    )
    assert config.runtime.inherit_environment == (
        "DEEPSEEK_API_KEY",
    )
    assert config.runtime.network == "host"
    assert config.runtime.environment == (
        (
            "PI_SUBAGENT_MODEL",
            "provider/child-model",
        ),
    )
    assert config.model == "provider/declared-model"
    assert config.mcp.image == "agbench/test-agent-mcp:dev"
    assert config.mcp.bundle_path == "/opt/agbench/mcp"
    assert config.mcp.command == ("bin/serve",)
    assert config.mcp.tools == ("read", "ls", "find", "grep", "bash", "edit", "write")


def test_constructs_runner_controlled_pi_command(
    tmp_path: Path,
) -> None:
    config = load_agent_config(
        _write_agent(tmp_path, _agent_document())
    )
    benchmark_extension = "/opt/agbench/mcp/extension.ts"

    command = build_pi_rpc_command(
        config,
        benchmark_extension,
        model="provider/model",
    )

    assert command == (
        "node_modules/.bin/pi",
        "--mode",
        "rpc",
        "--no-session",
        "--no-extensions",
        "--no-skills",
        "--no-prompt-templates",
        "--no-builtin-tools",
        "--extension",
        benchmark_extension,
        "--extension",
        str(
            (
                "/opt/agbench/agent/extensions/subagent.ts"
            )
        ),
        "--model",
        "provider/model",
    )


def test_uses_agent_declared_model_without_override(
    tmp_path: Path,
) -> None:
    config = load_agent_config(
        _write_agent(tmp_path, _agent_document())
    )
    benchmark_extension = "/opt/agbench/mcp/extension.ts"

    command = build_pi_rpc_command(
        config,
        benchmark_extension,
    )

    assert command[-2:] == (
        "--model",
        "provider/declared-model",
    )


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (
            lambda document: document.update(
                {"unexpected": True}
            ),
            "unknown fields: unexpected",
        ),
        (
            lambda document: document.update(
                {"id": "invalid agent"}
            ),
            "agent.id is invalid",
        ),
        (
            lambda document: document["runtime"].update(
                {"extensions": ["../outside.ts"]}
            ),
            "relative container path",
        ),
        (
            lambda document: document["runtime"].update(
                {
                    "environment": {
                        "AGBENCH_AGENT_MODEL": "forbidden"
                    }
                }
            ),
            "Runner-reserved variable",
        ),
    ],
)
def test_rejects_invalid_agent_declaration(
    tmp_path: Path,
    mutation: object,
    message: str,
) -> None:
    document = _agent_document()
    assert callable(mutation)
    mutation(document)

    with pytest.raises(
        AgentConfigError,
        match=message,
    ):
        load_agent_config(
            _write_agent(tmp_path, document)
        )


def test_rejects_relative_benchmark_extension(
    tmp_path: Path,
) -> None:
    config = load_agent_config(
        _write_agent(tmp_path, _agent_document())
    )

    with pytest.raises(
        AgentConfigError,
        match="absolute container path",
    ):
        build_pi_rpc_command(
            config,
            "relative/extension.ts",
        )


def test_expands_model_and_static_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_MODEL", "custom-model")
    document = _agent_document()
    document["model"] = "local/${TEST_MODEL}"
    document["runtime"]["environment"] = {
        "MODEL": "${TEST_MODEL}", "LIMIT": "${UNSET_LIMIT:-8192}",
    }
    config = load_agent_config(_write_agent(tmp_path, document))
    assert config.model == "local/custom-model"
    assert dict(config.runtime.environment) == {"MODEL": "custom-model", "LIMIT": "8192"}


def test_missing_required_configuration_fails(tmp_path, monkeypatch):
    monkeypatch.delenv("MISSING_MODEL", raising=False)
    document = _agent_document()
    document["model"] = "local/${MISSING_MODEL}"
    with pytest.raises(AgentConfigError, match="MISSING_MODEL"):
        load_agent_config(_write_agent(tmp_path, document))


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("command", [], "non-empty list"),
        ("command", ["/usr/bin/node", "server.mjs"], "relative bundle path"),
        ("command", ["../serve"], "relative bundle path"),
        ("command", ["."], "relative bundle path"),
        ("bundle_path", "relative/bundle", "absolute container path"),
        ("bundle_path", "/opt/../bundle", "absolute container path"),
        ("tools", [], "non-empty list"),
        ("tools", ["read", "read"], "duplicates"),
        ("tools", ["read file"], "portable tool names"),
    ],
)
def test_rejects_invalid_architecture_mcp(tmp_path, field, value, message):
    document = _agent_document()
    document["mcp"][field] = value
    with pytest.raises(AgentConfigError, match=message):
        load_agent_config(_write_agent(tmp_path, document))


def test_requires_architecture_mcp(tmp_path):
    document = _agent_document()
    del document["mcp"]
    with pytest.raises(AgentConfigError, match="missing fields: mcp"):
        load_agent_config(_write_agent(tmp_path, document))


def test_rejects_previous_agent_schema(tmp_path):
    document = _agent_document()
    document["schema_version"] = 2
    with pytest.raises(AgentConfigError, match="schema_version must be 3"):
        load_agent_config(_write_agent(tmp_path, document))
