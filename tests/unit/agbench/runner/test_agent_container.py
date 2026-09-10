"""Validate Agent container creation, attachment, and cleanup boundaries."""

from pathlib import Path
import subprocess
from typing import Any

import pytest

from agbench_runner.agent import AgentConfig, AgentMcp, AgentRuntime
from agbench_runner import agent_container as module
from agbench_runner.agent_container import (
    RunningAgentContainer,
    create_agent_container,
    remove_agent_container,
)


def _agent(tmp_path: Path) -> AgentConfig:
    return AgentConfig(
        mcp=AgentMcp(image="fixture/mcp:dev", bundle_path="/opt/agbench/mcp", command=("bin/serve",), tools=("read",)),
        id="pi-native-deepseek",
        root=tmp_path,
        runtime=AgentRuntime(
            image="agbench/pi-native:dev",
            working_directory="/opt/agbench/agents/pi-native",
            command=("node_modules/.bin/pi",),
            extensions=(),
            environment=(("STATIC_SETTING", "value"),),
            inherit_environment=("DEEPSEEK_API_KEY",),
            network="host",
        ),
        model="deepseek/model",
    )


def _completed(
    command: list[str],
    stdout: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(command, 0, stdout, "")


def test_creates_agent_container_without_secret_in_argv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    config = runtime / "mcp-nodes.json"
    config.write_text("{}\n", encoding="utf-8")
    calls: list[list[str]] = []

    def run(command: list[str], **kwargs: Any) -> Any:
        calls.append(command)
        return _completed(command, "agent-container-id\n")

    monkeypatch.setattr(module.subprocess, "run", run)
    container = create_agent_container(
        _agent(tmp_path),
        "attempt-01",
        runtime,
        ("node_modules/.bin/pi", "--mode", "rpc"),
        "deepseek/model",
    )

    assert container == RunningAgentContainer(
        name="agbench-attempt-01-agent",
        container_id="agent-container-id",
        attach_command=(
            "docker",
            "start",
            "--attach",
            "--interactive",
            "agbench-attempt-01-agent",
        ),
    )
    command = calls[0]
    assert command[:2] == ["docker", "create"]
    assert command[command.index("--log-driver") + 1] == "json-file"
    assert "max-size=20m" in command
    assert "max-file=3" in command
    assert "DEEPSEEK_API_KEY" in command
    assert not any(
        value.startswith("DEEPSEEK_API_KEY=")
        for value in command
    )
    assert "agbench.role=agent" in command
    assert "AGBENCH_PI_STARTUP_DEADLINE_FILE=/run/agbench/runtime/pi-startup.json" in command
    assert "/var/run/docker.sock" not in command
    assert any(
        value
        == (
            f"type=bind,source={runtime.resolve()},"
            "target=/run/agbench/runtime,readonly"
        )
        for value in command
    )
    assert command[-3:] == [
        "node_modules/.bin/pi",
        "--mode",
        "rpc",
    ]


def test_removes_agent_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def run(command: list[str], **kwargs: Any) -> Any:
        calls.append(command)
        return _completed(command)

    monkeypatch.setattr(module.subprocess, "run", run)
    remove_agent_container(
        RunningAgentContainer("agent", "id", ("attach",))
    )

    assert calls == [["docker", "rm", "--force", "agent"]]
