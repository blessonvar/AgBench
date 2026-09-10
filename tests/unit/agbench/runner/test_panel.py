"""Validate that panel builds avoid Agent execution, reject conflicts before building, and reuse Docker cache."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import pytest
from agbench_runner import panel
from agbench_runner.workload import load_workload

ROOT = Path(__file__).resolve().parents[4]


def test_real_panel_dry_run_never_builds(monkeypatch):
    monkeypatch.setattr(panel, "build_environment_images", lambda task: pytest.fail("dry-run must not build"))
    assert panel.build_panel(ROOT, "benchmarks/panel-60.yaml", dry_run=True) >= 60


def test_duplicate_images_build_once_and_conflicts_fail_before_build(monkeypatch):
    task = load_workload(ROOT / "tasks/tests/read-hello/task.yaml")
    tasks = {"first": task, "second": task}
    monkeypatch.setattr(panel, "create_queue", lambda *a, **kw: [SimpleNamespace(task_path=k) for k in tasks])
    monkeypatch.setattr(panel, "load_workload", lambda path: tasks[path.name])
    built = []
    monkeypatch.setattr(panel, "build_environment_images", lambda task: built.extend(n.image for n in task.environments))
    assert panel.build_panel(ROOT, "unused") == 1
    assert len(built) == 1
    node = task.environments[0]
    different = replace(node, build=replace(node.build, dockerfile=Path("/different/Dockerfile")))
    tasks["second"] = replace(task, environments=(different,))
    built.clear()
    with pytest.raises(ValueError, match="conflicting build inputs"):
        panel.build_panel(ROOT, "unused")
    assert not built


def test_build_failure_stops_remaining_tasks(monkeypatch):
    task = load_workload(ROOT / "tasks/tests/read-hello/task.yaml")
    other = replace(task, environments=(replace(task.environments[0], image="fixture/other"),))
    tasks = {"first":task, "second":other}
    monkeypatch.setattr(panel, "create_queue", lambda *a, **kw: [SimpleNamespace(task_path=k) for k in tasks])
    monkeypatch.setattr(panel, "load_workload", lambda path: tasks[path.name])
    calls=[]
    def fail(task):
        calls.append(task)
        raise RuntimeError("build failed")
    monkeypatch.setattr(panel, "build_environment_images", fail)
    with pytest.raises(RuntimeError, match="build failed"):panel.build_panel(ROOT, "unused")
    assert len(calls)==1
