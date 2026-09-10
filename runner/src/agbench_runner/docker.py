"""Manage AgBench environment image and container lifecycles."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
from typing import Iterable, Mapping

from agbench_runner.agent import MCP_MOUNT_PATH
from agbench_runner.workload import Workload


ATTEMPT_ID_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_-]*$"
)


class DockerError(RuntimeError):
    """Indicate a failed Docker lifecycle operation."""


class ContainerCommandTimeout(DockerError):
    """Indicate a container command timeout while retaining its captured output."""

    def __init__(
        self,
        message: str,
        *,
        stdout: str,
        stderr: str,
    ) -> None:
        super().__init__(message)
        self.stdout = stdout
        self.stderr = stderr


@dataclass(frozen=True, slots=True)
class RunningContainer:
    """Record an environment container started by an attempt."""

    node_id: str
    name: str
    container_id: str


@dataclass(frozen=True, slots=True)
class ContainerCommandResult:
    """Store the exit status and output of a container command."""

    exit_code: int
    stdout: str
    stderr: str


@dataclass(frozen=True, slots=True)
class ContainerStateSnapshot:
    """Record the workload writable-layer footprint before Verifier injection."""

    node_id: str
    writable_layer_bytes: int


def _run_docker(
    arguments: list[str],
    operation: str,
) -> subprocess.CompletedProcess[str]:
    command = ["docker", *arguments]

    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as error:
        raise DockerError(
            "Docker CLI is not available",
        ) from error
    except OSError as error:
        raise DockerError(
            f"cannot execute Docker CLI during {operation}",
        ) from error

    if result.returncode != 0:
        detail = (
            result.stderr.strip()
            or result.stdout.strip()
            or "Docker CLI returned no error output"
        )

        raise DockerError(
            f"{operation} failed: {detail}",
        )

    return result


def _timeout_text(value: str | bytes | None) -> str:
    if isinstance(value, str):
        return value

    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")

    return ""


def execute_container_command(
    container: RunningContainer,
    command: tuple[str, ...],
    *,
    environment: Mapping[str, str] | None = None,
    user: str | None = None,
    timeout: float | None = None,
) -> ContainerCommandResult:
    """Execute a command in a running container, including nonzero exits.

    Args:
        container: Handle returned by `start_environment_containers()`.
        command: Nonempty argument sequence passed directly to `docker exec`.
        environment: Optional container process environment overrides.
        user: Optional container user or UID.
        timeout: Optional host-side hard timeout in seconds.

    Returns:
        The command exit code, stdout, and stderr.

    Raises:
        DockerError: The command is invalid or the Docker CLI cannot start.
        ContainerCommandTimeout: The command times out.
    """

    if not command or not all(command):
        raise DockerError(
            "container command must be a non-empty "
            "sequence of strings",
        )

    if timeout is not None and timeout <= 0:
        raise DockerError(
            "container command timeout must be positive",
        )

    arguments = ["docker", "exec"]

    if user is not None:
        if not user:
            raise DockerError(
                "container command user must not be empty",
            )

        arguments.extend(["--user", user])

    for key, value in (environment or {}).items():
        if not key or "=" in key:
            raise DockerError(
                f"invalid container environment key: {key}",
            )

        arguments.extend(["--env", f"{key}={value}"])

    arguments.extend([container.name, *command])

    try:
        completed = subprocess.run(
            arguments,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise ContainerCommandTimeout(
            f"container command timed out: {container.name}",
            stdout=_timeout_text(error.stdout),
            stderr=_timeout_text(error.stderr),
        ) from error
    except FileNotFoundError as error:
        raise DockerError(
            "Docker CLI is not available",
        ) from error
    except OSError as error:
        raise DockerError(
            "cannot execute Docker CLI during container command",
        ) from error

    return ContainerCommandResult(
        exit_code=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def upload_directory_contents(
    container: RunningContainer,
    source: str | Path,
    destination: str,
) -> None:
    """Copy host directory contents into a container directory.

    Args:
        container: Target running container.
        source: Existing host directory.
        destination: Absolute container directory path.

    Raises:
        DockerError: Inputs are invalid or `docker cp` fails.
    """

    source_path = Path(source).resolve()

    if not source_path.is_dir():
        raise DockerError(
            f"upload source is not a directory: {source_path}",
        )

    if not Path(destination).is_absolute():
        raise DockerError(
            "container upload destination must be absolute",
        )

    _run_docker(
        [
            "cp",
            f"{source_path}/.",
            f"{container.name}:{destination}",
        ],
        f"upload directory to {container.name}",
    )


def upload_file(
    container: RunningContainer,
    source: str | Path,
    destination: str,
) -> None:
    """Copy a host file to an absolute container path.

    Args:
        container: Target running container.
        source: Existing host file.
        destination: Absolute container file path.

    Raises:
        DockerError: Inputs are invalid or `docker cp` fails.
    """

    source_path = Path(source).resolve()

    if not source_path.is_file():
        raise DockerError(
            f"upload source is not a file: {source_path}",
        )

    if not Path(destination).is_absolute():
        raise DockerError(
            "container upload destination must be absolute",
        )

    _run_docker(
        [
            "cp",
            str(source_path),
            f"{container.name}:{destination}",
        ],
        f"upload file to {container.name}",
    )


def download_directory_contents(
    container: RunningContainer,
    source: str,
    destination: str | Path,
) -> None:
    """Copy container directory contents into an existing host directory.

    Args:
        container: Source running container.
        source: Absolute container directory path.
        destination: Existing host directory.

    Raises:
        DockerError: Inputs are invalid or `docker cp` fails.
    """

    destination_path = Path(destination).resolve()

    if not Path(source).is_absolute():
        raise DockerError(
            "container download source must be absolute",
        )

    if not destination_path.is_dir():
        raise DockerError(
            "download destination is not a directory: "
            f"{destination_path}",
        )

    _run_docker(
        [
            "cp",
            f"{container.name}:{source}/.",
            str(destination_path),
        ],
        f"download directory from {container.name}",
    )


def _container_name(
    attempt_id: str,
    node_id: str,
) -> str:
    return f"agbench-{attempt_id}-{node_id}"


def _best_effort_stop(
    containers: list[RunningContainer],
) -> list[str]:
    failures: list[str] = []

    for container in reversed(containers):
        try:
            _run_docker(
                [
                    "stop",
                    "--time",
                    "10",
                    container.name,
                ],
                f"stop container {container.name}",
            )
        except DockerError as error:
            failures.append(str(error))

    return failures


def build_environment_images(
    workload: Workload,
) -> None:
    """Build all environment images declared by a workload.

    Build images sequentially in declaration order without starting containers.

    Args:
        workload: Validated workload.

    Raises:
        DockerError: The Docker CLI is unavailable or any image build fails.
    """

    for node in workload.environments:
        _run_docker(
            [
                "build",
                "--file",
                str(node.build.dockerfile),
                "--tag",
                node.image,
                str(node.build.context),
            ],
            f"build image for node {node.id}",
        )


def missing_environment_images(
    tasks: Iterable[Workload],
) -> tuple[str, ...]:
    """Return declared workload images missing from the Docker daemon.

    Args:
        tasks: Workload declarations to execute on the same host.

    Returns:
        Deduplicated missing image names in first-occurrence order.

    Raises:
        DockerError: The Docker CLI is unavailable or image inspection itself fails.
    """

    images = tuple(dict.fromkeys(
        node.image
        for workload in tasks
        for node in workload.environments
    ))
    missing = []
    for image in images:
        try:
            result = subprocess.run(
                [
                    "docker", "image", "inspect",
                    "--format", "{{.Id}}", image,
                ],
                check=False,
                capture_output=True,
                text=True,
            )
        except FileNotFoundError as error:
            raise DockerError("Docker CLI is not available") from error
        except OSError as error:
            raise DockerError(
                "cannot execute Docker CLI during image preflight"
            ) from error
        if result.returncode == 0:
            continue
        detail = result.stderr.strip() or result.stdout.strip()
        if "No such image" in detail or "No such object" in detail:
            missing.append(image)
            continue
        raise DockerError(
            "inspect workload image failed: "
            + (detail or "Docker CLI returned no error output")
        )
    return tuple(missing)


def start_environment_containers(
    workload: Workload,
    attempt_id: str,
    *,
    mcp_bundle: Path | None = None,
) -> tuple[RunningContainer, ...]:
    """Start all environment containers declared by a workload.

    Start containers in declaration order. If startup fails, attempt to stop every
    container already started by this call.

    Args:
        workload: Validated workload.
        attempt_id: Stable ID for the current benchmark attempt.
        mcp_bundle: Prepared architecture MCP bundle, mounted read-only in every
            task node when provided.

    Returns:
        Running containers in workload declaration order.

    Raises:
        DockerError: The attempt ID is invalid, the Docker CLI is unavailable,
            or any container fails to start.
    """

    if not ATTEMPT_ID_PATTERN.fullmatch(attempt_id):
        raise DockerError(
            f"invalid attempt ID: {attempt_id}",
        )

    mounts: list[str] = []
    if mcp_bundle is not None:
        source = Path(mcp_bundle).resolve()
        if not source.is_dir() or "," in str(source):
            raise DockerError("MCP bundle mount must be an existing directory without commas")
        mounts = ["--mount", f"type=bind,source={source},target={MCP_MOUNT_PATH},readonly"]

    started: list[RunningContainer] = []

    try:
        for node in workload.environments:
            name = _container_name(
                attempt_id,
                node.id,
            )
            result = _run_docker(
                [
                    "run",
                    "--detach",
                    "--rm",
                    "--init",
                    "--name",
                    name,
                    "--log-driver",
                    "json-file",
                    "--log-opt",
                    "max-size=20m",
                    "--log-opt",
                    "max-file=3",
                    "--network",
                    node.network,
                    "--label",
                    "agbench.role=workload",
                    "--label",
                    (
                        "agbench.attempt_id="
                        f"{attempt_id}"
                    ),
                    "--label",
                    (
                        "agbench.task_id="
                        f"{workload.id}"
                    ),
                    "--label",
                    (
                        "agbench.node_id="
                        f"{node.id}"
                    ),
                    *mounts,
                    node.image,
                ],
                f"start container for node {node.id}",
            )

            container = RunningContainer(
                node_id=node.id,
                name=name,
                container_id=result.stdout.strip(),
            )
            started.append(container)

            if not container.container_id:
                raise DockerError(
                    "docker run returned an empty "
                    "container ID for node "
                    f"{node.id}",
                )
    except DockerError as error:
        cleanup_failures = _best_effort_stop(
            started
        )

        for failure in cleanup_failures:
            error.add_note(
                f"cleanup failure: {failure}"
            )

        raise

    return tuple(started)


def stop_environment_containers(
    containers: tuple[RunningContainer, ...],
) -> None:
    """Stop and remove the environment containers created by an attempt.

    Stop containers in reverse startup order. Docker removes each stopped container
    because it was started with `--rm`.

    Args:
        containers: Handles returned by `start_environment_containers()`.

    Raises:
        DockerError: One or more containers cannot be stopped. Continue processing
            the remaining containers even if an individual stop fails.
    """

    failures = _best_effort_stop(
        list(containers)
    )

    if failures:
        detail = "\n".join(failures)
        raise DockerError(
            "one or more containers could not be stopped:\n"
            f"{detail}",
        )


def inspect_container_state(
    containers: tuple[RunningContainer, ...],
) -> tuple[ContainerStateSnapshot, ...]:
    """Read writable-layer sizes for running workload containers.

    Call after the Agent finishes and before injecting the Verifier payload, so
    private tests and Verifier logs do not affect the persistent correctness state
    footprint.

    Args:
        containers: Running environment container handles.

    Returns:
        State snapshots in container order.

    Raises:
        DockerError: Docker inspect fails or returns invalid size metadata.
    """

    snapshots: list[ContainerStateSnapshot] = []
    for container in containers:
        result = _run_docker(
            ["inspect", "--size", container.name],
            f"inspect state for {container.name}",
        )
        try:
            document = json.loads(result.stdout)
            size = document[0]["SizeRw"]
        except (json.JSONDecodeError, IndexError, KeyError, TypeError) as error:
            raise DockerError(
                f"invalid state metadata for {container.name}"
            ) from error
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise DockerError(
                f"invalid writable-layer size for {container.name}: {size}"
            )
        snapshots.append(
            ContainerStateSnapshot(
                node_id=container.node_id,
                writable_layer_bytes=size,
            )
        )
    return tuple(snapshots)


def container_name_mapping(
    containers: tuple[RunningContainer, ...],
) -> dict[str, str]:
    """Create the container mapping used by runtime MCP configuration.

    Args:
        containers: Running environment container handles.

    Returns:
        A mapping from node IDs to Docker container names.

    Raises:
        DockerError: The input contains duplicate node IDs.
    """

    mapping: dict[str, str] = {}

    for container in containers:
        if container.node_id in mapping:
            raise DockerError(
                "duplicate running container node: "
                f"{container.node_id}",
            )

        mapping[container.node_id] = (
            container.name
        )

    return mapping
