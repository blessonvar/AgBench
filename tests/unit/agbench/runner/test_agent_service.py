"""Validate the persistent Agent service lifecycle and per-attempt worker boundary."""

import json
from dataclasses import replace
from pathlib import Path
import subprocess
from typing import Any

import pytest

from agbench_runner.agent import AgentConfig, AgentMcp, AgentRuntime
from agbench_runner import agent_service as module
from agbench_runner.agent_service import (
    RunningAgentService,
    agent_service_fingerprint,
    create_agent_service_worker_command,
    start_agent_service,
    stop_agent_service,
)


def _agent(tmp_path: Path) -> AgentConfig:
    return AgentConfig(
        id="pi-native-qwen",
        root=tmp_path,
        runtime=AgentRuntime(
            image="agbench/pi-native:dev",
            working_directory="/opt/agbench/agents/pi-native",
            command=("node_modules/.bin/pi",),
            extensions=("/opt/agbench/agents/pi-native/local.ts",),
            environment=(("STATIC_SETTING", "value"),),
            inherit_environment=("DEEPSEEK_API_KEY",),
            network="host",
        ),
        model="local/model",
        mcp=AgentMcp("agbench/test-mcp:dev", "/bundle", ("bin/serve",), ("read",)),
    )


def _completed(
    command: list[str],
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        command, returncode, stdout, stderr
    )


def test_starts_service_without_docker_authority_or_secret_value(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent = _agent(tmp_path)
    runtime_root = tmp_path / "runtime"
    calls: list[list[str]] = []
    run_command: list[str] | None = None
    inspect_count = 0

    def run(command: list[str], **kwargs: Any) -> Any:
        nonlocal inspect_count, run_command
        calls.append(command)
        if command[1:3] == ["container", "inspect"]:
            inspect_count += 1
            if inspect_count == 1:
                return _completed(
                    command,
                    1,
                    stderr="Error: No such object: service",
                )
            assert run_command is not None
            fingerprint_label = next(
                value
                for value in run_command
                if value.startswith("agbench.agent_fingerprint=")
            )
            fingerprint = fingerprint_label.split("=", 1)[1]
            document = [
                {
                    "Id": "service-container-id",
                    "Image": "sha256:image-id",
                    "Config": {
                        "Labels": {
                            "agbench.role": "agent-service",
                            "agbench.agent_id": agent.id,
                            "agbench.agent_fingerprint": fingerprint,
                        }
                    },
                    "State": {"Running": True},
                    "Mounts": [
                        {
                            "Source": str(runtime_root.resolve()),
                            "Destination": "/run/agbench/attempts",
                            "RW": False,
                        }
                    ],
                }
            ]
            return _completed(command, stdout=json.dumps(document))
        if command[1:3] == ["image", "inspect"]:
            image_id = "sha256:mcp-image-id" if command[-1] == agent.mcp.image else "sha256:image-id"
            return _completed(command, stdout=image_id + "\n")
        if command[1] == "run":
            run_command = command
            return _completed(command, stdout="service-container-id\n")
        raise AssertionError(command)

    monkeypatch.setattr(module.subprocess, "run", run)
    service = start_agent_service(agent, runtime_root)

    assert service.name == "agbench-agent-service-pi-native-qwen"
    assert service.runtime_root == runtime_root.resolve()
    assert service.mcp_image_id == "sha256:mcp-image-id"
    assert run_command is not None
    assert "/var/run/docker.sock" not in run_command
    assert run_command[run_command.index("--log-driver") + 1] == "json-file"
    assert "max-size=20m" in run_command
    assert "max-file=3" in run_command
    assert "DEEPSEEK_API_KEY" in run_command
    assert not any(
        value.startswith("DEEPSEEK_API_KEY=")
        for value in run_command
    )
    assert any(
        value
        == (
            f"type=bind,source={runtime_root.resolve()},"
            "target=/run/agbench/attempts,readonly"
        )
        for value in run_command
    )


def test_constructs_independent_service_worker_command(
    tmp_path: Path,
) -> None:
    agent = _agent(tmp_path)
    service = RunningAgentService(
        name="agbench-agent-service-pi-native-qwen",
        container_id="container-id",
        agent_id=agent.id,
        fingerprint=agent_service_fingerprint(
            agent, "sha256:image-id", "sha256:mcp-image-id"
        ),
        runtime_root=tmp_path,
        mcp_image_id="sha256:mcp-image-id",
    )

    command = create_agent_service_worker_command(
        service,
        agent,
        "attempt-01",
        ("node_modules/.bin/pi", "--mode", "rpc"),
        "local/model",
    )

    assert command[:3] == ("docker", "exec", "--interactive")
    assert "AGBENCH_ATTEMPT_ID=attempt-01" in command
    assert (
        "AGBENCH_PI_STARTUP_DEADLINE_FILE="
        "/run/agbench/attempts/attempt-01/pi-startup.json"
    ) in command
    assert (
        "AGBENCH_MCP_NODES_FILE=/run/agbench/attempts/"
        "attempt-01/mcp-nodes.json"
    ) in command
    assert command[-3:] == (
        "node_modules/.bin/pi",
        "--mode",
        "rpc",
    )


def test_stops_service(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def run(command: list[str], **kwargs: Any) -> Any:
        calls.append(command)
        return _completed(command)

    monkeypatch.setattr(module.subprocess, "run", run)
    stop_agent_service(_agent(tmp_path))
    assert calls == [
        [
            "docker",
            "rm",
            "--force",
            "agbench-agent-service-pi-native-qwen",
        ]
    ]


def test_service_fingerprint_covers_mcp_identity_and_contract(tmp_path):
    agent = _agent(tmp_path)
    base = agent_service_fingerprint(agent, "sha256:agent", "sha256:mcp")
    assert base != agent_service_fingerprint(agent, "sha256:agent", "sha256:rebuilt")
    for changes in (
        {"image": "other-mcp"},
        {"bundle_path": "/other-bundle"},
        {"command": ("bin/other",)},
        {"tools": ("read", "grep")},
    ):
        changed = replace(agent, mcp=replace(agent.mcp, **changes))
        assert base != agent_service_fingerprint(changed, "sha256:agent", "sha256:mcp")
