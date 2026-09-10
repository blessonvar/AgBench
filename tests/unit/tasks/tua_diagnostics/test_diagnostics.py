"""Validate that TUA private Verifier diagnostics preserve the original scoring boundary."""
import ast
import functools
import hashlib
import importlib.util
import json
import logging
import os
from pathlib import Path
import shutil
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[4]
TASKS = ("010-pivot-product-revenue", "026-sales-cogs-column-chart",
         "061-insert-features-table", "085-webext-happy-scaffold")
ORIGINAL_AST = {
    TASKS[0]: ("compare_table", "0238fe1c77f30b9fc386860753628d545ecded43fd2287273ccffff3ea365333"),
    TASKS[1]: ("compare_table", "ec48f27342433b8dfe60aaf64b834a70f591ca3bf561ceb645c5533ae69186f8"),
    TASKS[2]: ("compare_pptx_files", "05d3fbc147c9b935c4a05f49234f652647da3d56272d10f089c7243d1c5229dc"),
    TASKS[3]: ("evaluate_current_state", "33cc41552579a7e8db5c826918a23747dd19be74a37ad8426e30cfda5e999073"),
}
# Digests come from original function ASTs captured before changes, not from current code.
IMMUTABLE = {
    TASKS[0]: ("73d9abb7a21eb2d8b1f5f70b0301d0c37c8538efcda13f9d6c3de22c039dbd73", "7535e7a5c6e36c9118ef4d419bb4097ddf73777eb2d44f8fcd965bb957fd4f24"),
    TASKS[1]: ("898fe1cc1d874a765a197be6dab8d207036eabe0d11cb11b77d02450a27ed960", "5fa8430148620f14bc497a2edbbd2a785bee310f681ea3b1a23b2852065da0bf"),
    TASKS[2]: ("7d81fdf35642f846959b75fff995b44209815f4beaae8977997f7bb83491a652", "b1b6748d19f72fb70755e196d6ee725af26699d3f94c73d1fcc1df4415988692"),
    TASKS[3]: ("bbf5b7fa2495885be3c522a2ce1fd8181358c5953c9b2ee59e983fa253688616", "a64736f9b45a84017b3b74f6f8c6ad75062178f7ce2afe5d96184106c7586860"),
}
HISTORICAL_EVIDENCE = {
    TASKS[0]: "6c86e2f4b5f6715a56181342bd50b72313a68de749a5d3b312195dbb24b739e4",
    TASKS[1]: "2518712364ca8d81d49b28aa29c001ea89d42630416243a9e25b866995eb05fe",
    TASKS[2]: "f39bfa1c6b98ca3582fdc200e733beb5530ce93adef18bfa74801e925329af14",
    TASKS[3]: "a13a0b2fc43a1f9ff6385500df16d821ee4455d788039757aacab9b51d1af0af",
}


def task_path(task):
    return ROOT / "tasks/agtasks" / f"tua-{task}"


@pytest.fixture(params=TASKS)
def diagnostic(request, tmp_path, monkeypatch):
    path = task_path(request.param) / "tests/diagnostics.py"
    spec = importlib.util.spec_from_file_location("tua_diagnostic_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("EFFBENCH_VERIFIER_LOG_DIR", str(tmp_path / "logs"))
    return module


def records(tmp_path):
    return json.loads((tmp_path / "logs/checks.json").read_text())["checks"]


def functions(task, names, namespace):
    """Extract real functions and use boundary fakes without importing unrelated GUI or audio dependencies."""
    path = task_path(task) / "tests/test_outputs.py"
    tree = ast.parse(path.read_text())
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(nodes) == len(names)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *nodes], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(path), "exec"), namespace)
    return namespace


class RemoveDiagnostics(ast.NodeTransformer):
    """Remove only added diagnostic calls; original conditionals and expressions must have identical ASTs."""
    def visit_FunctionDef(self, node):
        node.decorator_list = [d for d in node.decorator_list if not
                               (isinstance(d, ast.Attribute) and isinstance(d.value, ast.Name) and d.value.id == "diagnostics")]
        return self.generic_visit(node)

    def visit_Expr(self, node):
        call = node.value
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and call.func.value.id == "diagnostics":
            return None
        return self.generic_visit(node)

    def visit_Return(self, node):
        call = node.value
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and call.func.value.id == "diagnostics" and call.func.attr == "failure":
            node.value = ast.Constant(value=0)
        return self.generic_visit(node)


@pytest.mark.parametrize("task", TASKS)
def test_original_scoring_ast_is_unchanged(task):
    name, digest = ORIGINAL_AST[task]
    tree = ast.parse((task_path(task) / "tests/test_outputs.py").read_text())
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    normalized = RemoveDiagnostics().visit(function)
    assert hashlib.sha256(ast.dump(normalized, include_attributes=False).encode()).hexdigest() == digest


@pytest.mark.parametrize("task", TASKS)
def test_instruction_reference_and_manifest_boundary(task, source_bytes):
    for relative, digest in zip(("instruction.md", "solution/solve.sh"), IMMUTABLE[task]):
        assert hashlib.sha256(source_bytes(task_path(task), relative)).hexdigest() == digest
    if task == TASKS[3]:
        original = task_path(task) / "solution/solve.upstream.py"
        assert hashlib.sha256(original.read_bytes()).hexdigest() == "6b049da922e0cee6f764c0115b2391f0956a74191a96dcb685aa3785fa3c10c5"
        trees = [ast.parse(path.read_text()) for path in (original, task_path(task) / "solution/solve.py")]
        for tree in trees:
            fetch = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "fetch")
            fetch.body = [ast.Pass()]
        assert ast.dump(trees[0], include_attributes=False) == ast.dump(trees[1], include_attributes=False)
    manifest = json.loads((task_path(task) / "import-manifest.json").read_text())
    for relative, digest in manifest["local_adaptations"]["verifier_diagnostics"]["files_sha256"].items():
        assert hashlib.sha256(source_bytes(task_path(task), relative)).hexdigest() == digest
    assert manifest["reference_validation_kind"] == "gold_acceptance"
    historical = manifest["pre_offline_verifier_validation"]
    assert historical["status"] == "ready"
    assert historical["oracle_validation_passes"] == 3
    validation = historical["local_revision_validation"]
    assert validation["container_e2e"] == "reference_verifier_passed"
    assert validation["reference_acceptance"] == "current_revision_3_fresh_containers"
    assert validation["agent_e2e"] == "not_run"
    assert validation["verifier_network"] == "upstream_live_huggingface"
    current = manifest["local_revision_validation"]
    if manifest["status"] == "staged":
        assert manifest["oracle_validation_passes"] == 0
        assert current["offline_reference_verifier"] == "not_run"
    else:
        assert manifest["status"] == "ready"
        assert manifest["oracle_validation_passes"] == 3
        evidence = json.loads((task_path(task) / current["evidence"]).read_text())
        assert evidence["passed"] is True
        assert evidence["verifier_network"] == "offline"
        assert evidence["image_id"] == current["image_id"]
        assert evidence["reference_validation_kind"] == "gold_acceptance"
        assert evidence["reference_rewards"] == [1, 1, 1]
        assert evidence["baseline_reward"] == 0
        assert all(case["passed"] and case["cleaned_up"] for case in evidence["cases"])
        for relative, digest in evidence["source_sha256"].items():
            assert hashlib.sha256(source_bytes(task_path(task), relative)).hexdigest() == digest


@pytest.mark.parametrize("task", TASKS)
def test_historical_diagnostics_evidence_is_preserved_without_claiming_offline_readiness(task, source_bytes):
    manifest = json.loads((task_path(task) / "import-manifest.json").read_text())
    validation = manifest["pre_offline_verifier_validation"]["local_revision_validation"]
    evidence_path = task_path(task) / validation["evidence"]
    assert hashlib.sha256(evidence_path.read_bytes()).hexdigest() == HISTORICAL_EVIDENCE[task]
    evidence = json.loads(evidence_path.read_text())
    assert evidence["image_id"] == validation["image_id"]
    assert evidence["reference_validation_kind"] == "gold_acceptance"
    assert evidence["score_semantics"] == "unchanged"
    assert evidence["baseline_reward"] == 0
    assert evidence["reference_rewards"] == [1, 1, 1]
    assert evidence["preflight"]["private_tests_absent"] is True
    assert evidence["preflight"]["mcp_server_present"] is True
    assert evidence["verifier_requires_live_huggingface_download"] is True
    assert len({case["container"] for case in evidence["cases"]}) == 4
    for case in evidence["cases"]:
        assert case["passed"] is True
        assert case["cleaned_up"] is True
        assert case["oom_killed"] is False
        assert (evidence_path.parent / (case["case"] + "-checks.json")).is_file()
    for relative, record in evidence["source_hashes"].items():
        # Both retrieval entries changed; retain historical evidence hashes and check new module AST/shell boundaries in tua_verifier_assets.
        if relative in {"tests/test_outputs.py", "tests/test.sh"}:
            continue
        if task == TASKS[3] and relative == "solution/solve.py":
            relative = "solution/solve.upstream.py"
        assert hashlib.sha256(source_bytes(task_path(task), relative)).hexdigest() == record["sha256"]
    if task == TASKS[0]:
        assert evidence["network_retry"]["first_correctly_prepared_batch_rewards"] == [0, 1, 1]
        failure = json.loads((evidence_path.parent / evidence["network_retry"]["checks"]).read_text())
        assert any(check.get("exception_type") == "CalledProcessError" and "exit status 35" in check.get("message", "")
                   for check in failure["checks"])


def test_helper_copies_remain_workload_local_and_identical():
    assert len({(task_path(t) / "tests/diagnostics.py").read_bytes() for t in TASKS}) == 1


def test_first_difference_hashes_and_score_stdout(diagnostic, tmp_path, capsys):
    actual, expected = tmp_path / "actual", tmp_path / "gold"
    actual.write_text("a\nwrong\n")
    expected.write_text("a\nright\n")
    diagnostic.metric("diff_text_file", 0.5, str(actual), str(expected))
    entry = records(tmp_path)[-1]
    assert entry["score"] == 0.5
    assert entry["first_difference"] == {"property": "$[1]", "actual": "wrong", "expected": "right"}
    assert entry["expected"]["sha256"] == hashlib.sha256(expected.read_bytes()).hexdigest()
    assert capsys.readouterr().out == ""


def test_structure_and_json_first_difference(diagnostic, tmp_path):
    diagnostic.comparison("pivot", {"source": {"fields": [2]}}, {"source": {"fields": [1]}}, False)
    assert records(tmp_path)[-1]["first_difference"]["property"] == "$['source']['fields'][0]"
    path = tmp_path / "manifest.json"
    path.write_text('{"name":"wrong"}')
    diagnostic.metric("check_json", 0, str(path), {"expect": [{"key": ["name"], "method": "eq", "ref": "happy-extension"}]})
    assert records(tmp_path)[-1]["first_difference"] == {"property": "name", "actual": "wrong", "expected": "happy-extension"}


def test_unwritable_logging_and_lazy_values_do_not_change_score(diagnostic, tmp_path, monkeypatch, capsys):
    blocker = tmp_path / "blocked"
    blocker.write_text("not a directory")
    monkeypatch.setenv("EFFBENCH_VERIFIER_LOG_DIR", str(blocker / "child"))
    @diagnostic.observed
    def score():
        return 0.375
    assert score() == 0.375
    def broken():
        raise RuntimeError("diagnostic only")
    assert diagnostic.failure("shape", broken, broken) == 0
    diagnostic.preserve(broken)
    assert capsys.readouterr().out == ""


def test_original_exception_is_preserved(diagnostic, tmp_path):
    error = ValueError("original metric error")
    @diagnostic.observed
    def metric():
        raise error
    with pytest.raises(ValueError) as caught:
        metric()
    assert caught.value is error
    assert records(tmp_path)[-1]["exception_type"] == "ValueError"


def test_diagnostic_bounds_and_missing_files(diagnostic, tmp_path, monkeypatch):
    large = tmp_path / "large"
    large.write_bytes(b"123456")
    monkeypatch.setattr(diagnostic, "_LIMIT", 5)
    diagnostic.inputs("large", large, tmp_path / "missing")
    entry = records(tmp_path)[-1]
    assert entry["actual"]["bytes"] == 6
    assert "sha256" not in entry["actual"]
    assert entry["actual"]["hash_skipped"] == "over_64_MiB"
    assert entry["expected"]["exists"] is False
    for index in range(110):
        diagnostic.failure("bounded", "x" * 5000, index)
    assert len(records(tmp_path)) == len(diagnostic._RECORDS) == 100
    assert len(records(tmp_path)[-1]["first_difference"]["actual"]) == 4000


def test_hash_rejects_symlink_fifo_and_detects_growth(diagnostic, tmp_path, monkeypatch):
    regular = tmp_path / "regular"
    regular.write_bytes(b"1234")
    link, fifo = tmp_path / "link", tmp_path / "fifo"
    link.symlink_to(regular)
    os.mkfifo(fifo)
    assert diagnostic._file(link)["rejected"] == "symlink"
    assert diagnostic._file(fifo)["rejected"] == "non_regular"
    assert diagnostic._text(link) is None
    assert diagnostic._text(fifo) is None
    monkeypatch.setattr(diagnostic, "_LIMIT", 5)
    original = os.open
    def append_before_open(path, flags):
        with regular.open("ab") as stream:
            stream.write(b"56789")
        return original(path, flags)
    monkeypatch.setattr(diagnostic.os, "open", append_before_open)
    result = diagnostic._file(regular)
    assert result["truncated"] is True
    assert result["read_bytes"] == 6
    assert result["hash_skipped"] == "read_limit_exceeded"
    assert "sha256" not in result


@pytest.mark.parametrize("task", TASKS)
def test_diagnostics_are_outside_agent_build_context(task):
    import yaml
    declaration = yaml.safe_load((task_path(task) / "task.yaml").read_text())
    context = (task_path(task) / declaration["environments"]["workspace"]["build"]["context"]).resolve()
    assert not (task_path(task) / "tests/diagnostics.py").resolve().is_relative_to(context)


@pytest.mark.parametrize("task,kind", [(TASKS[0], "pivot_table"), (TASKS[1], "chart")])
@pytest.mark.parametrize("matches", [True, False])
def test_real_table_comparator_preserves_equality(diagnostic, tmp_path, task, kind, matches):
    actual, expected = tmp_path / "actual.xlsx", tmp_path / "expected.xlsx"
    actual.write_bytes(b"actual")
    expected.write_bytes(b"gold")
    structures = {str(actual): {"range": [1 if matches else 2]}, str(expected): {"range": [1]}}
    environment = {"diagnostics": diagnostic, "os": os, "functools": functools,
                   "logger": logging.getLogger("test"),
                   "openpyxl": NS(load_workbook=lambda filename: NS(filename=filename, sheetnames=["Sheet2"])),
                   "pd": NS(ExcelFile=lambda _: NS(sheet_names=["Sheet2"])),
                   "_parse_sheet_idx": lambda idx, first, second, **kw: (first if idx.startswith("RN") else second, "Sheet2"),
                   "load_pivot_tables": lambda book, *a, **kw: structures[book.filename],
                   "load_charts": lambda book, *a, **kw: structures[book.filename]}
    metric = functions(task, ["compare_table"], environment)["compare_table"]
    assert metric(str(actual), str(expected), rules=[{"type": kind, "sheet_idx0": "RNSheet2", "sheet_idx1": "ENSheet2"}]) == float(matches)
    entry = next(e for e in records(tmp_path) if e["kind"] == "comparison")
    assert entry["passed"] is matches
    assert (entry["first_difference"] is None) is matches


def presentation(rows=5, columns=2):
    cell = NS(text_frame=NS(paragraphs=[NS(text="", runs=[])]))
    shape = NS(shape_id=7, shape_type=19, left=0, top=0, width=50, height=50,
               table=NS(rows=range(rows), columns=range(columns), cell=lambda r, c: cell))
    slide = NS(background=NS(fill=NS(type=None)), notes_slide=NS(notes_text_frame=NS(text="")), shapes=[shape])
    return NS(slides=[slide])


@pytest.mark.parametrize("change,property", [(None, None), ("slides", "slides.count"), ("notes", "slide.notes"), ("shapes", "slide.shapes.count"), ("table", "table.dimensions")])
def test_real_pptx_comparator_first_failure(diagnostic, tmp_path, change, property):
    actual, expected = presentation(), presentation()
    if change == "slides": actual.slides = []
    if change == "notes": actual.slides[0].notes_slide.notes_text_frame.text = "changed"
    if change == "shapes": actual.slides[0].shapes = []
    if change == "table": actual = presentation(rows=4)
    objects = {"actual": actual, "expected": expected}
    environment = {"diagnostics": diagnostic, "Presentation": objects.__getitem__,
                   "get_all_text_shapes": lambda slide: [], "MSO_SHAPE_TYPE": NS(TABLE=19)}
    metric = functions(TASKS[2], ["compare_pptx_files"], environment)["compare_pptx_files"]
    assert metric("actual", "expected") == int(change is None)
    differences = [e for e in records(tmp_path) if e["kind"] == "comparison"]
    if change:
        assert len(differences) == 1
        assert differences[0]["first_difference"]["property"] == property
        if change == "table":
            assert differences[0]["context"] == {"slide": 1, "shape_id": 7}
    else:
        assert not differences


@pytest.mark.parametrize("scores,expected,count", [([1, .5, 1], 2.5 / 3, 3), ([1, 0, .5], 0, 2), ([1, 1, 1], 1, 3)])
def test_webext_original_aggregation_and_short_circuit(diagnostic, scores, expected, count):
    calls = []
    def getter(name):
        def metric(*args, **kwargs):
            calls.append(name)
            return scores[int(name)]
        return metric
    environment = {"diagnostics": diagnostic,
                   "TASK_SPEC": {"metric_funcs": ["0", "1", "2"], "result": ["a"] * 3, "expected": ["b"] * 3, "metric_conj": "and"},
                   "run_postconfig": lambda: None, "_metric_options": lambda: [{}, {}, {}],
                   "_metric_and_getter": getter, "_get_value": lambda value: value,
                   "_coerce_metric_inputs": lambda name, actual, expected, options: (actual, expected)}
    metric = functions(TASKS[3], ["evaluate_current_state"], environment)["evaluate_current_state"]
    assert metric() == expected
    assert len(calls) == count


def test_webext_metric_exception_keeps_expected_hash(diagnostic, tmp_path):
    actual, expected = tmp_path / "actual", tmp_path / "expected"
    actual.write_text("actual")
    expected.write_text("expected")
    error = ValueError("metric error")
    def broken(*args, **kwargs):
        raise error
    environment = {"diagnostics": diagnostic,
                   "TASK_SPEC": {"metric_funcs": ["test"], "result": [str(actual)], "expected": [str(expected)]},
                   "run_postconfig": lambda: None, "_metric_options": lambda: [{}],
                   "_metric_and_getter": lambda _: broken, "_get_value": lambda value: value,
                   "_coerce_metric_inputs": lambda name, actual, expected, options: (actual, expected)}
    metric = functions(TASKS[3], ["evaluate_current_state"], environment)["evaluate_current_state"]
    with pytest.raises(ValueError) as caught:
        metric()
    assert caught.value is error
    assert records(tmp_path)[-1]["expected"]["sha256"] == hashlib.sha256(expected.read_bytes()).hexdigest()


@pytest.mark.parametrize("fails", [False, True])
def test_webext_finally_preserves_artifacts_and_original_error(diagnostic, tmp_path, capsys, fails):
    source = tmp_path / "manifest.json"
    source.write_text('{"name":"happy-extension"}')
    error = RuntimeError("evaluation failed")
    def evaluate():
        if fails:
            raise error
        return .75
    environment = {"diagnostics": diagnostic, "Path": Path, "shutil": shutil,
                   "TASK_SPEC": {"artifact_paths": [str(source)]},
                   "ARTIFACT_DIR": tmp_path / "artifacts", "localize_path": Path,
                   "ensure_downloads": lambda: None, "evaluate_current_state": evaluate}
    main = functions(TASKS[3], ["main", "persist_artifacts"], environment)["main"]
    if fails:
        with pytest.raises(RuntimeError) as caught:
            main()
        assert caught.value is error
        assert capsys.readouterr().out == ""
    else:
        assert main() == 0
        assert capsys.readouterr().out == "0.75\n"
    assert (tmp_path / "artifacts/manifest.json").read_bytes() == source.read_bytes()
