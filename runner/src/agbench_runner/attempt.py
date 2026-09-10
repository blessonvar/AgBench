"""Orchestrate a benchmark attempt for a workload and Agent application."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from agbench_runner.agent import (
    AgentConfig,
    build_pi_rpc_command,
)
from agbench_runner.agent_container import (
    CONTAINER_BENCHMARK_EXTENSION,
    RunningAgentContainer,
    create_agent_container,
    remove_agent_container,
)
from agbench_runner.agent_service import (
    RunningAgentService,
    create_agent_service_worker_command,
    inspect_agent_service,
)
from agbench_runner.docker import (
    RunningContainer,
    build_environment_images,
    container_name_mapping,
    inspect_container_state,
    start_environment_containers,
    stop_environment_containers,
)
from agbench_runner.events import (
    ATTEMPT_ID_PATTERN,
    EventSource,
    EventWriter,
)
from agbench_runner.mcp_gateway import (
    McpGateway,
    create_mcp_gateway_routes,
)
from agbench_runner.mcp_bundle import PreparedMcpBundle, prepare_mcp_bundle
from agbench_runner.metrics import MetricsError, write_metrics
from agbench_runner.pi_rpc import (
    DEFAULT_RUN_TIMEOUT,
    DEFAULT_STARTUP_TIMEOUT,
    PiRpcProcess,
)
from agbench_runner.runtime_config import (
    create_runtime_mcp_config,
    write_runtime_mcp_config,
)
from agbench_runner.verifier import run_verifier
from agbench_runner.workload import Workload


AttemptStatus = Literal["completed", "failed"]
AgentMode = Literal["ephemeral", "service"]


class AttemptError(RuntimeError):
    """Indicate invalid attempt inputs or artifact lifecycle."""


@dataclass(frozen=True, slots=True)
class AttemptResult:
    """Store the result of a terminal benchmark attempt."""

    attempt_id: str
    status: AttemptStatus
    reward: float | None
    attempt_directory: Path
    final_response: str | None


def _write_attempt_document(
    output_path: Path,
    *,
    attempt_id: str,
    workload: Workload,
    agent: AgentConfig,
    status: AttemptStatus,
    reward: float | None,
    model: str | None,
    agent_mode: AgentMode,
    failure: BaseException | None,
) -> None:
    document: dict[str, object] = {
        "schema_version": 1,
        "attempt_id": attempt_id,
        "workload_id": workload.id,
        "agent_id": agent.id,
        "status": status,
        "reward": reward,
        "model": model,
        "agent_mode": agent_mode,
        "startup_timeout_seconds": DEFAULT_STARTUP_TIMEOUT,
        "failure": None,
    }

    if failure is not None:
        document["failure"] = {
            "type": type(failure).__name__,
            "message": str(failure),
            "notes": list(
                getattr(failure, "__notes__", ())
            ),
        }

    try:
        with output_path.open(
            mode="x",
            encoding="utf-8",
        ) as stream:
            json.dump(
                document,
                stream,
                indent=2,
                ensure_ascii=False,
            )
            stream.write("\n")
    except FileExistsError as error:
        raise AttemptError(
            f"attempt artifact already exists: {output_path}",
        ) from error
    except OSError as error:
        raise AttemptError(
            f"cannot write attempt artifact: {output_path}",
        ) from error


def _read_instruction(workload: Workload) -> str:
    try:
        instruction = workload.instruction_path.read_text(
            encoding="utf-8",
        )
    except OSError as error:
        raise AttemptError(
            "cannot read workload instruction: "
            f"{workload.instruction_path}",
        ) from error

    if not instruction.strip():
        raise AttemptError(
            "workload instruction must not be empty",
        )

    return instruction


def _write_attempt_metrics(
    attempt_path: Path,
    failure: BaseException | None = None,
) -> None:
    """Generate derived metrics without replacing an attempt failure with a metrics error."""

    try:
        write_metrics(
            attempt_path / "events.jsonl",
            attempt_path / "metrics.json",
        )
    except MetricsError as error:
        if failure is not None:
            failure.add_note(f"metrics generation failure: {error}")
            return
        raise AttemptError(f"cannot generate attempt metrics: {error}") from error


async def run_attempt(
    workload: Workload,
    agent: AgentConfig,
    attempt_id: str,
    runs_directory: str | Path,
    benchmark_extension: str | Path,
    *,
    build: bool = False,
    model: str | None = None,
    timeout: float | None = DEFAULT_RUN_TIMEOUT,
    verifier_timeout: float = 60.0,
    agent_mode: AgentMode = "ephemeral",
    prepared_mcp_bundle: PreparedMcpBundle | None = None,
) -> AttemptResult:
    """Execute a complete workload and Agent benchmark attempt.

    Args:
        workload: Validated workload declaration.
        agent: Validated Agent declaration.
        attempt_id: Unique ID for this attempt.
        runs_directory: Parent path for attempt directories.
        benchmark_extension: Runner-controlled Workspace MCP extension.
        build: Whether to build workload images before starting containers.
        model: Optional Pi model selector override.
        timeout: Agent prompt hard timeout in seconds; `None` disables the deadline.
        verifier_timeout: Verifier hard timeout in seconds.
        agent_mode: Use a per-attempt container or long-running service worker.
        prepared_mcp_bundle: Optional warmed bundle matching this Agent MCP declaration.

    Returns:
        Terminal status, reward, and artifact location.

    Raises:
        AttemptError: The attempt ID, path, or artifact lifecycle is invalid.
        AgentConfigError: Pi command construction fails.
        DockerError: The image or container lifecycle fails.
        PiRpcError: Agent RPC execution fails.
        VerifierError: Verifier execution or its protocol fails.
    """

    if not ATTEMPT_ID_PATTERN.fullmatch(attempt_id):
        raise AttemptError(
            f"invalid attempt ID: {attempt_id}",
        )

    if timeout is not None and timeout <= 0:
        raise AttemptError(
            "Agent timeout must be positive",
        )

    if verifier_timeout <= 0:
        raise AttemptError(
            "Verifier timeout must be positive",
        )
    if agent_mode not in {"ephemeral", "service"}:
        raise AttemptError(f"invalid Agent mode: {agent_mode}")

    benchmark_extension_path = Path(benchmark_extension).resolve()
    if not benchmark_extension_path.is_file():
        raise AttemptError(
            "benchmark extension does not exist: "
            f"{benchmark_extension_path}"
        )
    selected_model = model if model is not None else agent.model
    command = build_pi_rpc_command(
        agent,
        CONTAINER_BENCHMARK_EXTENSION,
        model=model,
    )
    instruction = _read_instruction(workload)
    runs_path = Path(runs_directory).resolve()

    try:
        runs_path.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise AttemptError(
            f"cannot create runs directory: {runs_path}",
        ) from error

    attempt_path = runs_path / attempt_id

    try:
        attempt_path.mkdir()
    except FileExistsError as error:
        raise AttemptError(
            "attempt directory already exists: "
            f"{attempt_path}",
        ) from error
    except OSError as error:
        raise AttemptError(
            "cannot create attempt directory: "
            f"{attempt_path}",
        ) from error

    runner_source = EventSource(kind="runner")
    containers: tuple[RunningContainer, ...] = ()
    agent_container: RunningAgentContainer | None = None
    final_response: str | None = None
    reward: float | None = None
    agent_service: RunningAgentService | None = None
    service_attempt_runtime: Path | None = None

    with EventWriter(
        attempt_id=attempt_id,
        output_path=attempt_path / "events.jsonl",
    ) as event_writer:
        event_writer.record(
            runner_source,
            {
                "type": "runner.attempt_start",
                "workload_id": workload.id,
                "agent_id": agent.id,
                "build": build,
                "model": selected_model,
                "agent_mode": agent_mode,
                "agent_timeout_seconds": timeout,
                "startup_timeout_seconds": DEFAULT_STARTUP_TIMEOUT,
            },
        )

        try:
            if agent_mode == "service":
                agent_service = inspect_agent_service(agent)
                if agent_service is None:
                    raise AttemptError(
                        f"Agent service is not running for {agent.id}; "
                        "start it before using service mode"
                    )
                event_writer.record(
                    runner_source,
                    {
                        "type": "runner.agent_service_ready",
                        "name": agent_service.name,
                        "container_id": agent_service.container_id,
                    },
                )

            if build:
                event_writer.record(
                    runner_source,
                    {"type": "runner.image_build_start"},
                )
                build_environment_images(workload)
                event_writer.record(
                    runner_source,
                    {"type": "runner.image_build_end"},
                )

            bundle = prepared_mcp_bundle
            if bundle is None:
                bundle = prepare_mcp_bundle(agent.mcp, runs_path.parent / "cache" / "mcp")
            if bundle.mcp != agent.mcp:
                raise AttemptError("Prepared MCP bundle does not match Agent declaration")
            if agent_service is not None and bundle.image_id != agent_service.mcp_image_id:
                raise AttemptError("Prepared MCP image differs from running Agent service; recreate the matching service")
            with (attempt_path / "mcp-deployment.json").open("x", encoding="utf-8") as stream:
                json.dump(bundle.to_document(), stream, indent=2)
                stream.write("\n")
            event_writer.record(
                runner_source,
                {"type": "runner.mcp_bundle_ready", **bundle.to_document()},
            )
            event_writer.record(
                runner_source,
                {"type": "runner.environment_start"},
            )
            containers = start_environment_containers(
                workload,
                attempt_id,
                mcp_bundle=bundle.directory,
            )
            event_writer.record(
                runner_source,
                {
                    "type": "runner.environment_ready",
                    "containers": [
                        {
                            "node_id": container.node_id,
                            "name": container.name,
                            "container_id": (
                                container.container_id
                            ),
                        }
                        for container in containers
                    ],
                },
            )

            artifact_runtime_directory = attempt_path / "runtime"
            artifact_runtime_directory.mkdir()
            if agent_service is None:
                runtime_directory = artifact_runtime_directory
                container_gateway_socket = (
                    "/run/agbench/runtime/mcp-gateway.sock"
                )
            else:
                service_attempt_runtime = (
                    agent_service.runtime_root / attempt_id
                )
                try:
                    service_attempt_runtime.mkdir()
                except FileExistsError as error:
                    raise AttemptError(
                        "Agent service attempt runtime already exists: "
                        f"{service_attempt_runtime}"
                    ) from error
                runtime_directory = service_attempt_runtime
                container_gateway_socket = (
                    "/run/agbench/attempts/"
                    f"{attempt_id}/mcp-gateway.sock"
                )
            gateway_routes = create_mcp_gateway_routes(
                workload,
                agent,
                container_name_mapping(containers),
            )
            gateway = McpGateway(
                runtime_directory / "mcp-gateway.sock",
                gateway_routes,
            )
            event_writer.record(
                runner_source,
                {"type": "runner.mcp_gateway_start"},
            )
            async with gateway:
                event_writer.record(
                    runner_source,
                    {"type": "runner.mcp_gateway_ready"},
                )
                runtime_config = create_runtime_mcp_config(
                    workload,
                    agent,
                    container_gateway_socket,
                    gateway.token,
                )
                write_runtime_mcp_config(
                    runtime_config,
                    runtime_directory / "mcp-nodes.json",
                )
                if runtime_directory != artifact_runtime_directory:
                    write_runtime_mcp_config(
                        runtime_config,
                        artifact_runtime_directory / "mcp-nodes.json",
                    )

                if agent_service is None:
                    event_writer.record(
                        runner_source,
                        {"type": "runner.agent_container_create"},
                    )
                    agent_container = create_agent_container(
                        agent=agent,
                        attempt_id=attempt_id,
                        runtime_directory=runtime_directory,
                        pi_command=command,
                        selected_model=selected_model,
                    )
                    worker_command = agent_container.attach_command
                    event_writer.record(
                        runner_source,
                        {
                            "type": "runner.agent_container_ready",
                            "name": agent_container.name,
                            "container_id": agent_container.container_id,
                        },
                    )
                else:
                    worker_command = create_agent_service_worker_command(
                        service=agent_service,
                        agent=agent,
                        attempt_id=attempt_id,
                        pi_command=command,
                        selected_model=selected_model,
                    )
                    event_writer.record(
                        runner_source,
                        {
                            "type": "runner.agent_service_worker_start",
                            "service": agent_service.name,
                        },
                    )

                try:
                    async with PiRpcProcess(
                        command=worker_command,
                        working_directory=runs_path,
                        event_writer=event_writer,
                        multiplexed_stderr=True,
                        startup_deadline_path=runtime_directory / "pi-startup.json",
                    ) as process:
                        prompt_result = await process.run_prompt(
                            request_id="benchmark-prompt",
                            message=instruction,
                            timeout=timeout,
                        )
                finally:
                    if agent_container is not None:
                        event_writer.record(
                            runner_source,
                            {"type": "runner.agent_container_remove"},
                        )
                        remove_agent_container(agent_container)
                        event_writer.record(
                            runner_source,
                            {"type": "runner.agent_container_removed"},
                        )
                        agent_container = None
                    if agent_service is not None:
                        event_writer.record(
                            runner_source,
                            {
                                "type": "runner.agent_service_worker_end",
                                "service": agent_service.name,
                            },
                        )
                    event_writer.record(
                        runner_source,
                        {"type": "runner.mcp_gateway_stop"},
                    )
            event_writer.record(
                runner_source,
                {"type": "runner.mcp_gateway_stopped"},
            )
            if service_attempt_runtime is not None:
                try:
                    (
                        service_attempt_runtime / "mcp-nodes.json"
                    ).unlink(missing_ok=True)
                    (
                        service_attempt_runtime / "pi-startup.json"
                    ).unlink(missing_ok=True)
                    service_attempt_runtime.rmdir()
                    service_attempt_runtime = None
                except OSError as error:
                    raise AttemptError(
                        "cannot clean Agent service attempt runtime: "
                        f"{service_attempt_runtime}"
                    ) from error

            final_response = prompt_result.final_text
            state_snapshots = inspect_container_state(containers)
            event_writer.record(
                runner_source,
                {
                    "type": "runner.state_snapshot",
                    "state_mode": "fresh_ephemeral",
                    "nodes": [
                        {
                            "node_id": snapshot.node_id,
                            "writable_layer_bytes": (
                                snapshot.writable_layer_bytes
                            ),
                        }
                        for snapshot in state_snapshots
                    ],
                },
            )
            verifier_result = run_verifier(
                workload=workload,
                containers=containers,
                attempt_directory=attempt_path,
                final_text=final_response,
                event_writer=event_writer,
                timeout=verifier_timeout,
            )
            reward = verifier_result.reward
        except BaseException as error:
            if agent_container is not None:
                try:
                    remove_agent_container(agent_container)
                    agent_container = None
                except BaseException as cleanup_error:
                    error.add_note(
                        "Agent container cleanup failure: "
                        f"{cleanup_error}"
                    )
            if service_attempt_runtime is not None:
                try:
                    (
                        service_attempt_runtime / "mcp-nodes.json"
                    ).unlink(missing_ok=True)
                    (
                        service_attempt_runtime / "mcp-gateway.sock"
                    ).unlink(missing_ok=True)
                    (
                        service_attempt_runtime / "pi-startup.json"
                    ).unlink(missing_ok=True)
                    service_attempt_runtime.rmdir()
                    service_attempt_runtime = None
                except BaseException as cleanup_error:
                    error.add_note(
                        "Agent service runtime cleanup failure: "
                        f"{cleanup_error}"
                    )
            if containers:
                try:
                    event_writer.record(
                        runner_source,
                        {"type": "runner.environment_stop"},
                    )
                    stop_environment_containers(containers)
                    event_writer.record(
                        runner_source,
                        {"type": "runner.environment_stopped"},
                    )
                except BaseException as cleanup_error:
                    error.add_note(
                        "environment cleanup failure: "
                        f"{cleanup_error}"
                    )

            event_writer.record(
                runner_source,
                {
                    "type": "runner.attempt_end",
                    "status": "failed",
                    "error_type": type(error).__name__,
                    "message": str(error),
                },
            )
            _write_attempt_document(
                attempt_path / "attempt.json",
                attempt_id=attempt_id,
                workload=workload,
                agent=agent,
                status="failed",
                reward=None,
                model=selected_model,
                agent_mode=agent_mode,
                failure=error,
            )
            _write_attempt_metrics(attempt_path, error)
            raise

        if containers:
            try:
                event_writer.record(
                    runner_source,
                    {"type": "runner.environment_stop"},
                )
                stop_environment_containers(containers)
                event_writer.record(
                    runner_source,
                    {"type": "runner.environment_stopped"},
                )
            except BaseException as error:
                event_writer.record(
                    runner_source,
                    {
                        "type": "runner.attempt_end",
                        "status": "failed",
                        "error_type": type(error).__name__,
                        "message": str(error),
                    },
                )
                _write_attempt_document(
                    attempt_path / "attempt.json",
                    attempt_id=attempt_id,
                    workload=workload,
                    agent=agent,
                    status="failed",
                    reward=None,
                    model=selected_model,
                    agent_mode=agent_mode,
                    failure=error,
                )
                _write_attempt_metrics(attempt_path, error)
                raise

        event_writer.record(
            runner_source,
            {
                "type": "runner.attempt_end",
                "status": "completed",
                "reward": reward,
            },
        )
        _write_attempt_document(
            attempt_path / "attempt.json",
            attempt_id=attempt_id,
            workload=workload,
            agent=agent,
            status="completed",
            reward=reward,
            model=selected_model,
            agent_mode=agent_mode,
            failure=None,
        )
        _write_attempt_metrics(attempt_path)

    return AttemptResult(
        attempt_id=attempt_id,
        status="completed",
        reward=reward,
        attempt_directory=attempt_path,
        final_response=final_response,
    )
