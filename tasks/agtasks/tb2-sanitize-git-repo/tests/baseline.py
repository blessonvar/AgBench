"""Generate a fixed Git-tree baseline and check the final worktree independently of historical commits."""

from __future__ import annotations

import argparse
from collections.abc import Collection
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess


_MODES = {"100644", "100755", "120000"}
_OBJECT_ID = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _git(repository: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repository), *args],
        check=True, capture_output=True,
    ).stdout


def build_baseline(repository: Path, commit: str) -> dict:
    """Export a serializable file baseline from an explicit commit in a trusted repository.

    Args:
        repository: Preparation-stage Git repository, not an Agent-modified copy.
        commit: Explicit Git commit for original-content comparison, not implicit current HEAD.

    Returns:
        Mapping with source commit/tree and Git mode/SHA256 for every tracked file.

    Raises:
        subprocess.CalledProcessError: Invalid repository or commit.
        ValueError: The tree contains an unsupported submodule or file mode.
    """

    revision = _git(repository, "rev-parse", "--verify", f"{commit}^{{commit}}").decode().strip()
    tree = _git(repository, "rev-parse", f"{revision}^{{tree}}").decode().strip()
    files = {}
    for entry in _git(repository, "ls-tree", "-rz", "--full-tree", revision).split(b"\0"):
        if not entry:
            continue
        header, raw_path = entry.split(b"\t", 1)
        mode, kind, object_id = header.decode().split()
        if kind != "blob" or mode not in _MODES:
            raise ValueError(f"unsupported baseline entry: {os.fsdecode(raw_path)}")
        content = _git(repository, "cat-file", "blob", object_id)
        files[os.fsdecode(raw_path)] = {
            "mode": mode,
            "sha256": hashlib.sha256(content).hexdigest(),
        }
    return {
        "schema_version": 1,
        "source": {"commit": revision, "tree": tree},
        "files": files,
    }


def _load_baseline(path: Path) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise ValueError("invalid baseline schema_version")
    source = document.get("source")
    if not isinstance(source, dict) or any(
        not isinstance(source.get(key), str) or not _OBJECT_ID.fullmatch(source[key])
        for key in ("commit", "tree")
    ):
        raise ValueError("invalid baseline source")
    files = document.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("baseline must contain tracked files")
    for name, entry in files.items():
        parts = PurePosixPath(name).parts
        if (
            not parts or "\0" in name or PurePosixPath(name).is_absolute()
            or name != PurePosixPath(name).as_posix()
            or any(part in {"..", ".git"} for part in parts)
            or not isinstance(entry, dict) or entry.get("mode") not in _MODES
            or not isinstance(entry.get("sha256"), str)
            or not _SHA256.fullmatch(entry["sha256"])
        ):
            raise ValueError(f"invalid baseline entry: {name}")
    return files


def _file_state(repository: Path, name: str) -> dict:
    path = repository / name
    # Reject parent-directory symlinks that would redirect checks outside the workspace.
    for parent in path.parents:
        if parent == repository:
            break
        assert not parent.is_symlink(), f"symlink parent: {name}"
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError as error:
        raise AssertionError(f"missing file: {name}") from error
    if stat.S_ISLNK(mode):
        digest = hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest()
        git_mode = "120000"
    else:
        assert stat.S_ISREG(mode), f"unsupported file type: {name}"
        git_mode = "100755" if mode & stat.S_IXUSR else "100644"
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"mode": git_mode, "sha256": digest}


def assert_worktree_unchanged(
    repository: Path, baseline_path: Path, allowed_paths: Collection[str],
) -> None:
    """Check unrelated tracked files against a private baseline without querying old Git objects.

    Args:
        repository: Final worktree to validate; it must remain a valid Git repository.
        baseline_path: Trusted JSON fixture injected after the Agent finishes.
        allowed_paths: Relative contaminated-file paths checked by other assertions.

    Returns:
        Return None on success. New untracked files are excluded, as in the original Git diff.

    Raises:
        AssertionError: Unrelated file content, Git mode, type, or tracked path set changed.
        ValueError, OSError: Missing or invalid baseline; checks are never skipped.
        subprocess.CalledProcessError: Invalid Git repository or index.
    """

    files = _load_baseline(baseline_path)
    repository = repository.resolve()
    top_level = os.fsdecode(_git(repository, "rev-parse", "--show-toplevel")).strip()
    assert Path(top_level).resolve() == repository, "worktree is not the repository root"
    tracked = set()
    for entry in _git(repository, "ls-files", "--stage", "-z").split(b"\0"):
        if not entry:
            continue
        _, raw_path = entry.split(b"\t", 1)
        name = os.fsdecode(raw_path)
        tracked.add(name)
    for name in sorted((files.keys() | tracked) - set(allowed_paths)):
        if name not in files:
            assert not os.path.lexists(repository / name), f"added tracked file: {name}"
            continue
        assert name in tracked, f"removed tracked file: {name}"
        assert _file_state(repository, name) == files[name], f"changed file: {name}"


def main() -> None:
    """Write JSON from an explicit repository/commit to stdout without modifying inputs or fixtures."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("commit")
    args = parser.parse_args()
    print(json.dumps(build_baseline(args.repository, args.commit), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
