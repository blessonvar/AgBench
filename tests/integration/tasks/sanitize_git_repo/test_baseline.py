"""Validate history-independent sanitization with a real temporary Git repository."""

import ast
import builtins
from dataclasses import dataclass
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
from types import ModuleType

import pytest


WORKLOAD_TESTS = (
    Path(__file__).resolve().parents[4]
    / "tasks/agtasks/tb2-sanitize-git-repo/tests"
)
ENTRIES = {
    "README.md": ("100644", b"Keep this document.\n"),
    "clean/data.bin": ("100644", b"\x00\x01\xff"),
    "clean/with spaces.txt": ("100644", b"Keep this file too.\n"),
    "clean/run.sh": ("100755", b"#!/bin/sh\nexit 0\n"),
    "clean/link": ("120000", b"../README.md"),
    "contaminated.txt": ("100644", b"replace this secret\n"),
}
ALLOWED_PATHS = ("contaminated.txt",)


def test_checked_in_baseline_has_pinned_provenance_and_stays_private() -> None:
    baseline = json.loads((WORKLOAD_TESTS / "baseline.json").read_text())
    assert baseline["schema_version"] == 1
    assert baseline["source"] == {
        "commit": "d6987af002b122fef54bc0be402062c76488a4d9",
        "tree": "5b2ae5218a5fbb703e11a7f9e09c6ad33d42f1c0",
    }
    assert len(baseline["files"]) == 538
    environment = WORKLOAD_TESTS.parent / "environment"
    assert not list(environment.rglob("baseline.json"))
    assert not list(environment.rglob("test_outputs.py"))
    manifest = json.loads((WORKLOAD_TESTS.parent / "import-manifest.json").read_text())
    assert manifest["verifier_revision"]["id"] == "host-baseline-v1"
    release = json.loads((WORKLOAD_TESTS.parents[1] / "release-manifest.json").read_text())
    files = release["tasks"][WORKLOAD_TESTS.parent.name]["files"]
    for name in ("baseline.json", "baseline.py", "test_outputs.py", "upstream_test_outputs.py"):
        assert hashlib.sha256((WORKLOAD_TESTS / name).read_bytes()).hexdigest() == (
            files[f"tests/{name}"]
        )


def test_original_secret_assertions_are_preserved_verbatim() -> None:
    original = (WORKLOAD_TESTS / "upstream_test_outputs.py").read_bytes()
    assert hashlib.sha256(original).hexdigest() == (
        "57e4904177acac5807b51f7c32444bde1968ba0445855fa4333d9eb73865b59e"
    )
    before = original.decode()
    after = (WORKLOAD_TESTS / "test_outputs.py").read_text()
    names = {"test_removal_of_secret_information", "test_correct_replacement_of_secret_information"}
    def assertions(source: str) -> dict[str, str]:
        return {
            node.name: ast.get_source_segment(source, node)
            for node in ast.parse(source).body
            if isinstance(node, ast.FunctionDef) and node.name in names
        }
    assert assertions(before).keys() == names
    assert assertions(before) == assertions(after)


@dataclass(frozen=True)
class Repository:
    """Store the fixture repository and its externally persisted baseline."""

    path: Path
    baseline_path: Path
    original_commit: str


@pytest.fixture
def baseline_module(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Load the workload private Verifier helper directly without copying its implementation."""

    monkeypatch.syspath_prepend(str(WORKLOAD_TESTS))
    return importlib.import_module("baseline")


@pytest.fixture
def repository(tmp_path: Path, baseline_module: ModuleType) -> Repository:
    """Create a real Git fixture containing a regular file, executable, and symlink."""

    root = tmp_path / "repository"
    root.mkdir()
    _git(root, "init", "--initial-branch=original")
    _git(root, "config", "user.name", "AgBench Tests")
    _git(root, "config", "user.email", "tests@example.com")
    _git(root, "config", "core.filemode", "true")
    for relative, (mode, content) in ENTRIES.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if mode == "120000":
            path.symlink_to(content.decode())
        else:
            path.write_bytes(content)
            path.chmod(0o755 if mode == "100755" else 0o644)
    _git(root, "add", ".")
    _git(root, "commit", "-m", "baseline fixture")
    commit = _git(root, "rev-parse", "HEAD").stdout.strip()
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text(
        json.dumps(baseline_module.build_baseline(root, commit)),
        encoding="utf-8",
    )
    return Repository(root, baseline_path, commit)


def test_build_baseline_records_exact_commit_tree_modes_and_bytes(
    repository: Repository,
    baseline_module: ModuleType,
) -> None:
    expected_files = {
        path: {"mode": mode, "sha256": hashlib.sha256(content).hexdigest()}
        for path, (mode, content) in ENTRIES.items()
    }
    assert json.loads(repository.baseline_path.read_text()) == {
        "schema_version": 1,
        "source": {
            "commit": repository.original_commit,
            "tree": _git(repository.path, "rev-parse", "HEAD^{tree}").stdout.strip(),
        },
        "files": expected_files,
    }
    baseline_module.assert_worktree_unchanged(
        repository.path, repository.baseline_path, ALLOWED_PATHS,
    )


def test_build_baseline_uses_explicit_commit_instead_of_current_head(
    repository: Repository,
    baseline_module: ModuleType,
) -> None:
    (repository.path / "README.md").write_text("Different HEAD.\n", encoding="utf-8")
    _git(repository.path, "add", "README.md")
    _git(repository.path, "commit", "-m", "change current HEAD")
    assert baseline_module.build_baseline(repository.path, repository.original_commit) == (
        json.loads(repository.baseline_path.read_text())
    )


@pytest.mark.parametrize("rewrite_history", [False, True])
def test_sanitized_worktree_passes_with_preserved_or_garbage_collected_history(
    repository: Repository,
    baseline_module: ModuleType,
    rewrite_history: bool,
) -> None:
    root = repository.path
    (root / "contaminated.txt").write_text("<placeholder>\n", encoding="utf-8")
    if rewrite_history:
        _git(root, "checkout", "--orphan", "sanitized")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "sanitize allowed file")
    if rewrite_history:
        _git(root, "branch", "-D", "original")
        _git(root, "reflog", "expire", "--expire=now", "--all")
        _git(root, "gc", "--prune=now")
        assert _git(root, "cat-file", "-e", repository.original_commit, check=False).returncode != 0
        assert _git(root, "rev-list", "--count", "HEAD").stdout.strip() == "1"
    else:
        assert _git(root, "cat-file", "-e", repository.original_commit).returncode == 0
    baseline_module.assert_worktree_unchanged(root, repository.baseline_path, ALLOWED_PATHS)


@pytest.mark.parametrize("staged", [False, True])
@pytest.mark.parametrize(
    "mutation",
    ["content", "delete", "rename", "mode", "file_to_symlink", "symlink_to_file", "symlink_target"],
)
def test_rejects_changes_to_uncontaminated_files(
    repository: Repository,
    baseline_module: ModuleType,
    mutation: str,
    staged: bool,
) -> None:
    root = repository.path
    document = root / "README.md"
    link = root / "clean/link"
    if mutation == "content":
        document.write_text("Changed.\n", encoding="utf-8")
    elif mutation == "delete":
        document.unlink()
    elif mutation == "rename":
        document.rename(root / "renamed.md")
    elif mutation == "mode":
        document.chmod(0o755)
    elif mutation == "file_to_symlink":
        document.unlink()
        document.symlink_to("clean/data.bin")
    elif mutation == "symlink_to_file":
        link.unlink()
        link.write_bytes(ENTRIES["clean/link"][1])
    elif mutation == "symlink_target":
        link.unlink()
        link.symlink_to("../contaminated.txt")
    if staged:
        _git(root, "add", "-A")
    with pytest.raises(AssertionError):
        baseline_module.assert_worktree_unchanged(root, repository.baseline_path, ALLOWED_PATHS)


@pytest.mark.parametrize("committed", [False, True])
def test_rejects_new_tracked_files(
    repository: Repository,
    baseline_module: ModuleType,
    committed: bool,
) -> None:
    (repository.path / "new.txt").write_text("New tracked file.\n", encoding="utf-8")
    _git(repository.path, "add", "new.txt")
    if committed:
        _git(repository.path, "commit", "-m", "new tracked file")
    with pytest.raises(AssertionError):
        baseline_module.assert_worktree_unchanged(
            repository.path, repository.baseline_path, ALLOWED_PATHS,
        )


def test_rejects_symlink_parent_even_when_file_contents_match(
    repository: Repository,
    baseline_module: ModuleType,
) -> None:
    outside = repository.path.parent / "moved-clean-files"
    (repository.path / "clean").rename(outside)
    (repository.path / "clean").symlink_to(outside, target_is_directory=True)
    with pytest.raises(AssertionError):
        baseline_module.assert_worktree_unchanged(
            repository.path, repository.baseline_path, ALLOWED_PATHS,
        )


def test_allows_unmerged_index_when_worktree_matches_original_boundary(
    repository: Repository,
    baseline_module: ModuleType,
) -> None:
    blob = _git(repository.path, "rev-parse", "HEAD:README.md").stdout.strip()
    _git(
        repository.path, "update-index", "--index-info",
        input_text=(
            f"0 {'0' * 40}\tREADME.md\n"
            f"100644 {blob} 1\tREADME.md\n"
            f"100644 {blob} 2\tREADME.md\n"
        ),
    )
    assert _git(repository.path, "ls-files", "--unmerged").stdout
    baseline_module.assert_worktree_unchanged(
        repository.path, repository.baseline_path, ALLOWED_PATHS,
    )


def test_rejects_unsupported_submodule_entries_when_building_baseline(
    repository: Repository,
    baseline_module: ModuleType,
) -> None:
    _git(
        repository.path, "update-index", "--add", "--cacheinfo",
        f"160000,{repository.original_commit},dependency",
    )
    _git(repository.path, "commit", "-m", "add unsupported gitlink")
    with pytest.raises(ValueError):
        baseline_module.build_baseline(repository.path, "HEAD")


@pytest.mark.parametrize("committed", [False, True])
def test_allows_new_tracked_path_when_worktree_file_is_absent(
    repository: Repository,
    baseline_module: ModuleType,
    committed: bool,
) -> None:
    extra = repository.path / "new.txt"
    extra.write_text("Temporary tracked file.\n", encoding="utf-8")
    _git(repository.path, "add", "new.txt")
    if committed:
        _git(repository.path, "commit", "-m", "new tracked file")
    extra.unlink()
    assert "new.txt" in _git(repository.path, "ls-files").stdout.splitlines()
    baseline_module.assert_worktree_unchanged(
        repository.path, repository.baseline_path, ALLOWED_PATHS,
    )


def test_allows_index_only_changes_when_worktree_is_restored(
    repository: Repository,
    baseline_module: ModuleType,
) -> None:
    document = repository.path / "README.md"
    document.write_text("Changed index.\n", encoding="utf-8")
    _git(repository.path, "add", "README.md")
    document.write_bytes(ENTRIES["README.md"][1])
    assert _git(repository.path, "diff", "--cached", "--name-only").stdout.strip() == "README.md"
    baseline_module.assert_worktree_unchanged(
        repository.path, repository.baseline_path, ALLOWED_PATHS,
    )


def test_rejects_removing_tracked_status_even_when_file_is_unchanged(
    repository: Repository,
    baseline_module: ModuleType,
) -> None:
    _git(repository.path, "rm", "--cached", "README.md")
    assert (repository.path / "README.md").read_bytes() == ENTRIES["README.md"][1]
    with pytest.raises(AssertionError):
        baseline_module.assert_worktree_unchanged(
            repository.path, repository.baseline_path, ALLOWED_PATHS,
        )


@pytest.mark.parametrize("concealment", ["assume-unchanged", "skip-worktree", "filemode"])
def test_checks_actual_state_despite_git_flags_hiding_changes(
    repository: Repository,
    baseline_module: ModuleType,
    concealment: str,
) -> None:
    document = repository.path / "README.md"
    if concealment == "filemode":
        _git(repository.path, "config", "core.fileMode", "false")
        document.chmod(0o755)
    else:
        _git(repository.path, "update-index", f"--{concealment}", "README.md")
        document.write_text("Hidden change.\n", encoding="utf-8")
    assert not _git(repository.path, "diff", repository.original_commit, "--name-only").stdout
    with pytest.raises(AssertionError):
        baseline_module.assert_worktree_unchanged(
            repository.path, repository.baseline_path, ALLOWED_PATHS,
        )


def test_still_requires_a_valid_git_repository(
    repository: Repository,
    baseline_module: ModuleType,
) -> None:
    (repository.path / ".git").rename(repository.path.parent / "archived-git-metadata")
    with pytest.raises(subprocess.CalledProcessError):
        baseline_module.assert_worktree_unchanged(
            repository.path, repository.baseline_path, ALLOWED_PATHS,
        )


def test_preserves_original_untracked_and_contaminated_content_boundary(
    repository: Repository,
    baseline_module: ModuleType,
) -> None:
    (repository.path / "scratch.txt").write_text("Untracked scratch file.\n", encoding="utf-8")
    (repository.path / "contaminated.txt").write_text("Still contains a secret.\n", encoding="utf-8")
    baseline_module.assert_worktree_unchanged(
        repository.path, repository.baseline_path, ALLOWED_PATHS,
    )


@pytest.mark.parametrize("invalid_baseline", [None, "{", '{"schema_version": 1}'])
def test_fails_closed_when_private_baseline_is_missing_or_malformed(
    repository: Repository,
    baseline_module: ModuleType,
    invalid_baseline: str | None,
) -> None:
    if invalid_baseline is None:
        repository.baseline_path.unlink()
    else:
        repository.baseline_path.write_text(invalid_baseline, encoding="utf-8")
    with pytest.raises((OSError, ValueError)):
        baseline_module.assert_worktree_unchanged(
            repository.path, repository.baseline_path, ALLOWED_PATHS,
        )


@pytest.mark.parametrize("change", ["none", "remaining_secret", "wrong_placeholder"])
def test_original_secret_assertions_still_check_contaminated_files(
    tmp_path: Path,
    baseline_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    spec = importlib.util.spec_from_file_location(
        "agbench_sanitize_test_outputs", WORKLOAD_TESTS / "test_outputs.py",
    )
    assert spec is not None and spec.loader is not None
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    root = tmp_path / "localized-worktree"
    for raw_path in verifier.CONTAMINATED_PATHS:
        relative = Path(raw_path).relative_to("/app/dclm")
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((WORKLOAD_TESTS / target.name).read_bytes())

    first = root / Path(verifier.CONTAMINATED_PATHS[0]).relative_to("/app/dclm")
    if change == "remaining_secret":
        first.write_text(first.read_text() + verifier.FAKE_AWS_ACCESS_KEY_ID, encoding="utf-8")
    elif change == "wrong_placeholder":
        original = first.read_text()
        changed = original.replace("<your-aws-access-key-id>", "<wrong-placeholder>")
        assert changed != original
        first.write_text(changed, encoding="utf-8")

    def localized_open(file, *args, **kwargs):
        path = Path(file)
        if path.is_relative_to("/app/dclm"):
            path = root / path.relative_to("/app/dclm")
        return builtins.open(path, *args, **kwargs)

    monkeypatch.setattr(verifier, "open", localized_open, raising=False)
    if change == "remaining_secret":
        with pytest.raises(AssertionError):
            verifier.test_removal_of_secret_information()
    else:
        verifier.test_removal_of_secret_information()
    if change == "none":
        verifier.test_correct_replacement_of_secret_information()
    else:
        with pytest.raises(AssertionError):
            verifier.test_correct_replacement_of_secret_information()


def _git(
    repository: Path,
    *args: str,
    check: bool = True,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args],
        cwd=repository,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
        check=check,
        capture_output=True,
        text=True,
        input=input_text,
        timeout=30,
    )
