"""Cache architecture MCP bundles by immutable image ID for read-only task mounts."""

from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

from agbench_runner.agent import AgentMcp
from agbench_runner.docker import DockerError, _run_docker


@dataclass(frozen=True, slots=True)
class PreparedMcpBundle:
    """Store a validated MCP declaration, image identity, and complete host bundle."""

    mcp: AgentMcp
    image_id: str
    directory: Path

    def to_document(self) -> dict[str, object]:
        """Return a recordable deployment identity without credentials or Docker capability."""
        return {
            "image": self.mcp.image,
            "image_id": self.image_id,
            "bundle_path": self.mcp.bundle_path,
            "command": list(self.mcp.command),
            "tools": list(self.mcp.tools),
        }


def _validate_entry(directory: Path, mcp: AgentMcp) -> None:
    entry = directory / mcp.command[0]
    if not entry.resolve().is_relative_to(directory.resolve()):
        raise DockerError("MCP executable escapes its bundle")
    if not entry.is_file() or not os.access(entry, os.X_OK):
        raise DockerError(f"MCP bundle executable is missing or not executable: {mcp.command[0]}")


def prepare_mcp_bundle(mcp: AgentMcp, cache_directory: str | Path) -> PreparedMcpBundle:
    """Extract an MCP bundle from an architecture image into a shared immutable cache.

    Args:
        mcp: Validated architecture MCP declaration.
        cache_directory: Runner-owned cache directory outside the task workspace.

    Returns:
        A bundle suitable for read-only mounting and its resolved image ID. Cache
        hits do not copy files again.

    Raises:
        DockerError: The image is missing, extraction fails, the cache is incomplete,
            or the entry point is invalid.
        OSError: The cache directory or lock cannot be accessed.

    Do not run image processes or pass credentials. Copy into a temporary directory,
    validate it, then publish atomically so failures cannot expose incomplete bundles
    to later attempts. Both image ID and bundle path identify the cache entry.
    """
    image_id = _run_docker(
        ["image", "inspect", "--format", "{{.Id}}", mcp.image],
        f"inspect MCP image {mcp.image}",
    ).stdout.strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
        raise DockerError("Docker returned an invalid MCP image ID")
    identity = {"image_id": image_id, "bundle_path": mcp.bundle_path}
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    cache = Path(cache_directory).resolve()
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / key
    with (cache / f"{key}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if target.exists():
            try:
                recorded = json.loads((target / "bundle.json").read_text())
            except (OSError, ValueError) as error:
                raise DockerError(f"MCP bundle cache is incomplete: {target}") from error
            if recorded != identity:
                raise DockerError(f"MCP bundle cache identity mismatch: {target}")
            _validate_entry(target / "files", mcp)
            return PreparedMcpBundle(mcp, image_id, target / "files")
        temporary = Path(tempfile.mkdtemp(prefix=f".{key}-", dir=cache))
        donor: str | None = None
        failure: BaseException | None = None
        try:
            files = temporary / "files"
            files.mkdir()
            candidate = _run_docker(
                ["create", "--network", "none", "--entrypoint", "/bin/true", image_id],
                "create MCP bundle source container",
            ).stdout.strip()
            if not re.fullmatch(r"[0-9a-f]{12,64}", candidate):
                raise DockerError("Docker returned an invalid MCP source container ID")
            donor = candidate
            _run_docker(["cp", f"{donor}:{mcp.bundle_path}/.", str(files)], "extract MCP bundle")
            _validate_entry(files, mcp)
            (temporary / "bundle.json").write_text(json.dumps(identity, indent=2) + "\n")
            # Publish the cache only after removing the temporary source container successfully.
            _run_docker(["rm", "--volumes", donor], "remove MCP bundle source container")
            donor = None
            temporary.rename(target)
        except BaseException as error:
            failure = error
            raise
        finally:
            cleanup_failures: list[Exception] = []
            if donor is not None:
                try:
                    _run_docker(["rm", "--force", "--volumes", donor], "clean MCP bundle source container")
                except (DockerError, OSError) as error:
                    cleanup_failures.append(error)
            try:
                if temporary.exists():
                    shutil.rmtree(temporary)
            except OSError as error:
                cleanup_failures.append(error)
            if failure is not None:
                for error in cleanup_failures:
                    failure.add_note(f"MCP bundle cleanup failure: {error}")
            elif cleanup_failures:
                error = cleanup_failures[0]
                for additional in cleanup_failures[1:]:
                    error.add_note(f"MCP bundle cleanup failure: {additional}")
                raise error
    return PreparedMcpBundle(mcp, image_id, target / "files")
