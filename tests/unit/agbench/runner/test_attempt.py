"""Validate single-attempt orchestration, artifacts, and cleanup boundaries."""

import asyncio
from contextlib import nullcontext
import json
from pathlib import Path

import pytest

from agbench_runner.agent import (
    AgentMcp,
    AgentConfig,
    AgentRuntime,
)
from agbench_runner.agent_container import RunningAgentContainer
from agbench_runner.agent_service import RunningAgentService
from agbench_runner.attempt import AttemptError, run_attempt
from agbench_runner.mcp_bundle import PreparedMcpBundle
from agbench_runner.docker import (
    ContainerStateSnapshot,
    RunningContainer,
)
from agbench_runner.pi_rpc import (
    DEFAULT_RUN_TIMEOUT,
    PiPromptResult,
    PiRpcError,
)
from agbench_runner.verifier import VerifierResult
from agbench_runner.workload import (
    BuildConfig,
    EnvironmentNode,
    VerifierConfig,
    Workload,
)


def _inputs(
    tmp_path: Path,
) -> tuple[Workload, AgentConfig, Path]:
    workload_root = tmp_path / "workload"
    environment_root = workload_root / "environment"
    environment_root.mkdir(parents=True)
    dockerfile = environment_root / "Dockerfile"
    dockerfile.write_text(
        "FROM scratch\n",
        encoding="utf-8",
    )
    instruction = workload_root / "instruction.md"
    instruction.write_text(
        "Read hello.md.\n",
        encoding="utf-8",
    )

    agent_root = tmp_path / "agent"
    agent_root.mkdir()
    executable = agent_root / "pi"
    executable.write_text(
        "fixture\n",
        encoding="utf-8",
    )
    benchmark_extension = tmp_path / "benchmark.ts"
    benchmark_extension.write_text(
        "export default {};\n",
        encoding="utf-8",
    )

    workload = Workload(
        id="read-hello",
        root=workload_root,
        instruction_path=instruction,
        environments=(
            EnvironmentNode(
                id="workspace",
                description="Contains hello.md.",
                build=BuildConfig(
                    context=environment_root,
                    dockerfile=dockerfile,
                ),
                image="agbench/read-hello:dev",
                network="none",
                workspace="/workspace",
            ),
        ),
        verifier=VerifierConfig(
            node="workspace",
        ),
    )
    agent = AgentConfig(
        mcp=AgentMcp(image="fixture/mcp:dev", bundle_path="/opt/agbench/mcp", command=("bin/serve",), tools=("read",)),
        id="pi-native",
        root=agent_root,
        runtime=AgentRuntime(
            image="agbench/pi-native:dev",
            working_directory="/opt/agbench/agents/pi-native",
            command=("node_modules/.bin/pi",),
            extensions=(),
            environment=(
                (
                    "PI_SUBAGENT_MODEL",
                    "provider/child-model",
                ),
            ),
        ),
        model="provider/declared-model",
    )
    return workload, agent, benchmark_extension


def _events(path: Path) -> list[dict[str, object]]:
    return [
        json.loads(line)["event"]
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines()
    ]


def _install_fake_gateway(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[str],
) -> None:
    monkeypatch.setattr(
        "agbench_runner.attempt.prepare_mcp_bundle",
        lambda mcp, cache: PreparedMcpBundle(mcp, "sha256:" + "a" * 64, cache),
    )

    class FakeGateway:
        token = "fixture-capability"

        def __init__(self, socket_path: Path, routes: object) -> None:
            assert socket_path.name == "mcp-gateway.sock"
            assert routes

        async def __aenter__(self) -> "FakeGateway":
            calls.append("gateway-start")
            return self

        async def __aexit__(self, *args: object) -> None:
            calls.append("gateway-stop")

    monkeypatch.setattr(
        "agbench_runner.attempt.McpGateway",
        FakeGateway,
    )


def test_runs_complete_attempt_and_writes_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workload, agent, benchmark_extension = _inputs(
        tmp_path
    )
    calls: list[str] = []
    container = RunningContainer(
        node_id="workspace",
        name="agbench-attempt-01-workspace",
        container_id="container-01",
    )

    monkeypatch.setattr(
        "agbench_runner.attempt.build_environment_images",
        lambda value: calls.append("build"),
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.start_environment_containers",
        lambda value, attempt_id, **kwargs: (
            calls.append("start") or (container,)
        ),
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.stop_environment_containers",
        lambda value: calls.append("stop"),
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.inspect_container_state",
        lambda value: (
            calls.append("state")
            or (ContainerStateSnapshot("workspace", 4096),)
        ),
    )
    _install_fake_gateway(monkeypatch, calls)
    agent_container = RunningAgentContainer(
        name="agbench-attempt-01-agent",
        container_id="agent-container-01",
        attach_command=("docker", "start", "-ai", "agent"),
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.create_agent_container",
        lambda **kwargs: (
            calls.append("agent-create") or agent_container
        ),
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.remove_agent_container",
        lambda value: calls.append("agent-remove"),
    )

    class FakePiRpcProcess:
        def __init__(self, **kwargs: object) -> None:
            calls.append("pi-init")
            assert kwargs["command"] == agent_container.attach_command
            assert kwargs["multiplexed_stderr"] is True
            assert kwargs["startup_deadline_path"].name == "pi-startup.json"

        async def __aenter__(self) -> "FakePiRpcProcess":
            calls.append("pi-start")
            return self

        async def __aexit__(self, *args: object) -> None:
            calls.append("pi-stop")

        async def run_prompt(
            self,
            **kwargs: object,
        ) -> PiPromptResult:
            calls.append("prompt")
            assert kwargs["message"] == "Read hello.md.\n"
            assert kwargs["timeout"] == DEFAULT_RUN_TIMEOUT
            return PiPromptResult(
                request_id="benchmark-prompt",
                response={"type": "response"},
                settled_event={"type": "agent_settled"},
                final_message=None,
                final_text="hello tunmo\n",
            )

    monkeypatch.setattr(
        "agbench_runner.attempt.PiRpcProcess",
        FakePiRpcProcess,
    )

    def fake_verifier(**kwargs: object) -> VerifierResult:
        calls.append("verify")
        assert kwargs["containers"] == (container,)
        attempt_path = Path(kwargs["attempt_directory"])
        final_path = attempt_path / "final-response.txt"
        final_path.write_text(
            str(kwargs["final_text"]),
            encoding="utf-8",
        )
        verifier_path = attempt_path / "verifier"
        verifier_path.mkdir()
        reward_path = verifier_path / "reward.txt"
        stdout_path = verifier_path / "stdout.log"
        stderr_path = verifier_path / "stderr.log"
        reward_path.write_text("1\n", encoding="utf-8")
        stdout_path.write_text("", encoding="utf-8")
        stderr_path.write_text("", encoding="utf-8")
        return VerifierResult(
            reward=1.0,
            exit_code=0,
            final_response_path=final_path,
            reward_path=reward_path,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
        )

    monkeypatch.setattr(
        "agbench_runner.attempt.run_verifier",
        fake_verifier,
    )

    result = asyncio.run(
        run_attempt(
            workload=workload,
            agent=agent,
            attempt_id="attempt-01",
            runs_directory=tmp_path / "runs",
            benchmark_extension=benchmark_extension,
            build=True,
            model="provider/model",
        )
    )

    assert result.status == "completed"
    deployment = json.loads((result.attempt_directory / "mcp-deployment.json").read_text())
    assert deployment["image_id"] == "sha256:" + "a" * 64
    assert deployment["tools"] == ["read"]
    assert result.reward == 1.0
    assert result.final_response == "hello tunmo\n"
    assert calls == [
        "build",
        "start",
        "gateway-start",
        "agent-create",
        "pi-init",
        "pi-start",
        "prompt",
        "pi-stop",
        "agent-remove",
        "gateway-stop",
        "state",
        "verify",
        "stop",
    ]

    attempt_path = result.attempt_directory
    document = json.loads(
        (attempt_path / "attempt.json").read_text(
            encoding="utf-8"
        )
    )
    assert document["status"] == "completed"
    assert document["reward"] == 1.0
    assert document["model"] == "provider/model"
    assert (
        json.loads(
            (attempt_path / "runtime/mcp-nodes.json").read_text(
                encoding="utf-8"
            )
        )["nodes"][0]
        == {
            "id": "workspace",
            "description": "Contains hello.md.",
        }
    )
    assert _events(attempt_path / "events.jsonl")[-1] == {
        "type": "runner.attempt_end",
        "status": "completed",
        "reward": 1.0,
    }
    assert (attempt_path / "metrics.json").is_file()
    state_event = next(
        event
        for event in _events(attempt_path / "events.jsonl")
        if event["type"] == "runner.state_snapshot"
    )
    assert state_event["nodes"] == [
        {"node_id": "workspace", "writable_layer_bytes": 4096}
    ]


def test_stops_environment_and_records_failed_attempt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workload, agent, benchmark_extension = _inputs(
        tmp_path
    )
    stopped: list[tuple[RunningContainer, ...]] = []
    container = RunningContainer(
        node_id="workspace",
        name="agbench-attempt-failed-workspace",
        container_id="container-failed",
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.start_environment_containers",
        lambda value, attempt_id, **kwargs: (container,),
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.stop_environment_containers",
        lambda value: stopped.append(value),
    )
    gateway_calls: list[str] = []
    _install_fake_gateway(monkeypatch, gateway_calls)
    agent_container = RunningAgentContainer(
        name="agbench-attempt-failed-agent",
        container_id="agent-container-failed",
        attach_command=("docker", "start", "-ai", "agent"),
    )
    removed: list[RunningAgentContainer] = []
    monkeypatch.setattr(
        "agbench_runner.attempt.create_agent_container",
        lambda **kwargs: agent_container,
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.remove_agent_container",
        lambda value: removed.append(value),
    )

    class FailingPiRpcProcess:
        def __init__(self, **kwargs: object) -> None:
            pass

        async def __aenter__(
            self,
        ) -> "FailingPiRpcProcess":
            return self

        async def __aexit__(self, *args: object) -> None:
            pass

        async def run_prompt(
            self,
            **kwargs: object,
        ) -> PiPromptResult:
            raise PiRpcError("fixture prompt failure")

    monkeypatch.setattr(
        "agbench_runner.attempt.PiRpcProcess",
        FailingPiRpcProcess,
    )

    with pytest.raises(
        PiRpcError,
        match="fixture prompt failure",
    ):
        asyncio.run(
            run_attempt(
                workload=workload,
                agent=agent,
                attempt_id="attempt-failed",
                runs_directory=tmp_path / "runs",
                benchmark_extension=benchmark_extension,
            )
        )

    assert stopped == [(container,)]
    assert removed == [agent_container]
    assert gateway_calls == ["gateway-start", "gateway-stop"]
    attempt_path = tmp_path / "runs/attempt-failed"
    document = json.loads(
        (attempt_path / "attempt.json").read_text(
            encoding="utf-8"
        )
    )
    assert document["status"] == "failed"
    assert document["reward"] is None
    assert document["failure"] == {
        "type": "PiRpcError",
        "message": "fixture prompt failure",
        "notes": [],
    }
    assert _events(attempt_path / "events.jsonl")[-1][
        "status"
    ] == "failed"


@pytest.mark.parametrize("fail_prompt", [False, True])
def test_runs_attempt_in_existing_agent_service(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fail_prompt: bool,
) -> None:
    workload, agent, benchmark_extension = _inputs(tmp_path)
    calls: list[str] = []
    container = RunningContainer(
        node_id="workspace",
        name="agbench-service-attempt-workspace",
        container_id="workload-container",
    )
    service_root = tmp_path / "service-runtime"
    service_root.mkdir()
    service = RunningAgentService(
        mcp_image_id="sha256:" + "a" * 64,
        name="agbench-agent-service-pi-native",
        container_id="service-container",
        agent_id=agent.id,
        fingerprint="fingerprint",
        runtime_root=service_root,
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.inspect_agent_service",
        lambda value: service,
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.start_environment_containers",
        lambda value, attempt_id, **kwargs: (container,),
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.stop_environment_containers",
        lambda value: calls.append("environment-stop"),
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.inspect_container_state",
        lambda value: (ContainerStateSnapshot("workspace", 1024),),
    )
    _install_fake_gateway(monkeypatch, calls)
    worker_command = ("docker", "exec", "service", "pi")
    monkeypatch.setattr(
        "agbench_runner.attempt.create_agent_service_worker_command",
        lambda **kwargs: worker_command,
    )
    monkeypatch.setattr(
        "agbench_runner.attempt.create_agent_container",
        lambda **kwargs: pytest.fail(
            "service mode must not create an Agent container"
        ),
    )

    class FakePiRpcProcess:
        def __init__(self, **kwargs: object) -> None:
            assert kwargs["command"] == worker_command
            assert kwargs["startup_deadline_path"].parent.parent == service.runtime_root
            kwargs["startup_deadline_path"].write_text("{}")
            calls.append("worker-init")

        async def __aenter__(self) -> "FakePiRpcProcess":
            calls.append("worker-enter")
            return self

        async def __aexit__(self, *args: object) -> None:
            calls.append("worker-exit")

        async def run_prompt(self, **kwargs: object) -> PiPromptResult:
            if fail_prompt:
                raise PiRpcError("fixture prompt failure")
            return PiPromptResult(
                request_id="benchmark-prompt",
                response={"type": "response"},
                settled_event={"type": "agent_settled"},
                final_message=None,
                final_text="hello tunmo\n",
            )

    monkeypatch.setattr(
        "agbench_runner.attempt.PiRpcProcess", FakePiRpcProcess
    )

    def fake_verifier(**kwargs: object) -> VerifierResult:
        calls.append("verify")
        attempt_path = Path(kwargs["attempt_directory"])
        final_path = attempt_path / "final-response.txt"
        final_path.write_text("hello tunmo\n", encoding="utf-8")
        verifier_path = attempt_path / "verifier"
        verifier_path.mkdir()
        paths = [
            verifier_path / "reward.txt",
            verifier_path / "stdout.log",
            verifier_path / "stderr.log",
        ]
        paths[0].write_text("1\n", encoding="utf-8")
        paths[1].write_text("", encoding="utf-8")
        paths[2].write_text("", encoding="utf-8")
        return VerifierResult(
            reward=1.0,
            exit_code=0,
            final_response_path=final_path,
            reward_path=paths[0],
            stdout_path=paths[1],
            stderr_path=paths[2],
        )

    monkeypatch.setattr(
        "agbench_runner.attempt.run_verifier", fake_verifier
    )
    expectation = pytest.raises(PiRpcError, match="fixture prompt failure") if fail_prompt else nullcontext()
    with expectation:
        result = asyncio.run(
            run_attempt(
                workload,
                agent,
                "service-attempt",
                tmp_path / "runs",
                benchmark_extension,
                agent_mode="service",
            )
        )

    if fail_prompt:
        assert not (service_root / "service-attempt").exists()
        assert "verify" not in calls
        failure = json.loads((tmp_path / "runs/service-attempt/attempt.json").read_text())
        assert failure["failure"]["notes"] == []
        return

    assert result.reward == 1.0
    assert not (service_root / "service-attempt").exists()
    assert json.loads(
        (result.attempt_directory / "attempt.json").read_text()
    )["agent_mode"] == "service"
    assert calls == [
        "gateway-start",
        "worker-init",
        "worker-enter",
        "worker-exit",
        "gateway-stop",
        "verify",
        "environment-stop",
    ]


def test_service_mcp_image_must_match_prepared_bundle(tmp_path, monkeypatch):
    workload, agent, extension = _inputs(tmp_path)
    service = RunningAgentService(
        name="service", container_id="id", agent_id=agent.id, fingerprint="fixture",
        runtime_root=tmp_path / "service", mcp_image_id="sha256:" + "b" * 64,
    )
    monkeypatch.setattr("agbench_runner.attempt.inspect_agent_service", lambda _: service)
    started = []
    monkeypatch.setattr("agbench_runner.attempt.start_environment_containers", lambda *args, **kwargs: started.append(True))
    bundle = PreparedMcpBundle(agent.mcp, "sha256:" + "a" * 64, tmp_path / "bundle")
    with pytest.raises(AttemptError, match="MCP image differs"):
        asyncio.run(run_attempt(workload, agent, "mismatched-mcp", tmp_path / "runs", extension,
                                agent_mode="service", prepared_mcp_bundle=bundle))
    assert started == []
