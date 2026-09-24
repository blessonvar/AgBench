"""Validate the distributed task inventory and source provenance without historical run logs."""
import hashlib
import json
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parents[3] / "tasks/agtasks"
GENERATED = {"__pycache__", ".pytest_cache", "node_modules", ".venv"}


def test_release_inventory_matches_all_task_files():
    release = json.loads((BASE / "release-manifest.json").read_text())
    assert release["schema_version"] == 1 and release["suite"] == "agtasks"
    tasks = {p.parent.name for p in BASE.glob("*/task.yaml")}
    assert len(tasks) == 60 and set(release["tasks"]) == tasks
    for task_id, record in release["tasks"].items():
        root = BASE / task_id
        actual = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in root.rglob("*") if p.is_file()
                  and not GENERATED.intersection(p.relative_to(root).parts)}
        assert actual == record["files"], task_id
        assert {"instruction.md", "task.yaml", "metadata.yaml", "import-manifest.json",
                "tests/test.sh", "environment/Dockerfile.agbench"} <= actual.keys()


def test_source_manifests_retain_identity_without_historical_acceptance_claims():
    for path in BASE.glob("*/import-manifest.json"):
        manifest = json.loads(path.read_text())
        metadata = yaml.safe_load(path.with_name("metadata.yaml").read_text())
        assert manifest["schema_version"] == 2
        assert manifest["task_id"] == metadata["source"]["task_id"]
        assert manifest["source"]["repository"]
        source = manifest["source"]
        assert source.get("commit") or source.get("adapter_commit")
        digest = manifest.get("source_tree_sha256", source.get("tree_sha256"))
        assert isinstance(digest, str) and len(digest) == 64
        assert not {"status", "oracle_validation_passes", "deployment", "generated_files",
                    "local_revision_validation", "historical_oracle_validation"}.intersection(manifest)
        assert "evidence/" not in path.read_text()


def test_development_archives_are_excluded():
    assert not list(BASE.glob("*/evidence"))
    assert not (BASE / "aoc-import.json").exists()
    assert not (BASE / "english-text-revision.json").exists()
