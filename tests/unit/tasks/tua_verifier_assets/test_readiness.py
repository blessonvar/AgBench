"""Check readiness evidence for 11 private-cache task revisions without reusing historical online validation."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[4]
TASKS = tuple(json.loads(Path(__file__).with_name("baseline.json").read_text()))


@pytest.mark.parametrize("task_id", TASKS)
def test_current_cache_readiness_requires_fresh_offline_evidence(task_id, source_bytes):
    task = ROOT / "tasks/agtasks" / f"tua-{task_id}"
    manifest = json.loads((task / "import-manifest.json").read_text())
    revision = manifest["verifier_assets_revision"]
    webext = task_id == "085-webext-happy-scaffold"
    semantics = "js_gold_repaired_comparison_unchanged" if webext else "unchanged"
    assert revision["id"] == ("tua085-js-gold-v1" if webext else "tua-private-verifier-assets-v1")
    assert revision["score_semantics"] == semantics
    assert revision["runtime_network"] == "none"
    validation = manifest["local_revision_validation"]
    if manifest["status"] == "staged":
        assert manifest["oracle_validation_passes"] == 0
        assert revision["validation"] == "pending"
        assert validation["offline_reference_verifier"] == "not_run"
        return

    assert manifest["status"] == "ready"
    assert manifest["oracle_validation_passes"] == 3
    assert revision["validation"] in {"passed", "validated"}
    expected_evidence = ("evidence/js-gold-v1/validation/task-result.json" if webext
                         else "evidence/verifier-cache-20260909/task-result.json")
    assert validation["evidence"] == expected_evidence
    assert validation["offline_reference_verifier"] == "passed"
    evidence = json.loads((task / validation["evidence"]).read_text())
    declaration = yaml.safe_load(source_bytes(task, "task.yaml"))
    assert evidence["task_id"] == task_id
    assert evidence["passed"] is True
    assert evidence["host"] == "msi"
    assert evidence["image_id"] == validation["image_id"]
    assert evidence["image_tag"] == declaration["environments"]["workspace"]["image"]
    assert evidence["score_semantics"] == semantics
    kind = "input_edit_reference_to_verifier" if task_id[:3] in {"079", "110"} else "gold_acceptance"
    assert evidence["reference_validation_kind"] == kind
    assert evidence["verifier_network"] == "offline"
    assert evidence["reference_rewards"] == [1, 1, 1]
    assert evidence["oracle_validation_passes"] == 3
    assert evidence["baseline_reward"] == 0
    if webext:
        assert evidence["reference_network"] == "offline"
        assert evidence["revision"] == "tua085-js-gold-v1"
        assert evidence["source_unchanged"] is True
    cases = {case["case"]: case for case in evidence["cases"]}
    assert set(cases) == {"baseline", "round-1", "round-2", "round-3"}
    assert len({case["container_id"] for case in cases.values()}) == 4
    assert len({case["container"] for case in cases.values()}) == 4
    for name, case in cases.items():
        assert case["passed"] is True
        assert case["cleaned_up"] is True
        assert case["oom_killed"] is False
        assert case["uses_agent_or_llm"] is False
        assert case["private_tests_absent_before_reference"] is True
        assert case["verifier_network"] == "offline"
        assert set(case["verifier_networks"]) <= {"none"}
        if webext:
            assert set(case["reference_networks"]) <= {"none"}
        result = case["verification"]
        assert result["passed"] is True
        assert result["exit_code"] == 0
        assert result["reward"] == (0 if name == "baseline" else 1)
    for negative in ("missing_cache", "corrupt_cache"):
        result = cases["round-1"][negative]
        assert result["kind"] == "infrastructure_rejection"
        assert result["passed"] is True
        assert result["exit_code"] != 0
        assert result["reward"] is None

    if webext:
        for negative in ("background_warning", "popup_warning"):
            result = cases["round-1"][negative]
            assert result["passed"] is True
            assert result["exit_code"] == 0 and result["reward"] == 0
        for restored in ("background_restored", "popup_restored", "cache_restored"):
            result = cases["round-1"][restored]
            assert result["passed"] is True
            assert result["exit_code"] == 0 and result["reward"] == 1
        for relative, digest in evidence["log_sha256"].items():
            assert hashlib.sha256((task / expected_evidence).parent.joinpath(relative).read_bytes()).hexdigest() == digest

    hashes = evidence["source_sha256"]
    required = {"instruction.md", "task.yaml", "tests/test.sh", "tests/test_outputs.py",
                "tests/README.md", "tests/verifier_assets.py", "tests/assets/manifest.json"}
    asset_manifest = json.loads((task / "tests/assets/manifest.json").read_text())
    required.update("tests/assets/" + item["path"] for item in asset_manifest["assets"])
    if webext:
        required.update({"solution/solve.py", "solution/solve.upstream.py", "solution/solve.sh",
                         "solution/verifier_assets.py", "solution/assets/manifest.json"})
        solution_assets = json.loads((task / "solution/assets/manifest.json").read_text())
        required.update("solution/assets/" + item["path"] for item in solution_assets["assets"])
    assert required <= set(hashes)
    for relative, expected in hashes.items():
        assert hashlib.sha256(source_bytes(task, relative)).hexdigest() == expected
