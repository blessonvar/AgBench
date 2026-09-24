"""Check that task deployments use architecture-owned tools."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "tasks/agtasks"


def test_task_deployment_does_not_own_agent_tools():
    tasks = list(BASE.glob("*/task.yaml")) + list((ROOT / "tasks/tests").glob("*/task.yaml"))
    assert len(tasks) == 64
    for path in tasks:
        declaration = yaml.safe_load(path.read_text())
        assert declaration["schema_version"] == 2
        assert "tools" not in declaration
        assert not (path.parent / "mcp").exists()
        assert not (path.parent / "environment/.effbench-mcp").exists()
        for node in declaration["environments"].values():
            assert "mcp" not in node
            assert node["workspace"].startswith("/")
            build = node["build"]
            dockerfile = (path.parent / build["context"] / build["dockerfile"]).read_text()
            assert "workload-mcp" not in dockerfile
            assert "mcp-build" not in dockerfile
