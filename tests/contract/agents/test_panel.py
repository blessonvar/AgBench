"""Validate published panel/task declaration consistency and custom panels without hardcoded sources."""
from pathlib import Path
import yaml
import pytest
from agbench_runner.experiment import create_queue, ExperimentError

ROOT = Path(__file__).resolve().parents[3]


def test_release_panel_is_complete():
    queue = create_queue(ROOT / "benchmarks/panel-60.yaml", ROOT, seed=42)
    assert len(queue) == 60
    assert len({row.task_path for row in queue}) == 60
    assert all(row.task_path.startswith("tasks/") for row in queue)


def test_custom_source_and_duplicate_rejection(tmp_path):
    panel = tmp_path / "custom.yaml"
    item = {"source": "custom", "id": "hello", "class": "smoke",
            "path": str(ROOT / "tasks/tests/read-hello/task.yaml")}
    panel.write_text(yaml.safe_dump({"schema_version": 1, "tasks": [item]}))
    queue = create_queue(panel, ROOT, seed=42)
    assert queue[0].source == "custom"
    panel.write_text(yaml.safe_dump({"schema_version": 1, "tasks": [item, item]}))
    with pytest.raises(ExperimentError, match="duplicate task path"):
        create_queue(panel, ROOT, seed=42)
