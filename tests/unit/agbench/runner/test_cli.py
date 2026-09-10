"""Validate Runner CLI routing for Agent services and execution modes."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from agbench_runner.agent import AgentConfig, AgentMcp, AgentRuntime
from agbench_runner.agent_service import RunningAgentService
from agbench_runner import cli as module
from agbench_runner.pi_rpc import DEFAULT_RUN_TIMEOUT


@pytest.fixture(autouse=True)
def project_directory(tmp_path, monkeypatch):
    """Use isolated projects so CLI tests do not depend on the source checkout working directory."""
    (tmp_path / "agbench.toml").write_text('schema_version = 1\n')
    monkeypatch.chdir(tmp_path)


def _agent(tmp_path: Path) -> AgentConfig:
    return AgentConfig(
        mcp=AgentMcp(image="fixture/mcp:dev", bundle_path="/opt/agbench/mcp", command=("bin/serve",), tools=("read",)),
        id="pi-native",
        root=tmp_path,
        runtime=AgentRuntime(
            image="agbench/pi-native:dev",
            working_directory="/opt/agent",
            command=("pi",),
            extensions=(),
        ),
        model="provider/model",
    )


def test_run_timeout_controls() -> None:
    default = module._parser().parse_args(
        ["run", "task.yaml", "--agent", "agent.yaml"]
    )
    unlimited = module._parser().parse_args(
        [
            "run",
            "task.yaml",
            "--agent",
            "agent.yaml",
            "--no-timeout",
        ]
    )

    assert default.timeout == DEFAULT_RUN_TIMEOUT
    assert unlimited.timeout is None


def test_experiment_timeout_controls() -> None:
    finite = module._parser().parse_args(
        [
            "experiment",
            "run",
            "--experiment-id",
            "c16-local",
            "--agent",
            "agent.yaml",
            "--output-directory",
            "results/c16-local",
            "--concurrency",
            "16",
            "--timeout",
            "7200",
        ]
    )
    unlimited = module._parser().parse_args(
        [
            "experiment",
            "run",
            "--experiment-id",
            "c16-local",
            "--agent",
            "agent.yaml",
            "--output-directory",
            "results/c16-local",
            "--concurrency",
            "16",
            "--no-timeout",
        ]
    )

    assert finite.timeout == 7200
    assert unlimited.timeout is None


def test_reports_running_agent_service(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    agent = _agent(tmp_path)
    service = RunningAgentService(
        mcp_image_id="sha256:" + "a" * 64,
        name="agbench-agent-service-pi-native",
        container_id="container-id",
        agent_id=agent.id,
        fingerprint="fingerprint",
        runtime_root=tmp_path,
    )
    monkeypatch.setattr(module, "load_agent_config", lambda path: agent)
    monkeypatch.setattr(
        module, "inspect_agent_service", lambda value: service
    )

    result = module.main(
        ["agent-service", "status", "--agent", "agent.yaml"]
    )

    assert result == 0
    assert "status: running" in capsys.readouterr().out


def test_routes_run_to_service_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent = _agent(tmp_path)
    captured: dict[str, object] = {}
    monkeypatch.setattr(module, "load_agent_config", lambda path: agent)
    monkeypatch.setattr(
        module,
        "load_workload",
        lambda path: SimpleNamespace(id="fixture"),
    )

    async def run_attempt(**kwargs: object) -> object:
        captured.update(kwargs)
        return SimpleNamespace(
            attempt_id="attempt-01",
            status="completed",
            reward=1.0,
            attempt_directory=tmp_path,
        )

    monkeypatch.setattr(module, "run_attempt", run_attempt)
    result = module.main(
        [
            "run",
            "task.yaml",
            "--agent",
            "agent.yaml",
            "--attempt-id",
            "attempt-01",
            "--agent-mode",
            "service",
        ]
    )

    assert result == 0
    assert captured["agent_mode"] == "service"


def test_runs_resource_collector_without_agent_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    captured: dict[str, object] = {}

    class Collector:
        def __init__(
            self,
            experiment_id: str,
            output_directory: Path,
            *,
            interval_ms: int,
        ) -> None:
            captured.update(
                experiment_id=experiment_id,
                output_directory=output_directory,
                interval_ms=interval_ms,
            )

    async def collect(collector: object) -> Path:
        captured["collector"] = collector
        return tmp_path / "resources.jsonl"

    monkeypatch.setattr(module, "ResourceCollector", Collector)
    monkeypatch.setattr(module, "collect_until_signal", collect)
    result = module.main(
        [
            "resources",
            "collect",
            "--experiment-id",
            "experiment-01",
            "--output-directory",
            str(tmp_path),
            "--interval-ms",
            "250",
        ]
    )

    assert result == 0
    assert captured["experiment_id"] == "experiment-01"
    assert captured["interval_ms"] == 250
    assert "resources.jsonl" in capsys.readouterr().out




def test_project_root_from_nested_directory(tmp_path, monkeypatch):
    nested = tmp_path / "nested"
    nested.mkdir()
    monkeypatch.chdir(nested)
    assert module._repository_root() == tmp_path


def test_explicit_project_root_from_elsewhere(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path.parent)
    assert module._repository_root(tmp_path) == tmp_path


def test_report_is_not_a_public_command():
    with pytest.raises(SystemExit):
        module._parser().parse_args(["report"])


def test_device_option_before_and_after_subcommand():
    for arguments in [["--device-env", "custom.env", "panel", "build"],
                      ["panel", "build", "--device-env", "custom.env"]]:
        assert module._parser().parse_args(arguments).device_env == "custom.env"


def test_panel_build_routes_without_agent_or_model(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(module, "build_panel", lambda *args, **kw: calls.append((args, kw)) or 3)
    assert module.main(["panel", "build", "--dry-run"]) == 0
    assert calls[0][1]["dry_run"] is True


def test_serving_and_agent_loading_observe_same_device_endpoint(tmp_path, monkeypatch):
    import os
    (tmp_path / "custom.env").write_text("LLAMA_PORT=9090\n")
    observed = []
    monkeypatch.setattr(module, "manage_serving", lambda *args: observed.append(os.environ["LOCAL_LLM_BASE_URL"]) or 0)
    assert module.main(["serving", "config", "--backend", "cuda", "--device-env", "custom.env"]) == 0
    def load(path):
        observed.append(os.environ["LOCAL_LLM_BASE_URL"])
        return _agent(tmp_path)
    monkeypatch.setattr(module, "load_agent_config", load)
    monkeypatch.setattr(module, "stop_agent_service", lambda agent: None)
    assert module.main(["agent-service", "stop", "--agent", "agent.yaml", "--device-env", "custom.env"]) == 0
    assert observed == ["http://127.0.0.1:9090/v1"] * 2
