"""Validate architecture bundle identity caching, atomic publication, and failure cleanup."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess

import pytest

from agbench_runner.agent import AgentMcp
from agbench_runner.docker import DockerError
from agbench_runner.mcp_bundle import prepare_mcp_bundle


def _mcp() -> AgentMcp:
    return AgentMcp(
        image="fixture/mcp:dev", bundle_path="/opt/agbench/mcp",
        command=("bin/serve",), tools=("read",),
    )


def _docker(
    monkeypatch: pytest.MonkeyPatch,
    *,
    fail_copy: bool = False,
    fail_remove: bool = False,
):
    calls = []
    image = ["sha256:" + "a" * 64]

    def run(arguments, operation):
        calls.append(arguments)
        output = ""
        if arguments[0] == "image":
            output = image[0]
        elif arguments[0] == "create":
            output = "b" * 64
        elif arguments[0] == "cp":
            entry = Path(arguments[-1]) / "bin/serve"
            entry.parent.mkdir()
            entry.write_text("#!/bin/sh\nexit 0\n")
            entry.chmod(0o755)
            if fail_copy:
                raise DockerError("injected copy failure")
        elif arguments[0] == "rm" and fail_remove:
            raise DockerError("injected remove failure")
        return subprocess.CompletedProcess(arguments, 0, output, "")

    monkeypatch.setattr("agbench_runner.mcp_bundle._run_docker", run)
    return calls, image


def test_cache_reuses_image_identity_and_publishes_complete_bundle(tmp_path, monkeypatch):
    calls, image = _docker(monkeypatch)
    first = prepare_mcp_bundle(_mcp(), tmp_path)
    second = prepare_mcp_bundle(_mcp(), tmp_path)
    assert first == second
    assert first.directory.joinpath("bin/serve").is_file()
    assert first.to_document()["image_id"] == image[0]
    assert sum(call[0] == "cp" for call in calls) == 1
    assert not any(call[0] in {"run", "start"} for call in calls)
    image[0] = "sha256:" + "c" * 64
    changed = prepare_mcp_bundle(_mcp(), tmp_path)
    assert changed.directory != first.directory
    assert sum(call[0] == "cp" for call in calls) == 2


def test_copy_failure_cleans_donor_and_never_publishes_partial_cache(tmp_path, monkeypatch):
    calls, _ = _docker(monkeypatch, fail_copy=True)
    with pytest.raises(DockerError, match="copy failure"):
        prepare_mcp_bundle(_mcp(), tmp_path)
    assert not any(path.is_dir() for path in tmp_path.iterdir())
    assert calls[-1] == ["rm", "--force", "--volumes", "b" * 64]


def test_concurrent_attempts_extract_bundle_once(tmp_path, monkeypatch):
    calls, _ = _docker(monkeypatch)
    with ThreadPoolExecutor(max_workers=4) as pool:
        bundles = list(pool.map(lambda _: prepare_mcp_bundle(_mcp(), tmp_path), range(4)))
    assert all(bundle == bundles[0] for bundle in bundles)
    assert sum(call[0] == "cp" for call in calls) == 1


def test_corrupt_cache_is_reported_instead_of_silently_reused(tmp_path, monkeypatch):
    _docker(monkeypatch)
    bundle = prepare_mcp_bundle(_mcp(), tmp_path)
    bundle.directory.joinpath("bin/serve").unlink()
    with pytest.raises(DockerError, match="missing or not executable"):
        prepare_mcp_bundle(_mcp(), tmp_path)


def test_donor_cleanup_failure_preserves_copy_error_and_cleans_temporary(tmp_path, monkeypatch):
    _docker(monkeypatch, fail_copy=True, fail_remove=True)
    with pytest.raises(DockerError, match="copy failure") as failure:
        prepare_mcp_bundle(_mcp(), tmp_path)
    assert any("injected remove failure" in note for note in failure.value.__notes__)
    assert not any(path.is_dir() for path in tmp_path.iterdir())


def test_temporary_cleanup_failure_is_attached_to_original_error(tmp_path, monkeypatch):
    calls, _ = _docker(monkeypatch, fail_copy=True)

    def fail_remove(path):
        raise OSError("injected temporary removal failure")

    monkeypatch.setattr("agbench_runner.mcp_bundle.shutil.rmtree", fail_remove)
    with pytest.raises(DockerError, match="copy failure") as failure:
        prepare_mcp_bundle(_mcp(), tmp_path)
    assert any("temporary removal failure" in note for note in failure.value.__notes__)
    assert calls[-1] == ["rm", "--force", "--volumes", "b" * 64]
    assert not any(path.is_dir() and not path.name.startswith(".") for path in tmp_path.iterdir())


def test_source_removal_failure_prevents_cache_publication(tmp_path, monkeypatch):
    calls, _ = _docker(monkeypatch, fail_remove=True)
    with pytest.raises(DockerError, match="remove failure"):
        prepare_mcp_bundle(_mcp(), tmp_path)
    assert sum(call[0] == "rm" for call in calls) == 2
    assert not any(path.is_dir() for path in tmp_path.iterdir())
