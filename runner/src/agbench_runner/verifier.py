"""Execute the Harbor-compatible shared Verifier in an Agent environment node."""

from dataclasses import dataclass
import math
from pathlib import Path

from agbench_runner.artifacts import collect_verifier_artifacts

from agbench_runner.docker import (
    ContainerCommandTimeout,
    DockerError,
    RunningContainer,
    download_directory_contents,
    execute_container_command,
    upload_directory_contents,
    upload_file,
)
from agbench_runner.events import (
    EventSource,
    EventWriter,
)
from agbench_runner.workload import Workload


DEFAULT_VERIFIER_TIMEOUT = 60.0
CONTAINER_TESTS_DIRECTORY = "/tests"
CONTAINER_FINAL_RESPONSE_PATH = (
    "/logs/agent/final-response.txt"
)
CONTAINER_VERIFIER_LOG_DIRECTORY = "/logs/verifier"
CONTAINER_REWARD_PATH = "/logs/verifier/reward.txt"
CONTAINER_VERIFIER_COMMAND = ("/tests/test.sh",)
CONTAINER_PERMISSION_COMMAND = (
    "/bin/sh",
    "-c",
    (
        "chmod -R a+rX /tests /logs/agent "
        "&& chmod a+rwx /logs/agent /logs/verifier "
        "&& chmod a+x /tests/test.sh"
    ),
)
CONTAINER_PREPARE_COMMAND = (
    "/bin/sh",
    "-c",
    (
        "rm -rf /tests /logs/agent /logs/verifier "
        "&& mkdir -p /tests /logs/agent /logs/verifier"
    ),
)


class VerifierError(RuntimeError):
    """Indicate a shared Verifier protocol or execution failure."""


@dataclass(frozen=True, slots=True)
class VerifierResult:
    """Store the result of a valid shared Verifier execution."""

    reward: float
    exit_code: int
    final_response_path: Path
    reward_path: Path
    stdout_path: Path
    stderr_path: Path


def _write_exclusive_text(
    path: Path,
    content: str,
) -> None:
    try:
        with path.open(
            mode="x",
            encoding="utf-8",
        ) as stream:
            stream.write(content)
    except FileExistsError as error:
        raise VerifierError(
            f"artifact already exists: {path}",
        ) from error
    except OSError as error:
        raise VerifierError(
            f"cannot write artifact: {path}",
        ) from error


def _write_output(
    stdout_path: Path,
    stderr_path: Path,
    stdout: str,
    stderr: str,
) -> None:
    try:
        stdout_path.write_text(
            stdout,
            encoding="utf-8",
        )
        stderr_path.write_text(
            stderr,
            encoding="utf-8",
        )
    except OSError as error:
        raise VerifierError(
            "cannot write Verifier output artifacts",
        ) from error


def _parse_reward(
    reward_path: Path,
) -> float:
    if not reward_path.is_file():
        raise VerifierError(
            "Verifier did not produce reward: "
            f"{CONTAINER_REWARD_PATH}",
        )

    try:
        raw_reward = reward_path.read_text(
            encoding="utf-8"
        ).strip()
        reward = float(raw_reward)
    except (OSError, ValueError) as error:
        raise VerifierError(
            "Verifier produced an invalid reward",
        ) from error

    if (
        not math.isfinite(reward)
        or reward < 0
        or reward > 1
    ):
        raise VerifierError(
            "Verifier reward must be a finite "
            "number between 0 and 1",
        )

    return reward


def _select_container(
    workload: Workload,
    containers: tuple[RunningContainer, ...],
) -> RunningContainer:
    matches = [
        container
        for container in containers
        if container.node_id == workload.verifier.node
    ]

    if len(matches) != 1:
        raise VerifierError(
            "Verifier target must resolve to exactly one "
            f"running container: {workload.verifier.node}",
        )

    return matches[0]


def _record_failure(
    event_writer: EventWriter,
    *,
    stage: str,
    message: str,
    exit_code: int | None = None,
) -> None:
    event: dict[str, object] = {
        "type": "runner.failure",
        "stage": stage,
        "message": message,
    }

    if exit_code is not None:
        event["exit_code"] = exit_code

    event_writer.record(
        EventSource(kind="runner"),
        event,
    )


def run_verifier(
    workload: Workload,
    containers: tuple[RunningContainer, ...],
    attempt_directory: str | Path,
    final_text: str,
    event_writer: EventWriter,
    *,
    timeout: float = DEFAULT_VERIFIER_TIMEOUT,
) -> VerifierResult:
    """Inject and execute the private Verifier in the target Agent container.

    Args:
        workload: Validated workload containing `tests/test.sh`.
        containers: All running environment containers for the current attempt.
        attempt_directory: Current attempt artifact directory.
        final_text: Authoritative assistant text extracted by Pi RPC.
        event_writer: Open attempt EventWriter.
        timeout: Host-side hard timeout in seconds for `/tests/test.sh`.

    Returns:
        Reward, exit code, and artifact paths downloaded to the host.

    Raises:
        VerifierError: The target node, artifact, container execution, or reward
            protocol is invalid.
    """

    if timeout <= 0:
        raise VerifierError(
            "Verifier timeout must be positive",
        )

    if not isinstance(final_text, str):
        raise VerifierError(
            "final response must be a string",
        )

    attempt_path = Path(
        attempt_directory
    ).resolve()

    if not attempt_path.is_dir():
        raise VerifierError(
            "attempt directory does not exist: "
            f"{attempt_path}",
        )

    tests_path = workload.root / "tests"
    container = _select_container(
        workload,
        containers,
    )
    final_response_path = (
        attempt_path / "final-response.txt"
    )
    verifier_directory = attempt_path / "verifier"
    reward_path = verifier_directory / "reward.txt"
    stdout_path = verifier_directory / "stdout.log"
    stderr_path = verifier_directory / "stderr.log"

    try:
        verifier_directory.mkdir()
    except FileExistsError as error:
        raise VerifierError(
            "Verifier artifact directory already exists: "
            f"{verifier_directory}",
        ) from error
    except OSError as error:
        raise VerifierError(
            "cannot create Verifier artifact directory: "
            f"{verifier_directory}",
        ) from error

    _write_exclusive_text(
        final_response_path,
        final_text,
    )

    runner_source = EventSource(kind="runner")
    event_writer.record(
        runner_source,
        {
            "type": "runner.verifier_start",
            "node_id": container.node_id,
            "container": container.name,
            "command": list(
                CONTAINER_VERIFIER_COMMAND
            ),
        },
    )

    try:
        prepared = execute_container_command(
            container,
            CONTAINER_PREPARE_COMMAND,
            user="root",
        )

        if prepared.exit_code != 0:
            _write_output(
                stdout_path,
                stderr_path,
                prepared.stdout,
                prepared.stderr,
            )
            message = (
                "cannot prepare shared Verifier paths"
            )
            _record_failure(
                event_writer,
                stage="verifier_setup",
                message=message,
                exit_code=prepared.exit_code,
            )
            raise VerifierError(message)

        upload_directory_contents(
            container,
            tests_path,
            CONTAINER_TESTS_DIRECTORY,
        )
        upload_file(
            container,
            final_response_path,
            CONTAINER_FINAL_RESPONSE_PATH,
        )
        permissions = execute_container_command(
            container,
            CONTAINER_PERMISSION_COMMAND,
            user="root",
        )

        if permissions.exit_code != 0:
            _write_output(
                stdout_path,
                stderr_path,
                permissions.stdout,
                permissions.stderr,
            )
            message = (
                "cannot make shared Verifier executable"
            )
            _record_failure(
                event_writer,
                stage="verifier_setup",
                message=message,
                exit_code=permissions.exit_code,
            )
            raise VerifierError(message)

        try:
            completed = execute_container_command(
                container,
                CONTAINER_VERIFIER_COMMAND,
                environment={
                    "AGBENCH_FINAL_RESPONSE_PATH": (
                        CONTAINER_FINAL_RESPONSE_PATH
                    ),
                    "AGBENCH_VERIFIER_LOG_DIR": (
                        CONTAINER_VERIFIER_LOG_DIRECTORY
                    ),
                },
                timeout=timeout,
            )
        except ContainerCommandTimeout as error:
            _write_output(
                stdout_path,
                stderr_path,
                error.stdout,
                error.stderr,
            )
            _record_failure(
                event_writer,
                stage="verifier_timeout",
                message="Verifier execution timed out",
            )
            raise VerifierError(
                "Verifier execution timed out",
            ) from error

        download_directory_contents(
            container,
            CONTAINER_VERIFIER_LOG_DIRECTORY,
            verifier_directory,
        )
    except VerifierError:
        raise
    except DockerError as error:
        message = (
            "shared Verifier container operation failed: "
            f"{error}"
        )
        _record_failure(
            event_writer,
            stage="verifier_container",
            message=message,
        )
        raise VerifierError(message) from error
    finally:
        # Collect diagnostics before container cleanup without replacing the original reward or exception.
        try:
            artifact_report = collect_verifier_artifacts(container, attempt_path)
            event_writer.record(runner_source, {
                "type": "runner.artifacts_collected",
                "phase": "verifier", "status": artifact_report["status"],
                "manifest": "artifacts-manifest.json",
            })
        except Exception as error:
            try:
                event_writer.record(runner_source, {
                    "type": "runner.artifacts_collection_failed", "message": str(error),
                })
            except Exception:
                # Preserve the primary result even when the diagnostic event sink fails.
                pass

    _write_output(
        stdout_path,
        stderr_path,
        completed.stdout,
        completed.stderr,
    )

    try:
        reward = _parse_reward(reward_path)
    except VerifierError as error:
        _record_failure(
            event_writer,
            stage="verifier_protocol",
            message=str(error),
            exit_code=completed.exit_code,
        )
        raise

    event_writer.record(
        runner_source,
        {
            "type": "runner.verifier_end",
            "node_id": container.node_id,
            "exit_code": completed.exit_code,
            "reward": reward,
        },
    )

    return VerifierResult(
        reward=reward,
        exit_code=completed.exit_code,
        final_response_path=final_response_path,
        reward_path=reward_path,
        stdout_path=stdout_path,
        stderr_path=stderr_path,
    )
