"""生成固定 Git tree baseline,并独立于历史提交检查最终 worktree."""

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
    """从可信 repository 的指定 commit 导出可序列化的文件 baseline.

    Args:
        repository: 准备阶段的 Git repository,不应使用 Agent 修改后的副本.
        commit: 用于原始内容比较的 Git commit,不是隐式选择当前 HEAD.

    Returns:
        包含 source commit/tree 和每个 tracked file 的 Git mode,SHA256 的 mapping.

    Raises:
        subprocess.CalledProcessError: Repository 或 commit 无效.
        ValueError: Tree 包含未支持的 submodule 或 file mode.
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
    # 不允许通过替换父目录为 symlink,把检查重定向到工作区外的文件.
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
    """用 private baseline 检查非污染 tracked files,不查询旧 Git objects.

    Args:
        repository: 待验证的最终 worktree,必须仍是有效 Git repository.
        baseline_path: Agent 结束后注入的可信 JSON fixture.
        allowed_paths: 由其他 assertions 验证的污染文件相对路径.

    Returns:
        检查通过时返回 None.Untracked 新文件与原 Git diff 一样不参与比较.

    Raises:
        AssertionError: 非污染文件内容,Git mode,类型或 tracked 路径集合改变.
        ValueError, OSError: Baseline 缺失或格式无效,不会跳过检查.
        subprocess.CalledProcessError: Git repository 或 index 无效.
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
    """从显式 repository/commit 生成 JSON 到 stdout;不修改输入仓库或已有 fixture."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("commit")
    args = parser.parse_args()
    print(json.dumps(build_baseline(args.repository, args.commit), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
