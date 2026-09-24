"""Lock the approved TUA085 JS gold repair, original comparison/reference boundaries, and standalone offline solution."""

import ast
import difflib
import hashlib
import importlib.util
import json
import logging
import operator
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest


ROOT = Path(__file__).resolve().parents[4]
TASK = ROOT / "tasks/agtasks/tua-085-webext-happy-scaffold"
ORIGINAL_REFERENCE = "6b049da922e0cee6f764c0115b2391f0956a74191a96dcb685aa3785fa3c10c5"
HF_PREFIX = "https://huggingface.co/datasets/xlangai/ubuntu_osworld_file_cache/resolve/"
HF_COMMIT = "1e112283c4ecb08d6fed8069bca7de74fa2f12aa"
JS_GOLD = {
    "file_1t5Llhn6seDUXVs-eILu6CjwFEQL9Z5Qm.bin": {
        "sha256": "44422f65906887e4f7f726bf2308afaefddc9c8f46f5044cf584d2f615467871",
        "size_bytes": 77, "output": "background_script.js",
        "warning_sha256": "e02841f6b3699dac2088206cf8c54047134c4c8762bb443b035419930fa34a08",
    },
    "file_14YYnhCfRtHQNk8M4fBPaUQeteoFMGBsA.bin": {
        "sha256": "8d579f0799f3083f291d85dba02399b3458d59085bd2a19aced516becbb62d18",
        "size_bytes": 57, "output": "browserAction/script.js",
        "warning_sha256": "7130d5f9c6157ae9a802da32a85566fecd133acbcac6331581a51ccb11783cc5",
    },
}
UNCHANGED_GOLD = {
    "index.html": ("30012d1ee6048d112d7dbd9660926712387795eb5020c72604d2021c721cb29c", 230),
    "style.css": ("b4257e1e0441b04b45f98193e2f8ca528923f6d45b9f3a22918c38d91704ca90", 29),
}
# Release hashes initialized after original scoring equivalence checks; do not regenerate to hide behavior changes.
UNCHANGED_SCORING = {
    "test_outputs.py": "1af0ab96619d8e38a6a78c98f0a349bbec1b1736dcd9be105ddfe119134c50e6",
    "test.sh": "92aed79eb87eeb094eeb84e3d69d07ad93cc63f19f9fd2cba4b24f2f34903b6f",
    "desktop_env/evaluators/metrics/general.py": "deec83ae38c8789edbd643528ed22b1473f3b7ec7e1e18043ed685186a51e0da",
    "desktop_env/evaluators/metrics/utils.py": "fe03a22fb461aeb90fd2920f5a9aefe36646bff4a369173b79d53f6d79f47960",
}
RUN_ISOLATED = """
import os, runpy, sys
script, canonical = sys.argv[1:]
def guard(event, args):
    if event.startswith('socket.') or event in {'subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn'}:
        raise AssertionError('FORBIDDEN_NETWORK_OR_PROCESS: ' + event)
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        path = os.fsdecode(args[0])
        if any(path == root or path.startswith(root + '/') for root in ('/tests', canonical)):
            raise AssertionError('FORBIDDEN_CANONICAL_OR_PRIVATE_TESTS')
sys.addaudithook(guard)
sys.path.insert(0, os.path.dirname(script))
runpy.run_path(script, run_name='__main__')
"""


def _load(path):
    spec = importlib.util.spec_from_file_location("webext_private_assets", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _task_spec():
    tree = ast.parse((TASK / "tests/test_outputs.py").read_text())
    assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == "TASK_SPEC" for target in node.targets))
    return ast.literal_eval(assignment.value)


def _functions(path, names, namespace):
    """Extract actual functions, isolating unused GUI imports without copying or replacing comparison algorithms."""
    tree = ast.parse(path.read_text())
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in functions} == set(names)
    future = ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)
    module = ast.Module(body=[future, *functions], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(path), "exec"), namespace)
    return namespace


def _evaluate(root, monkeypatch):
    """Check isolated artifacts with original comparisons, getters, and aggregators; this is not Harbor E2E."""
    metrics_root = TASK / "tests/desktop_env/evaluators/metrics"
    metrics = {"difflib": difflib, "json": json, "operator": operator, "os": os,
               "logger": logging.getLogger(__name__)}
    _functions(metrics_root / "utils.py", ["_match_value_to_rule"], metrics)
    _functions(metrics_root / "general.py", ["check_json", "diff_text_file"], metrics)
    helper = _load(TASK / "tests/verifier_assets.py")
    monkeypatch.setitem(sys.modules, "verifier_assets", helper)
    namespace = {
        "TASK_SPEC": _task_spec(), "ROOT_OVERRIDE": str(root), "Path": Path,
        "diagnostics": SimpleNamespace(inputs=lambda *args: None, metric=lambda *args: None),
        "_metric_and_getter": lambda name: metrics[name],
    }
    _functions(TASK / "tests/test_outputs.py", [
        "localize_path", "normalize_bool", "fetch", "get_vm_file", "get_cloud_file", "get_rule",
        "run_postconfig", "_metric_options", "_get_value", "_coerce_metric_inputs", "evaluate_current_state",
    ], namespace)
    return namespace["evaluate_current_state"]()


@pytest.fixture
def moved_solution(tmp_path):
    destination = tmp_path / "moved/solution"
    shutil.copytree(TASK / "solution", destination, ignore=shutil.ignore_patterns("__pycache__"))
    cwd = tmp_path / "unrelated-cwd"
    cwd.mkdir()
    root = tmp_path / "sandbox"
    root.mkdir()
    return destination, cwd, root


def _run(solution):
    destination, cwd, root = solution
    env = os.environ.copy()
    env["TUA_SANITY_ROOT"] = str(root)
    return subprocess.run([sys.executable, "-I", "-c", RUN_ISOLATED, str(destination / "solve.py"), str(TASK)],
                          cwd=cwd, env=env, text=True, capture_output=True, timeout=10)


def test_webext_original_scoring_and_reference_except_fetch_are_exact():
    for relative, digest in UNCHANGED_SCORING.items():
        assert hashlib.sha256((TASK / "tests" / relative).read_bytes()).hexdigest() == digest
    original = (TASK / "solution/solve.upstream.py").read_bytes()
    assert hashlib.sha256(original).hexdigest() == ORIGINAL_REFERENCE
    fetches = [node for node in ast.parse(original).body if isinstance(node, ast.FunctionDef) and node.name == "fetch"]
    assert len(fetches) == 1
    fetch = fetches[0]
    lines = original.splitlines(keepends=True)
    active = (TASK / "solution/solve.py").read_bytes()
    active_fetch = next(node for node in ast.parse(active).body if isinstance(node, ast.FunctionDef) and node.name == "fetch")
    active_lines = active.splitlines(keepends=True)
    restored = (b"".join(active_lines[:active_fetch.body[0].lineno - 1])
                + b"".join(lines[fetch.body[0].lineno - 1:fetch.body[-1].end_lineno])
                + b"".join(active_lines[active_fetch.body[-1].end_lineno:]))
    assert restored == original
    # Allow fetch documentation changes; executable code must only delegate to the exact resolver.
    body = active_fetch.body[1:] if ast.get_docstring(active_fetch) is not None else active_fetch.body
    expected = ast.parse("from verifier_assets import resolve_asset\nreturn resolve_asset(url)")
    assert ast.dump(ast.Module(body=body, type_ignores=[])) == ast.dump(expected)


def test_webext_exact_gold_urls_provenance_and_unreferenced_warning_history():
    manifest = json.loads((TASK / "tests/assets/manifest.json").read_text())
    assert manifest["schema_version"] == 1
    assert manifest["source_commit"] == HF_COMMIT
    assets = manifest["assets"]
    expected_urls = {item["path"] for item in _task_spec()["expected"][1:]}
    assert len(assets) == 4
    assert {item["url"] for item in assets} == expected_urls
    helper = _load(TASK / "tests/verifier_assets.py")
    for item in assets:
        name = item["url"].rsplit("/", 1)[-1]
        assert item["url"].startswith(HF_PREFIX + "main/")
        assert item["role"] == "gold"
        actual = helper.resolve_asset(item["url"]).read_bytes()
        if name in JS_GOLD:
            expected = JS_GOLD[name]
            assert (item["sha256"], item["size_bytes"]) == (expected["sha256"], expected["size_bytes"])
            assert item["provenance"]["kind"] == "approved_google_drive_recovery"
            resolved = urlsplit(item["resolved_url"])
            assert (resolved.scheme, resolved.netloc, resolved.path) == ("https", "drive.google.com", "/uc")
            query = parse_qs(resolved.query)
            assert query == {"id": [name.removeprefix("file_").removesuffix(".bin")], "export": ["download"]}
            assert item["provenance"]["revision"] == "tua085-js-gold-v1"
            assert item["provenance"]["source_url"] == item["resolved_url"]
            assert item["provenance"]["upstream_resolved_url"] == item["url"].replace("/resolve/main/", "/resolve/" + HF_COMMIT + "/")
            assert b"<html" not in actual.lower()
            old_digest = expected["warning_sha256"]
            old = TASK / "tests/assets/files" / (old_digest + ".bin")
            assert hashlib.sha256(old.read_bytes()).hexdigest() == old_digest
            assert old_digest not in {entry["sha256"] for entry in assets}
        else:
            assert (item["sha256"], item["size_bytes"]) == UNCHANGED_GOLD[name]
            assert item["resolved_url"] == item["url"].replace("/resolve/main/", "/resolve/" + HF_COMMIT + "/")
            assert item["provenance"] == {"kind": "pinned_huggingface", "commit": HF_COMMIT}


def test_webext_solution_contains_only_same_four_active_assets_and_local_helper():
    assert (TASK / "solution/verifier_assets.py").read_bytes() == (TASK / "tests/verifier_assets.py").read_bytes()
    manifest = json.loads((TASK / "solution/assets/manifest.json").read_text())
    assert manifest == json.loads((TASK / "tests/assets/manifest.json").read_text())
    actual_files = {str(path.relative_to(TASK / "solution/assets")) for path in (TASK / "solution/assets/files").iterdir()}
    assert actual_files == {item["path"] for item in manifest["assets"]}
    assert _load(TASK / "solution/verifier_assets.py").preflight() == {"assets": 4, "bytes": 393}


def test_moved_solution_runs_without_private_tests_or_network(moved_solution, monkeypatch):
    result = _run(moved_solution)
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert _evaluate(moved_solution[2], monkeypatch) == 1
    assets = json.loads((moved_solution[0] / "assets/manifest.json").read_text())["assets"]
    by_url = {item["url"]: moved_solution[0] / "assets" / item["path"] for item in assets}
    for expected, output in zip(_task_spec()["expected"][1:], _task_spec()["result"][1:]):
        actual = moved_solution[2] / output["path"].removeprefix("/")
        assert actual.read_bytes() == by_url[expected["path"]].read_bytes()


@pytest.mark.parametrize("name", JS_GOLD)
def test_correct_js_passes_but_historical_warning_fails_original_comparison(name, moved_solution, monkeypatch):
    result = _run(moved_solution)
    assert result.returncode == 0, result.stderr
    assert _evaluate(moved_solution[2], monkeypatch) == 1
    expected = JS_GOLD[name]
    target = moved_solution[2] / "app/happy-extension" / expected["output"]
    warning = TASK / "tests/assets/files" / (expected["warning_sha256"] + ".bin")
    shutil.copyfile(warning, target)
    assert _evaluate(moved_solution[2], monkeypatch) == 0


@pytest.mark.parametrize("name", JS_GOLD)
@pytest.mark.parametrize("failure", ["missing", "same_size_corruption"])
def test_moved_solution_missing_or_corrupt_js_fails_without_network(name, failure, moved_solution):
    manifest = json.loads((moved_solution[0] / "assets/manifest.json").read_text())
    entry = next(item for item in manifest["assets"] if item["url"].endswith("/" + name))
    target = moved_solution[0] / "assets" / entry["path"]
    if failure == "missing":
        target.unlink()
    else:
        target.write_bytes(b"x" * entry["size_bytes"])
    result = _run(moved_solution)
    assert result.returncode != 0
    assert "AssetError" in result.stderr
    assert "FORBIDDEN_" not in result.stderr
    assert result.stdout == ""
