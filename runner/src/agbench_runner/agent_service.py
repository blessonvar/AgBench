"""Manage long-running Agent service containers and per-attempt workers."""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import subprocess

from agbench_runner.agent import AgentConfig
from agbench_runner.agent_container import (
    CONTAINER_BENCHMARK_EXTENSION,
    CONTAINER_PI_WRAPPER,
)
from agbench_runner.docker import DockerError
from agbench_runner.events import ATTEMPT_ID_PATTERN


CONTAINER_SERVICE_RUNTIME_ROOT = "/run/agbench/attempts"
CONTAINER_PI_SERVICE = (
    "/opt/agbench/runtime/pi/container/pi-service.mjs"
)


@dataclass(frozen=True, slots=True)
class RunningAgentService:
    """Store a running Agent service with a matching configuration."""

    name: str
    container_id: str
    agent_id: str
    fingerprint: str
    runtime_root: Path
    mcp_image_id: str


def _run_docker(
    arguments: list[str],
    operation: str,
    *,
    allow_missing: bool = False,
) -> subprocess.CompletedProcess[str] | None:
    try:
        result = subprocess.run(
            ["docker", *arguments],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as error:
        raise DockerError("Docker CLI is not available") from error
    except OSError as error:
        raise DockerError(
            f"cannot execute Docker CLI during {operation}"
        ) from error

    if result.returncode == 0:
        return result

    detail = (
        result.stderr.strip()
        or result.stdout.strip()
        or "Docker CLI returned no error output"
    )
    if allow_missing and (
        "No such object" in detail
        or "No such container" in detail
    ):
        return None
    raise DockerError(f"{operation} failed: {detail}")


def agent_service_name(agent: AgentConfig) -> str:
    """Return the stable service container name for an Agent declaration."""

    return f"agbench-agent-service-{agent.id}"


def _image_id(image: str) -> str:
    result = _run_docker(
        ["image", "inspect", "--format", "{{.Id}}", image],
        f"inspect Agent image {image}",
    )
    assert result is not None
    image_id = result.stdout.strip()
    if not image_id:
        raise DockerError(
            f"Docker returned an empty image ID for {image}"
        )
    return image_id


def agent_service_fingerprint(
    agent: AgentConfig,
    image_id: str,
    mcp_image_id: str,
) -> str:
    """Hash the Agent service configuration without credential values.

    Args:
        agent: Validated Agent declaration.
        image_id: Immutable image ID resolved by Docker.
        mcp_image_id: Immutable architecture MCP image ID resolved by Docker.

    Returns:
        A SHA-256 hex digest suitable for Docker label comparisons.
    """

    document = {
        "schema_version": 2,
        "agent_id": agent.id,
        "model": agent.model,
        "image_id": image_id,
        "mcp": {
            "image": agent.mcp.image,
            "image_id": mcp_image_id,
            "bundle_path": agent.mcp.bundle_path,
            "command": agent.mcp.command,
            "tools": agent.mcp.tools,
        },
        "working_directory": agent.runtime.working_directory,
        "command": agent.runtime.command,
        "extensions": agent.runtime.extensions,
        "environment": agent.runtime.environment,
        "inherit_environment": agent.runtime.inherit_environment,
        "network": agent.runtime.network,
    }
    encoded = json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def inspect_agent_service(
    agent: AgentConfig,
) -> RunningAgentService | None:
    """Read and validate the running service for the current Agent.

    Returns:
        `None` if the service is absent, or a handle if it exists and matches.

    Raises:
        DockerError: The service exists but is stopped or its configuration differs.
    """

    name = agent_service_name(agent)
    result = _run_docker(
        ["container", "inspect", name],
        f"inspect Agent service {name}",
        allow_missing=True,
    )
    if result is None:
        return None

    try:
        document = json.loads(result.stdout)[0]
        labels = document["Config"]["Labels"] or {}
        running = document["State"]["Running"]
        container_id = document["Id"]
        mounts = document["Mounts"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
        raise DockerError(
            f"Agent service inspect output is invalid: {name}"
        ) from error

    if not running:
        raise DockerError(
            f"Agent service is not running: {name}; stop and restart it"
        )
    image_id = _image_id(agent.runtime.image)
    mcp_image_id = _image_id(agent.mcp.image)
    expected_fingerprint = agent_service_fingerprint(
        agent, image_id, mcp_image_id,
    )
    if (
        labels.get("agbench.role") != "agent-service"
        or labels.get("agbench.agent_id") != agent.id
        or labels.get("agbench.agent_fingerprint")
        != expected_fingerprint
        or document.get("Image") != image_id
    ):
        raise DockerError(
            f"Agent service configuration does not match {agent.id}; "
            "stop and restart it"
        )

    runtime_sources = [
        mount.get("Source")
        for mount in mounts
        if mount.get("Destination") == CONTAINER_SERVICE_RUNTIME_ROOT
        and mount.get("RW") is False
    ]
    if len(runtime_sources) != 1 or not isinstance(
        runtime_sources[0], str
    ):
        raise DockerError(
            f"Agent service runtime mount is invalid: {name}"
        )

    return RunningAgentService(
        name=name,
        container_id=container_id,
        agent_id=agent.id,
        fingerprint=expected_fingerprint,
        runtime_root=Path(runtime_sources[0]).resolve(),
        mcp_image_id=mcp_image_id,
    )


def start_agent_service(
    agent: AgentConfig,
    runtime_root: str | Path,
) -> RunningAgentService:
    """Create and start a long-running Agent service container.

    Args:
        agent: Agent declaration used by the service.
        runtime_root: Host root for per-attempt operational runtime files.

    Returns:
        A validated handle to the running service.

    Raises:
        DockerError: The service exists, the image is invalid, or Docker startup fails.
    """

    resolved_runtime_root = Path(runtime_root).resolve()
    try:
        resolved_runtime_root.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise DockerError(
            f"cannot create Agent service runtime root: "
            f"{resolved_runtime_root}"
        ) from error
    if inspect_agent_service(agent) is not None:
        raise DockerError(
            f"Agent service already exists: {agent_service_name(agent)}"
        )

    image_id = _image_id(agent.runtime.image)
    fingerprint = agent_service_fingerprint(
        agent, image_id, _image_id(agent.mcp.image),
    )
    name = agent_service_name(agent)
    arguments = [
        "run",
        "--detach",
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
        "agbench.role=agent-service",
        "--label",
        f"agbench.agent_id={agent.id}",
        "--label",
        f"agbench.agent_fingerprint={fingerprint}",
        "--mount",
        (
            f"type=bind,source={resolved_runtime_root},"
            f"target={CONTAINER_SERVICE_RUNTIME_ROOT},readonly"
        ),
    ]
    for key, value in agent.runtime.environment:
        arguments.extend(["--env", f"{key}={value}"])
    for name_to_inherit in agent.runtime.inherit_environment:
        arguments.extend(["--env", name_to_inherit])
    arguments.extend(
        [
            agent.runtime.image,
            "node",
            CONTAINER_PI_SERVICE,
        ]
    )
    _run_docker(arguments, f"start Agent service {name}")
    service = inspect_agent_service(agent)
    if service is None:
        raise DockerError(
            f"Agent service disappeared after startup: {name}"
        )
    return service


def stop_agent_service(agent: AgentConfig) -> None:
    """Force-stop and remove an Agent service container."""

    name = agent_service_name(agent)
    _run_docker(
        ["rm", "--force", name],
        f"stop Agent service {name}",
    )


def create_agent_service_worker_command(
    service: RunningAgentService,
    agent: AgentConfig,
    attempt_id: str,
    pi_command: tuple[str, ...],
    selected_model: str | None,
) -> tuple[str, ...]:
    """Construct `docker exec` argv for an independent Pi worker in a long-running service."""

    if service.agent_id != agent.id:
        raise DockerError("Agent service does not match Agent declaration")
    if not ATTEMPT_ID_PATTERN.fullmatch(attempt_id):
        raise DockerError(f"invalid attempt ID: {attempt_id}")
    if not pi_command:
        raise DockerError("Pi command must not be empty")

    attempt_runtime = (
        f"{CONTAINER_SERVICE_RUNTIME_ROOT}/{attempt_id}"
    )
    command = [
        "docker",
        "exec",
        "--interactive",
        "--workdir",
        agent.runtime.working_directory,
        "--env",
        f"AGBENCH_ATTEMPT_ID={attempt_id}",
        "--env",
        f"AGBENCH_PI_STARTUP_DEADLINE_FILE={attempt_runtime}/pi-startup.json",
        "--env",
        (
            "AGBENCH_MCP_NODES_FILE="
            f"{attempt_runtime}/mcp-nodes.json"
        ),
        "--env",
        (
            "AGBENCH_MCP_EXTENSION_FILE="
            f"{CONTAINER_BENCHMARK_EXTENSION}"
        ),
    ]
    if selected_model is not None:
        command.extend(
            ["--env", f"AGBENCH_AGENT_MODEL={selected_model}"]
        )
    command.extend(
        [
            service.name,
            "node",
            CONTAINER_PI_WRAPPER,
            "--",
            *pi_command,
        ]
    )
    return tuple(command)
