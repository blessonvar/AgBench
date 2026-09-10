"""Validate the private MNIST cache and unchanged upstream CLI Verifier scoring boundary."""

import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import ModuleType

import pytest


REPO = Path(__file__).resolve().parents[4]
TASK = REPO / "tasks/agtasks/tb2-pytorch-model-cli"
PRIVATE = TASK / "tests"


@pytest.fixture
def assets_module():
    """Load the actual standard-library preflight without replacing filesystem or hash checks."""
    spec = importlib.util.spec_from_file_location("mnist_assets", PRIVATE / "mnist_assets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def assets(tmp_path):
    """Copy the original test split so corruption tests cannot modify the formal cache."""
    return Path(shutil.copytree(PRIVATE / "assets", tmp_path / "assets"))


def test_official_test_split_hashes_and_provenance(assets_module):
    evidence = assets_module.validate_assets()
    assert len(evidence["files"]) == 2
    assert sum(item["size"] for item in evidence["files"]) == 7850024
    manifest = json.loads((PRIVATE / "assets/manifest.json").read_text())
    assert manifest["torchvision_version"] == "0.22.1"
    expected = {
        "t10k-images-idx3-ubyte": ("9fb629c4189551a2d022fa330f9573f3", "0fa7898d509279e482958e8ce81c8e77db3f2f8254e26661ceb7762c4d494ce7"),
        "t10k-labels-idx1-ubyte": ("ec29112dd5afa0611ce80d1b7f02629c", "ff7bcfd416de33731a308c3f266cc351222c34898ecbeaf847f06e48f7ec33f2"),
    }
    for item in manifest["files"]:
        name = Path(item["path"]).name
        md5, sha = expected[name]
        assert item["source"]["url"] == "https://ossci-datasets.s3.amazonaws.com/mnist/" + name + ".gz"
        assert item["source"]["md5"] == md5 and item["sha256"] == sha
        assert len(item["source"]["sha256"]) == 64 and item["source"]["size"] > 0
    assert not list((PRIVATE / "assets").rglob("train-*"))


@pytest.mark.parametrize("mutation", ["missing", "corrupt", "oversized", "symlink"])
def test_bad_cache_fails_closed(assets_module, assets, mutation):
    path = assets / "MNIST/raw/t10k-labels-idx1-ubyte"
    if mutation == "missing":
        path.unlink()
    elif mutation == "corrupt":
        payload = bytearray(path.read_bytes())
        payload[-1] ^= 1
        path.write_bytes(payload)
    elif mutation == "oversized":
        with path.open("ab") as stream:
            stream.write(b"extra")
    else:
        path.unlink()
        path.symlink_to(PRIVATE / "assets/MNIST/raw/t10k-labels-idx1-ubyte")
    with pytest.raises((ValueError, OSError)):
        assets_module.validate_assets(assets)


def test_symlink_directory_rejected(assets_module, assets):
    directory = assets / "MNIST/raw"
    shutil.rmtree(directory)
    directory.symlink_to(PRIVATE / "assets/MNIST/raw", target_is_directory=True)
    with pytest.raises(ValueError, match="directory"):
        assets_module.validate_assets(assets)


@pytest.mark.parametrize("mutation", ["empty", "traversal", "split", "shape"])
def test_manifest_cannot_weaken_cache_checks(assets_module, assets, mutation):
    path = assets / "manifest.json"
    manifest = json.loads(path.read_text())
    if mutation == "empty":
        manifest["files"] = []
    elif mutation == "traversal":
        manifest["files"][0]["path"] = "../outside"
    elif mutation == "split":
        manifest["split"] = "train"
    else:
        manifest["files"][0]["idx_header"][1] = 50
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        assets_module.validate_assets(assets)


def test_idx_header_is_checked_even_with_matching_mutated_hash(assets_module, assets):
    manifest_path = assets / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    item = manifest["files"][0]
    path = assets / item["path"]
    payload = bytearray(path.read_bytes())
    payload[3] ^= 1
    path.write_bytes(payload)
    item["sha256"] = hashlib.sha256(payload).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="integrity"):
        assets_module.validate_assets(assets)


def test_private_loader_keeps_original_data_path_and_forbids_download(assets_module, monkeypatch):
    class OriginalMNIST:
        resources = [("train-images.gz", "a"), ("train-labels.gz", "b"),
                     ("t10k-images.gz", "c"), ("t10k-labels.gz", "d")]

        def __init__(self, **kwargs):
            self.root = kwargs["root"]
            self.received = kwargs

        def __getitem__(self, index):
            return index

        def _load_data(self):
            return "unchanged"

    torchvision = ModuleType("torchvision")
    datasets = ModuleType("torchvision.datasets")
    datasets.MNIST = OriginalMNIST
    monkeypatch.setitem(sys.modules, "torchvision", torchvision)
    monkeypatch.setitem(sys.modules, "torchvision.datasets", datasets)
    monkeypatch.setitem(sys.modules, "mnist_assets", assets_module)
    spec = importlib.util.spec_from_file_location("private_mnist", PRIVATE / "private_mnist.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    transform = object()
    dataset = module.PrivateMNIST(PRIVATE / "assets", transform=transform)
    assert dataset.received == {"root": PRIVATE / "assets", "train": False,
                                "download": False, "transform": transform}
    assert dataset.raw_folder == str(PRIVATE / "assets/MNIST/raw")
    assert module.PrivateMNIST.resources == (("t10k-images.gz", "c"), ("t10k-labels.gz", "d"))
    assert module.PrivateMNIST._load_data is OriginalMNIST._load_data
    assert module.PrivateMNIST.__getitem__ is OriginalMNIST.__getitem__
    for kwargs in ({"train": True}, {"download": True}):
        with pytest.raises(ValueError):
            module.PrivateMNIST(PRIVATE / "assets", **kwargs)


def test_scoring_ast_only_changes_private_dataset_access():
    original_bytes = (PRIVATE / "upstream_test_outputs.py").read_bytes()
    assert hashlib.sha256(original_bytes).hexdigest() == "370702c57a4e0c85f70ee37a5c357ae3a5df8480a275bb6263b0376f2f6c093b"
    original = ast.parse(original_bytes)
    current = ast.parse((PRIVATE / "test_outputs.py").read_text())

    class NormalizeCache(ast.NodeTransformer):
        calls = 0

        def visit_ImportFrom(self, node):
            if node.module == "private_mnist":
                assert [(name.name, name.asname) for name in node.names] == [("PrivateMNIST", None)]
                return None
            if node.module == "torchvision":
                assert [name.name for name in node.names] == ["transforms"]
                node.names.insert(0, ast.alias(name="datasets"))
            return node

        def visit_Call(self, node):
            if isinstance(node.func, ast.Name) and node.func.id == "PrivateMNIST":
                self.calls += 1
                assert not node.args
                keywords = {key.arg: key for key in node.keywords}
                assert set(keywords) == {"root", "train", "download", "transform"}
                expected_path = ast.parse('Path(__file__).with_name("assets")', mode="eval").body
                assert ast.dump(keywords["root"].value) == ast.dump(expected_path)
                assert keywords["download"].value.value is False
                assert keywords["train"].value.value is False
                keywords["root"].value = ast.Constant(value="./data")
                keywords["download"].value = ast.Constant(value=True)
                node.func = ast.Attribute(value=ast.Name(id="datasets", ctx=ast.Load()),
                                          attr="MNIST", ctx=ast.Load())
            return self.generic_visit(node)

    normalize = NormalizeCache()
    normalized = normalize.visit(current)
    assert normalize.calls == 1
    assert ast.dump(normalized) == ast.dump(original)


@pytest.mark.parametrize("valid", [False, True])
def test_shell_preflight_gates_pytest_and_clears_stale_reward(tmp_path, assets, valid):
    shutil.copy2(PRIVATE / "mnist_assets.py", tmp_path / "mnist_assets.py")
    if not valid:
        (assets / "MNIST/raw/t10k-labels-idx1-ubyte").unlink()
    logs = tmp_path / "logs"
    logs.mkdir()
    reward = logs / "reward.txt"
    reward.write_text("1\n")
    marker = tmp_path / "pytest-started"
    fake_pytest = tmp_path / "fake-pytest"
    fake_pytest.write_text(f'#!/bin/sh\ntouch "{marker}"\nexit 0\n')
    fake_pytest.chmod(0o755)
    script = (PRIVATE / "test.sh").read_text().replace("/opt/effbench/verifier/bin/python", sys.executable)
    script = script.replace("/opt/effbench/verifier/bin/pytest", str(fake_pytest))
    script = script.replace("/tests/mnist_assets.py", str(tmp_path / "mnist_assets.py"))
    script = script.replace("/logs/verifier", str(logs))
    result = subprocess.run(["bash", "-c", script], cwd=tmp_path, capture_output=True, text=True)
    if valid:
        assert result.returncode == 0 and marker.exists()
        assert reward.read_text().strip() == "1"
    else:
        assert result.returncode == 2 and not marker.exists() and not reward.exists()
        assert "Verifier asset preflight failed" in result.stderr


def test_private_assets_are_not_in_agent_build_context():
    assert "context: environment" in (TASK / "task.yaml").read_text()
    dockerfile = (TASK / "environment/Dockerfile.agbench").read_text()
    assert "tests/assets" not in dockerfile and "private_mnist" not in dockerfile
    assert "MNIST(root='/app/data', train=False, download=True)" in dockerfile


def test_ready_manifest_requires_matching_offline_validation_evidence(source_bytes):
    """Reject readiness claims based on old revisions or incomplete regression evidence."""
    manifest = json.loads((TASK / "import-manifest.json").read_text())
    assert manifest["status"] == "ready" and manifest["blockers"] == []
    assert manifest["oracle_validation_passes"] == 3
    revision = manifest["local_revision"]
    assert revision["id"] == "private-mnist-test-v1"
    validation = revision["validation"]
    evidence_path = "evidence/verifier-cache-20260909/task-result.json"
    assert validation["evidence"] == evidence_path
    evidence = json.loads((TASK / evidence_path).read_text())
    assert evidence["status"] == "passed" and evidence["revision"] == revision["id"]
    assert evidence["task_id"] == manifest["task_id"] == "pytorch-model-cli"
    assert evidence["oracle_validation_passes"] == 3
    assert validation["msi_reference_verifier"] == "passed"
    assert validation["image_id"] == evidence["image_id"]
    assert evidence["image_id"] == "sha256:bb00d670e4713169c76863ec2ea45b7b8fcaf951db533000a97d48b2ecafa418"
    assert evidence["image_tag"] == "effbench/tb2-pytorch-model-cli:dev"
    assert evidence["image_unchanged"] is True
    assert evidence["raw_evidence"]["local_raw_copy"] is False
    assert evidence["raw_evidence"]["host"] == "msi"
    assert len(evidence["raw_evidence"]["summary_sha256"]) == 64

    expected_sources = {"instruction.md", "task.yaml", "environment/Dockerfile.effbench"}
    for directory in (TASK / "tests", TASK / "solution"):
        expected_sources.update(str(path.relative_to(TASK)) for path in directory.rglob("*")
                                if path.is_file() and "__pycache__" not in path.parts)
    assert set(evidence["source_sha256"]) == expected_sources
    for relative, digest in evidence["source_sha256"].items():
        assert hashlib.sha256(source_bytes(TASK, relative)).hexdigest() == digest
    for relative, digest in manifest["generated_files"].items():
        assert hashlib.sha256(source_bytes(TASK, relative)).hexdigest() == digest

    cases = {case["case"]: case for case in evidence["cases"]}
    assert len(cases) == len(evidence["cases"]) == 6
    assert set(cases) == {"round-1", "round-2", "round-3", "incorrect-output",
                          "missing-cache", "corrupt-cache"}
    assert len({case["container_id"] for case in cases.values()}) == 6
    for case in cases.values():
        assert case["status"] == "passed" and case["container_removed"] is True
    for name in ("round-1", "round-2", "round-3"):
        case = cases[name]
        assert case["reward"] == 1 and case["verifier_networks"] == []
        assert case["reference_tests_absent"] is True
        assert case["tests_passed"] == 6 and case["tests_failed"] == 0
        assert case["loader_equivalence_samples"] == 10000
    incorrect = cases["incorrect-output"]
    assert incorrect["reward"] == 0 and incorrect["classification"] == "task_failure"
    assert incorrect["tests_passed"] == 0 and incorrect["tests_failed"] == 6
    for name in ("missing-cache", "corrupt-cache"):
        case = cases[name]
        assert case["reward"] is None and case["verifier_exit_code"] == 2
        assert case["classification"] == "infrastructure_failure"
    for name in ("incorrect-output", "missing-cache", "corrupt-cache"):
        assert cases[name]["verifier_networks"] == ["none"]
