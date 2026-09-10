"""Collect bounded Verifier artifacts without exporting the entire workload filesystem."""

import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
import threading
import time
from typing import BinaryIO

from agbench_runner.docker import RunningContainer


ARTIFACT_SOURCE = "/logs/artifacts"
MAX_ARTIFACT_BYTES = 256 * 1024 * 1024
MAX_ARTIFACT_ENTRIES = 1024


class _CollectionLimit(ValueError):
    pass


def _extract_artifacts(
    stream: BinaryIO,
    destination: Path,
    files: list[dict[str, object]],
    *,
    max_bytes: int,
    max_entries: int,
) -> None:
    """Write only safe regular files, rejecting links, escaping paths, and oversized archives."""
    total = 0
    with tarfile.open(fileobj=stream, mode="r|") as archive:
        for index, member in enumerate(archive):
            if index >= max_entries:
                raise _CollectionLimit("artifact entry limit exceeded")
            relative = PurePosixPath(member.name)
            if relative.is_absolute() or ".." in relative.parts:
                raise _CollectionLimit("unsafe artifact path")
            if member.isdir():
                continue
            if not member.isfile() or not relative.parts:
                raise _CollectionLimit("non-regular artifact entry")
            total += member.size
            if member.size < 0 or total > max_bytes:
                raise _CollectionLimit("artifact byte limit exceeded")
            target = destination.joinpath(*relative.parts)
            if not target.resolve().is_relative_to(destination.resolve()):
                raise _CollectionLimit("artifact destination escapes collection")
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            source = archive.extractfile(member)
            assert source is not None
            with source, target.open("xb") as output:
                try:
                    remaining = member.size
                    while remaining:
                        block = source.read(min(remaining, 65536))
                        if not block:
                            raise tarfile.ReadError("truncated artifact")
                        output.write(block)
                        digest.update(block)
                        remaining -= len(block)
                except BaseException:
                    # Remove only incomplete files created exclusively by this collection.
                    target.unlink(missing_ok=True)
                    raise
            files.append({"path": relative.as_posix(), "size_bytes": member.size,
                          "sha256": digest.hexdigest()})


def collect_verifier_artifacts(
    container: RunningContainer,
    attempt_directory: Path,
    *,
    timeout: float = 30.0,
    max_bytes: int = MAX_ARTIFACT_BYTES,
    max_entries: int = MAX_ARTIFACT_ENTRIES,
) -> dict[str, object]:
    """Collect private Verifier artifacts and a SHA256 manifest from /logs/artifacts.

    Args:
        container: Verifier node for this attempt, before cleanup.
        attempt_directory: Current attempt directory; its artifacts child must not exist.
        timeout: Independent wall-time limit for Docker export, in seconds.
        max_bytes: Total byte limit for all regular files in this collection.
        max_entries: Archive entry limit, including directories.

    Returns:
        The artifacts-manifest.json result, including phase, limits, hashes, and errors.
        Missing, failed, or oversized exports do not alter the reward; complete files
        from a partial collection may remain.

    Raises:
        ValueError: Collection limits are invalid.
        OSError: The host output directory exists or is unwritable. Callers should
            treat this as a diagnostic failure.

    Collect only outputs placed here by the workload Verifier; this is not a snapshot
    of the Agent state before verification. Do not extract symlinks or hardlinks,
    modify the container, or follow other paths inside it.
    """
    if not math.isfinite(timeout) or timeout <= 0 or max_bytes <= 0 or max_entries <= 0:
        raise ValueError("artifact collection limits must be positive")
    destination = attempt_directory / "artifacts"
    destination.mkdir()
    files: list[dict[str, object]] = []
    report: dict[str, object] = {
        "schema_version": 1, "phase": "verifier", "node_id": container.node_id,
        "source": ARTIFACT_SOURCE, "status": "complete", "files": files,
        "limits": {"bytes": max_bytes, "entries": max_entries, "seconds": timeout},
    }
    started = time.monotonic()
    process = None
    timer = None
    timed_out = threading.Event()
    try:
        process = subprocess.Popen(
            ["docker", "cp", f"{container.container_id}:{ARTIFACT_SOURCE}/.", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )

        def expire() -> None:
            timed_out.set()
            try:
                process.kill()
            except OSError:
                pass

        timer = threading.Timer(timeout, expire)
        timer.daemon = True
        timer.start()
        assert process.stdout is not None
        _extract_artifacts(process.stdout, destination, files,
                           max_bytes=max_bytes, max_entries=max_entries)
        code = process.wait()
        if code:
            raise OSError(f"Docker artifact export exited {code}")
    except _CollectionLimit as error:
        report.update(status="limited", error=str(error))
    except (OSError, tarfile.TarError, ValueError) as error:
        report.update(status="unavailable", error=str(error))
    finally:
        if timer is not None:
            timer.cancel()
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
            if process.stdout is not None:
                process.stdout.close()
        if timed_out.is_set():
            report.update(status="timeout", error="artifact export timed out")
    report["elapsed_ms"] = round((time.monotonic() - started) * 1000, 3)
    with (attempt_directory / "artifacts-manifest.json").open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    return report
