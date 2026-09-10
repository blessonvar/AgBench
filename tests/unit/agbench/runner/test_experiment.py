"""Validate experiment orchestration with continuous slot replenishment."""

import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from agbench_runner.agent import AgentConfig, AgentMcp, AgentRuntime
from agbench_runner import experiment as module
from agbench_runner.mcp_bundle import PreparedMcpBundle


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


def test_experiment_keeps_slots_filled_and_writes_artifacts(
    tmp_path: Path,
    monkeypatch,
) -> None:
    queue = tuple(
        module.QueueEntry(
            queue_index=index,
            source="fixture",
            workload_id=f"task-{index}",
            workload_class="fixture",
            task_path=f"tasks/task-{index}/task.yaml",
        )
        for index in range(1, 5)
    )
    active = 0
    maximum = 0
    bundle = PreparedMcpBundle(_agent(tmp_path).mcp, "sha256:" + "a" * 64, tmp_path / "mcp")
    monkeypatch.setattr(module, "prepare_mcp_bundle", lambda mcp, cache: bundle)

    class Collector:
        def __init__(self, experiment_id, output, *, interval_ms):
            self.output = output
            self.stopped = asyncio.Event()

        async def run(self):
            (self.output / "experiment.json").write_text(
                json.dumps({"schema_version": 2}), encoding="utf-8"
            )
            await self.stopped.wait()
            (self.output / "resources.jsonl").write_text(
                "{}\n", encoding="utf-8"
            )
            return self.output / "resources.jsonl"

        def stop(self):
            self.stopped.set()

    async def run_attempt(**kwargs):
        nonlocal active, maximum
        assert (kwargs["runs_directory"].parent / "CONFIGURATION.md").is_file()
        assert kwargs["prepared_mcp_bundle"] is bundle
        active += 1
        maximum = max(maximum, active)
        await asyncio.sleep(0.01)
        active -= 1
        return SimpleNamespace(status="completed", reward=1.0)

    monkeypatch.setattr(module, "create_queue", lambda *args, **kwargs: queue)
    monkeypatch.setattr(module, "inspect_agent_service", lambda agent: object())
    monkeypatch.setattr(module, "missing_environment_images", lambda tasks: ())
    monkeypatch.setattr(module, "ResourceCollector", Collector)
    monkeypatch.setattr(module, "load_workload", lambda path: object())
    monkeypatch.setattr(module, "run_attempt", run_attempt)
    (tmp_path / "runtime/pi/mcp-adapter/src").mkdir(parents=True)
    (tmp_path / "runtime/pi/mcp-adapter/src/extension.ts").write_text(
        "", encoding="utf-8"
    )
    output = tmp_path / "results"

    result = asyncio.run(
        module.run_experiment(
            experiment_id="fixture-c2",
            selection_path=tmp_path / "selection.yaml",
            repository_root=tmp_path,
            agent=_agent(tmp_path),
            output_directory=output,
            concurrency=2,
            seed=42,
            agent_timeout=7200,
            verifier_timeout=900,
            interval_ms=100,
        )
    )

    assert maximum == 2
    assert result.task_count == result.success_count == 4
    lines = (output / "schedule.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 4
    assert {json.loads(line)["attempt_id"] for line in lines} == {
        "fixture-c2-001",
        "fixture-c2-002",
        "fixture-c2-003",
        "fixture-c2-004",
    }
    queue_bytes = (output / "queue.json").read_bytes()
    experiment = json.loads((output / "experiment.json").read_text())
    assert experiment["benchmark"]["queue_sha256"] == hashlib.sha256(
        queue_bytes
    ).hexdigest()
    assert experiment["benchmark"]["agent_timeout_seconds"] == 7200
    assert experiment["benchmark"]["startup_timeout_seconds"] == 120
    configuration = (output / "CONFIGURATION.md").read_text()
    assert "| session_concurrency | `2` |" in configuration
    assert "| model | `provider/model` |" in configuration
    assert "| startup_timeout_seconds | `120.0` |" in configuration
    assert experiment["benchmark"]["queue_sha256"] in configuration


def test_rejects_missing_panel_image_before_creating_artifacts(
    tmp_path: Path,
    monkeypatch,
) -> None:
    queue = (
        module.QueueEntry(
            queue_index=1,
            source="fixture",
            workload_id="task-1",
            workload_class="fixture",
            task_path="tasks/task-1/task.yaml",
        ),
    )
    monkeypatch.setattr(module, "create_queue", lambda *args, **kwargs: queue)
    monkeypatch.setattr(module, "inspect_agent_service", lambda agent: object())
    monkeypatch.setattr(module, "load_workload", lambda path: object())
    monkeypatch.setattr(
        module,
        "missing_environment_images",
        lambda tasks: ("agbench/missing:dev",),
    )
    output = tmp_path / "results"

    with pytest.raises(
        module.ExperimentError,
        match="agbench/missing:dev",
    ):
        asyncio.run(
            module.run_experiment(
                experiment_id="fixture-c1",
                selection_path=tmp_path / "selection.yaml",
                repository_root=tmp_path,
                agent=_agent(tmp_path),
                output_directory=output,
                concurrency=1,
                seed=42,
                agent_timeout=7200,
                verifier_timeout=900,
                interval_ms=100,
            )
        )

    assert not output.exists()
