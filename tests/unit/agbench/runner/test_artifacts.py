"""Validate bounded Docker artifact export, path safety, and diagnostic failure boundaries."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import threading

import pytest

from agbench_runner.artifacts import collect_verifier_artifacts
from agbench_runner.docker import RunningContainer


def _tar(entries: list[tuple[str, bytes | str]]) -> bytes:
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as archive:
        for name, value in entries:
            info = tarfile.TarInfo(name)
            if isinstance(value, str):
                info.type = tarfile.SYMTYPE
                info.linkname = value
                archive.addfile(info)
            else:
                info.size = len(value)
                archive.addfile(info, io.BytesIO(value))
    return data.getvalue()


class _Process:
    def __init__(self, payload: bytes):
        self.stdout = io.BytesIO(payload)
        self.returncode = None
        self.killed = False

    def poll(self):
        return self.returncode

    def wait(self):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9


def _collect(tmp_path, monkeypatch, entries, **limits):
    process = _Process(_tar(entries))
    def popen(command, **kwargs):
        assert command == ["docker", "cp", "container-id:/logs/artifacts/.", "-"]
        return process
    monkeypatch.setattr("agbench_runner.artifacts.subprocess.Popen", popen)
    report = collect_verifier_artifacts(
        RunningContainer("workspace", "container-name", "container-id"), tmp_path, **limits,
    )
    return report, process


def test_collects_regular_files_and_hashes_without_docker(tmp_path, monkeypatch):
    report, _ = _collect(tmp_path, monkeypatch, [("./book.xlsx", b"original"), ("dir/out.txt", b"ok")])
    assert report["status"] == "complete"
    assert report["phase"] == "verifier"
    assert (tmp_path / "artifacts/book.xlsx").read_bytes() == b"original"
    assert report["files"][0]["sha256"] == hashlib.sha256(b"original").hexdigest()
    assert json.loads((tmp_path / "artifacts-manifest.json").read_text()) == report


@pytest.mark.parametrize("entry", [("../escaped", b"bad"), ("/absolute", b"bad"), ("link", "/etc/passwd")])
def test_rejects_path_escape_and_links(tmp_path, monkeypatch, entry):
    report, process = _collect(tmp_path, monkeypatch, [entry])
    assert report["status"] == "limited"
    assert report["files"] == []
    assert process.killed


def test_byte_limit_stops_stream_and_retains_only_complete_files(tmp_path, monkeypatch):
    report, process = _collect(tmp_path, monkeypatch, [("small", b"ok"), ("large", b"12345")], max_bytes=4)
    assert report["status"] == "limited"
    assert [x["path"] for x in report["files"]] == ["small"]
    assert not (tmp_path / "artifacts/large").exists()
    assert process.killed


def test_entry_limit_and_duplicate_paths_do_not_overwrite(tmp_path, monkeypatch):
    report, _ = _collect(tmp_path, monkeypatch, [("one", b"first"), ("one", b"second")])
    assert report["status"] == "unavailable"
    assert (tmp_path / "artifacts/one").read_bytes() == b"first"
    second = tmp_path / "second"
    second.mkdir()
    report, _ = _collect(second, monkeypatch, [("one", b""), ("two", b"")], max_entries=1)
    assert report["status"] == "limited"


def test_missing_docker_or_directory_is_diagnostic_not_exception(tmp_path, monkeypatch):
    def unavailable(*args, **kwargs):
        raise FileNotFoundError("docker not found")
    monkeypatch.setattr("agbench_runner.artifacts.subprocess.Popen", unavailable)
    report = collect_verifier_artifacts(RunningContainer("w", "n", "i"), tmp_path)
    assert report["status"] == "unavailable"


def test_timeout_kills_export_and_records_manifest(tmp_path, monkeypatch):
    stopped = threading.Event()
    class BlockedStream(io.BytesIO):
        def read(self, size=-1):
            assert stopped.wait(2), "collector timer did not cancel export"
            return b""
    process = _Process(b"")
    process.stdout = BlockedStream()
    def kill():
        process.returncode = -9
        stopped.set()
    process.kill = kill
    monkeypatch.setattr("agbench_runner.artifacts.subprocess.Popen", lambda *a, **k: process)
    report = collect_verifier_artifacts(RunningContainer("w", "n", "i"), tmp_path, timeout=0.01)
    assert report["status"] == "timeout"


def test_rejects_existing_artifact_directory(tmp_path, monkeypatch):
    (tmp_path / "artifacts").mkdir()
    with pytest.raises(FileExistsError):
        collect_verifier_artifacts(RunningContainer("w", "n", "i"), tmp_path)
