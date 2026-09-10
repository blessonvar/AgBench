"""Manage the Docker container lifecycle of the Agent application under test."""

from dataclasses import dataclass
from pathlib import Path
import subprocess

from agbench_runner.agent import AgentConfig
from agbench_runner.docker import DockerError
from agbench_runner.events import ATTEMPT_ID_PATTERN


CONTAINER_RUNTIME_DIRECTORY = "/run/agbench/runtime"
CONTAINER_MCP_CONFIG = (
    f"{CONTAINER_RUNTIME_DIRECTORY}/mcp-nodes.json"
)
CONTAINER_BENCHMARK_EXTENSION = (
    "/opt/agbench/runtime/pi/mcp-adapter/src/extension.ts"
)
CONTAINER_PI_WRAPPER = (
    "/opt/agbench/runtime/pi/container/pi-wrapper.mjs"
)
@dataclass(frozen=True, slots=True)
class RunningAgentContainer:
    """Store the Agent container identity and RPC attach command."""

    name: str
    container_id: str
    attach_command: tuple[str, ...]


def _run_docker(
    arguments: list[str],
    operation: str,
) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            ["docker", *arguments],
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
        raise DockerError(f"{operation} failed: {detail}")

    return result


def _container_name(attempt_id: str) -> str:
    return f"agbench-{attempt_id}-agent"


def create_agent_container(
    agent: AgentConfig,
    attempt_id: str,
    runtime_directory: str | Path,
    pi_command: tuple[str, ...],
    selected_model: str | None,
) -> RunningAgentContainer:
    """Create an Agent container without starting it.

    Args:
        agent: Agent declaration with a validated container runtime.
        attempt_id: Current benchmark attempt identity.
        runtime_directory: Host directory containing MCP config and the Unix socket.
        pi_command: Pi RPC argv with Runner restrictions applied.
        selected_model: Parent model selector for this attempt.

    Returns:
        The container identity and attach command for `PiRpcProcess`.

    Raises:
        DockerError: Inputs are invalid or Docker cannot create the container.
    """

    if not ATTEMPT_ID_PATTERN.fullmatch(attempt_id):
        raise DockerError(f"invalid attempt ID: {attempt_id}")
    if not pi_command:
        raise DockerError("Pi command must not be empty")

    runtime_path = Path(runtime_directory).resolve()
    config_path = runtime_path / "mcp-nodes.json"
    if not runtime_path.is_dir():
        raise DockerError(
            f"Agent runtime directory does not exist: {runtime_path}"
        )
    if not config_path.is_file():
        raise DockerError(
            f"MCP configuration does not exist: {config_path}"
        )

    name = _container_name(attempt_id)
    arguments = [
        "create",
        "--interactive",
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
        agent.runtime.network,
        "--workdir",
        agent.runtime.working_directory,
        "--label",
        f"agbench.attempt_id={attempt_id}",
        "--label",
        f"agbench.agent_id={agent.id}",
        "--label",
        "agbench.role=agent",
        "--mount",
        (
            f"type=bind,source={runtime_path},"
            f"target={CONTAINER_RUNTIME_DIRECTORY},readonly"
        ),
        "--env",
        f"AGBENCH_MCP_NODES_FILE={CONTAINER_MCP_CONFIG}",
        "--env",
        f"AGBENCH_PI_STARTUP_DEADLINE_FILE={CONTAINER_RUNTIME_DIRECTORY}/pi-startup.json",
        "--env",
        (
            "AGBENCH_MCP_EXTENSION_FILE="
            f"{CONTAINER_BENCHMARK_EXTENSION}"
        ),
    ]

    for key, value in agent.runtime.environment:
        arguments.extend(["--env", f"{key}={value}"])
    if selected_model is not None:
        arguments.extend(
            ["--env", f"AGBENCH_AGENT_MODEL={selected_model}"]
        )
    for name_to_inherit in agent.runtime.inherit_environment:
        arguments.extend(["--env", name_to_inherit])

    arguments.extend(
        [
            agent.runtime.image,
            "node",
            CONTAINER_PI_WRAPPER,
            "--",
            *pi_command,
        ]
    )

    result = _run_docker(arguments, "create Agent container")
    container_id = result.stdout.strip()

    if not container_id:
        try:
            _run_docker(
                ["rm", "--force", name],
                "remove invalid Agent container",
            )
        except DockerError:
            pass
        raise DockerError(
            "docker create returned an empty Agent container ID"
        )

    return RunningAgentContainer(
        name=name,
        container_id=container_id,
        attach_command=(
            "docker",
            "start",
            "--attach",
            "--interactive",
            name,
        ),
    )


def remove_agent_container(
    container: RunningAgentContainer,
) -> None:
    """Force-stop and remove an Agent container.

    Args:
        container: Handle returned by `create_agent_container()`.

    Raises:
        DockerError: Docker cannot remove the container.
    """

    _run_docker(
        ["rm", "--force", container.name],
        f"remove Agent container {container.name}",
    )
