"""Validate pinned private caches, real shell fail-closed behavior, and unchanged scoring, instructions, and references."""

import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[4]
MODULE = ROOT / "tasks/agtasks/tua-010-pivot-product-revenue/tests/verifier_assets.py"
BASELINE = json.loads(Path(__file__).with_name("baseline.json").read_text())
URL = "https://example.org/original.docx"
PREFLIGHT = "\n# \u79c1\u6709\u7f13\u5b58\u5931\u8d25\u5c5e\u4e8e infrastructure error,\u5fc5\u987b\u5728\u65e7 score=0 fallback \u524d\u9000\u51fa.\nrm -f /logs/verifier/reward.txt\npython3 /tests/verifier_assets.py --check\n"


def load(path):
    spec = importlib.util.spec_from_file_location("private_assets_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def cache(tmp_path):
    module = load(MODULE)
    module.ASSET_ROOT = tmp_path / "assets"
    (module.ASSET_ROOT / "files").mkdir(parents=True)
    path = module.ASSET_ROOT / "files/example.docx"
    path.write_bytes(b"original gold bytes")
    record = {"url": URL, "resolved_url": "https://example.org/pinned/original.docx",
              "path": "files/example.docx", "size_bytes": path.stat().st_size,
              "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "role": "gold"}
    (module.ASSET_ROOT / "manifest.json").write_text(json.dumps({"schema_version": 1, "assets": [record]}))
    return module, path, record


def rewrite_manifest(module, record):
    (module.ASSET_ROOT / "manifest.json").write_text(json.dumps({"schema_version": 1, "assets": [record]}))


def test_resolve_and_preflight_do_not_touch_network_or_mutate_files(cache):
    module, path, _ = cache
    before = path.stat()
    assert module.resolve_asset(URL) == path
    assert module.preflight() == {"assets": 1, "bytes": len(b"original gold bytes")}
    assert path.stat().st_mtime_ns == before.st_mtime_ns
    with pytest.raises(module.AssetError, match="not declared"):
        module.resolve_asset("https://example.org/unlisted.docx")


@pytest.mark.parametrize("failure", ["missing", "different_size", "same_size_corruption", "missing_manifest", "bad_json"])
def test_missing_or_corrupt_cache_fails_closed(cache, failure):
    module, path, _ = cache
    if failure == "missing":
        path.unlink()
    elif failure == "different_size":
        path.write_bytes(b"bad")
    elif failure == "same_size_corruption":
        path.write_bytes(b"x" * path.stat().st_size)
    elif failure == "missing_manifest":
        (module.ASSET_ROOT / "manifest.json").unlink()
    else:
        (module.ASSET_ROOT / "manifest.json").write_text("invalid JSON")
    with pytest.raises(module.AssetError):
        module.preflight()


@pytest.mark.parametrize("path", ["/tmp/asset", "../asset", "files/../asset", "files//asset", "./asset", "files\\asset", "files/\x00asset"])
def test_manifest_rejects_escaping_or_ambiguous_path(cache, path):
    module, _, record = cache
    record["path"] = path
    rewrite_manifest(module, record)
    with pytest.raises(module.AssetError):
        module.preflight()


@pytest.mark.parametrize("part", ["root", "directory", "file", "manifest", "fifo"])
def test_rejects_symlinks_and_nonregular_files(cache, tmp_path, part):
    module, path, _ = cache
    if part == "root":
        alias = tmp_path / "alias"
        alias.symlink_to(module.ASSET_ROOT, target_is_directory=True)
        module.ASSET_ROOT = alias
    elif part == "directory":
        original = module.ASSET_ROOT / "files"
        moved = module.ASSET_ROOT / "actual"
        original.rename(moved)
        original.symlink_to(moved, target_is_directory=True)
    elif part == "manifest":
        manifest = module.ASSET_ROOT / "manifest.json"
        actual = module.ASSET_ROOT / "actual.json"
        manifest.rename(actual)
        manifest.symlink_to(actual)
    else:
        path.unlink()
        if part == "fifo":
            os.mkfifo(path)
        else:
            outside = tmp_path / "outside"
            outside.write_bytes(b"original gold bytes")
            path.symlink_to(outside)
    with pytest.raises(module.AssetError):
        module.preflight()


@pytest.mark.parametrize("field,value", [("sha256", "x"), ("size_bytes", True), ("size_bytes", -1), ("url", "file:///tmp/x")])
def test_rejects_invalid_manifest_fields(cache, field, value):
    module, _, record = cache
    record[field] = value
    rewrite_manifest(module, record)
    with pytest.raises(module.AssetError):
        module.preflight()


def test_duplicate_keys_and_urls_are_rejected(cache):
    module, _, record = cache
    manifest = module.ASSET_ROOT / "manifest.json"
    manifest.write_text('{"schema_version":1,"schema_version":1,"assets":[]}')
    with pytest.raises(module.AssetError, match="duplicate"):
        module.preflight()
    manifest.write_text(json.dumps({"schema_version": 1, "assets": [record, record]}))
    with pytest.raises(module.AssetError, match="duplicate"):
        module.preflight()


@pytest.mark.parametrize("task", BASELINE)
@pytest.mark.parametrize("failure", ["missing", "corrupt"])
@pytest.mark.parametrize("stale_reward", [False, True])
def test_actual_test_sh_stops_without_reward_before_scoring(task, failure, stale_reward, cache, tmp_path):
    module, path, _ = cache
    private = tmp_path / "private"
    private.mkdir()
    shutil.copyfile(MODULE, private / "verifier_assets.py")
    shutil.copytree(module.ASSET_ROOT, private / "assets")
    bad = private / "assets/files/example.docx"
    if failure == "missing":
        bad.unlink()
    else:
        bad.write_bytes(b"wrong")
    logs = tmp_path / "logs"
    if stale_reward:
        (logs / "verifier").mkdir(parents=True)
        (logs / "verifier/reward.txt").write_text("1\n")
    script = (ROOT / "tasks/agtasks" / f"tua-{task}" / "tests/test.sh").read_text()
    # Replace only container mount paths and run the actual script; preflight must precede scoring and artifact operations.
    script = script.replace("/tests", str(private)).replace("/logs", str(logs))
    result = subprocess.run(["bash", "-c", script], text=True, capture_output=True, timeout=5)
    assert result.returncode != 0
    assert "Verifier asset preflight failed" in result.stderr
    assert result.stdout == ""
    assert not (logs / "verifier/reward.txt").exists()


class NormalizeFetch(ast.NodeTransformer):
    """Remove only approved retrieval function bodies; the remaining module AST must retain its original digest."""
    def visit_FunctionDef(self, node):
        if node.name in ("fetch_cloud_file", "fetch"):
            node.body = [ast.Pass()]
        return self.generic_visit(node)


@pytest.mark.parametrize("task", BASELINE)
def test_only_retrieval_changed_and_instruction_reference_are_immutable(task):
    root = ROOT / "tasks/agtasks" / f"tua-{task}"
    ast_hash, shell_hash, instruction_hash, reference_hash = BASELINE[task]
    tree = NormalizeFetch().visit(ast.parse((root / "tests/test_outputs.py").read_text()))
    assert hashlib.sha256(ast.dump(tree, include_attributes=False).encode()).hexdigest() == ast_hash
    script = (root / "tests/test.sh").read_text()
    assert script.count(PREFLIGHT) == 1
    script = script.replace(PREFLIGHT, "")
    if task.startswith("049"):
        script = re.sub(r"(?ms)^fetch_reference\(\) \{\n.*?^\}", "fetch_reference() {\n:CACHE_BOUNDARY:\n}", script)
    assert hashlib.sha256(script.encode()).hexdigest() == shell_hash
    assert hashlib.sha256((root / "instruction.md").read_bytes()).hexdigest() == instruction_hash
    assert hashlib.sha256((root / "solution/solve.sh").read_bytes()).hexdigest() == reference_hash
    py_hashes = {"079-fix-mp3-metadata": "da474c8cc5386dfcc7834837e28701d35b2542e371d1bbd616d50e25246da241",
                 "085-webext-happy-scaffold": "6b049da922e0cee6f764c0115b2391f0956a74191a96dcb685aa3785fa3c10c5"}
    if task in py_hashes:
        reference = "solve.upstream.py" if task.startswith("085") else "solve.py"
        assert hashlib.sha256((root / "solution" / reference).read_bytes()).hexdigest() == py_hashes[task]


@pytest.mark.parametrize("task", BASELINE)
def test_prepared_assets_are_private_complete_and_use_same_local_helper(task):
    root = ROOT / "tasks/agtasks" / f"tua-{task}"
    assert (root / "tests/verifier_assets.py").read_bytes() == MODULE.read_bytes()
    helper = load(root / "tests/verifier_assets.py")
    count = 15 if task.startswith("079") else 4 if task.startswith("085") else 2 if task.startswith("117") else 1
    assert helper.preflight()["assets"] == count
    manifest = json.loads((root / "tests/assets/manifest.json").read_text())
    for asset in manifest["assets"]:
        if task == "085-webext-happy-scaffold" and asset["url"].endswith(".bin"):
            assert asset["provenance"]["kind"] == "approved_google_drive_recovery"
            assert asset["resolved_url"].startswith("https://drive.google.com/uc?export=download&id=")
        else:
            assert "/resolve/1e112283c4ecb08d6fed8069bca7de74fa2f12aa/" in asset["resolved_url"]
        assert Path(asset["path"]).suffix
        if "Huang%20An" in asset["url"]:
            assert asset["provenance"]["kind"] == "approved_local_input_repair"
            assert asset["sha256"] == "4648569c179c71171cbf6e504288a05b56b98f541441f8786bfc1ec6e80d9eed"
    declaration = (root / "task.yaml").read_text()
    assert "context: environment" in declaration
    assert not (root / "environment/tests/assets").exists()
    assert "tests/assets" not in (root / "environment/Dockerfile.agbench").read_text()
