"""Validate stable identities, provenance, paper categories, and development isolation in the flat formal suite."""
from collections import Counter
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[3]
CATEGORIES = {
    "local_file_analysis": 12, "information_retrieval": 10, "calculation_tool_use": 8,
    "office_productivity": 8, "multimedia_processing": 4, "scientific_engineering_computing": 4,
    "system_software_operations": 2, "complex_terminal_problem_solving": 12,
}


def test_formal_catalog_matches_panel_and_paper():
    panel = ROOT / "benchmarks/panel-60.yaml"
    rows = yaml.safe_load(panel.read_text())["tasks"]
    paths = {(panel.parent / row["path"]).resolve() for row in rows}
    assert paths == set((ROOT / "tasks/agtasks").glob("*/task.yaml"))
    categories, sources, resources = Counter(), Counter(), Counter()
    ids = set()
    for row in rows:
        task = (panel.parent / row["path"]).resolve()
        declaration = yaml.safe_load(task.read_text())
        meta = yaml.safe_load(task.with_name("metadata.yaml").read_text())
        assert meta["schema_version"] == 1
        assert meta["id"] == declaration["id"] == task.parent.name
        assert meta["id"] not in ids
        ids.add(meta["id"])
        assert meta["source"]["benchmark"] == row["source"]
        assert meta["source"]["task_id"] == row["id"]
        assert meta["selection_class"] == row["class"]
        assert (task.parent / meta["source"]["provenance"]).is_file()
        if row["source"] == "terminal_bench_2":
            assert meta["category"] == "complex_terminal_problem_solving"
            assert meta["resource_profile"] == row["class"]
            resources[meta["resource_profile"]] += 1
        else:
            assert meta["resource_profile"] is None
        categories[meta["category"]] += 1
        sources[meta["source"]["benchmark"]] += 1
    assert categories == CATEGORIES
    assert sources == {"gaia": 30, "tua_bench": 18, "terminal_bench_2": 12}
    assert resources == {"cpu_heavy": 3, "io_heavy": 3, "memory_heavy": 3, "mixed_long_horizon": 3}


def test_development_tasks_are_separate_and_keep_ids():
    paths = list((ROOT / "tasks/tests").glob("*/task.yaml"))
    assert {path.parent.name for path in paths} == {
        "read-hello", "read-hello-two-node", "read-hello-two-node-subagents", "tb2-fix-git",
    }
    for path in paths:
        assert yaml.safe_load(path.read_text())["id"] == path.parent.name
