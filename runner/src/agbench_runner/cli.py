"""Provide the AgBench Runner command-line interface."""

import argparse
import asyncio
from datetime import UTC, datetime
from pathlib import Path
import sys
from uuid import uuid4

from agbench_runner.device import DEFAULT_DEVICE_ENV, device_environment
from agbench_runner.panel import build_panel
from agbench_runner.serving import manage_serving
from agbench_runner.agent import load_agent_config
from agbench_runner.agent_service import (
    inspect_agent_service,
    start_agent_service,
    stop_agent_service,
)
from agbench_runner.attempt import run_attempt
from agbench_runner.experiment import run_experiment
from agbench_runner.pi_rpc import DEFAULT_RUN_TIMEOUT
from agbench_runner.resources.collector import (
    ResourceCollector,
    collect_until_signal,
)
from agbench_runner.workload import load_workload


def _repository_root(start: str | Path | None = None) -> Path:
    """Find the project marker from the given directory or cwd, or report a configuration error."""
    base = Path(start or Path.cwd()).resolve()
    for candidate in (base, *base.parents):
        if (candidate / "agbench.toml").is_file():
            return candidate
    raise ValueError("AgBench project not found; use --project-root PATH")


def _default_attempt_id(
    workload_id: str,
    agent_id: str,
) -> str:
    timestamp = datetime.now(UTC).strftime(
        "%Y%m%dT%H%M%SZ"
    )
    suffix = uuid4().hex[:8]
    return (
        f"{workload_id}-{agent_id}-{timestamp}-{suffix}"
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agbench",
        description=(
            "Run an AgBench workload against an Agent application."
        ),
    )
    parser.add_argument("--project-root", help="AgBench project directory.")
    parser.add_argument("--device-env", help="Device env file, relative to project root.")
    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    run_parser = subparsers.add_parser(
        "run",
        help="Run one benchmark attempt.",
    )
    run_parser.add_argument(
        "workload",
        help="Path to workload task.yaml.",
    )
    run_parser.add_argument(
        "--agent",
        required=True,
        help="Path to Agent agent.yaml.",
    )
    run_parser.add_argument(
        "--attempt-id",
        help="Unique attempt ID. Generated when omitted.",
    )
    run_parser.add_argument(
        "--runs-directory",
        help=(
            "Attempt artifact parent directory. "
            "Defaults to .agbench/runs in the repository."
        ),
    )
    run_parser.add_argument(
        "--model",
        help=(
            "Override the provider/model selector declared by the Agent."
        ),
    )
    run_parser.add_argument(
        "--build",
        action="store_true",
        help="Build workload environment images before running.",
    )
    timeout_group = run_parser.add_mutually_exclusive_group()
    timeout_group.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_RUN_TIMEOUT,
        help=(
            "Agent prompt timeout seconds. "
            f"Defaults to {DEFAULT_RUN_TIMEOUT:g}."
        ),
    )
    timeout_group.add_argument(
        "--no-timeout",
        action="store_const",
        const=None,
        dest="timeout",
        help="Disable the Agent prompt deadline.",
    )
    run_parser.add_argument(
        "--verifier-timeout",
        type=float,
        default=60.0,
        help="Verifier timeout seconds.",
    )
    run_parser.add_argument(
        "--agent-mode",
        choices=("ephemeral", "service"),
        default="ephemeral",
        help=(
            "Agent execution mode. Service mode requires a matching "
            "running Agent service."
        ),
    )

    service_parser = subparsers.add_parser(
        "agent-service",
        help="Manage a long-lived Agent service container.",
    )
    service_parser.add_argument(
        "action",
        choices=("start", "status", "stop"),
    )
    service_parser.add_argument(
        "--agent",
        required=True,
        help="Path to Agent agent.yaml.",
    )
    service_parser.add_argument(
        "--runtime-directory",
        help=(
            "Host operational runtime root. Defaults to "
            ".agbench/runtime in the repository."
        ),
    )

    resources_parser = subparsers.add_parser(
        "resources",
        help="Collect experiment-level container resource metrics.",
    )
    resources_parser.add_argument(
        "action",
        choices=("collect",),
    )
    resources_parser.add_argument(
        "--experiment-id",
        required=True,
        help="Stable experiment ID.",
    )
    resources_parser.add_argument(
        "--output-directory",
        help=(
            "Experiment artifact directory. Defaults to "
            ".agbench/experiments/<experiment-id>."
        ),
    )
    resources_parser.add_argument(
        "--interval-ms",
        type=int,
        default=100,
        help="Sampling interval milliseconds. Defaults to 100.",
    )

    experiment_parser = subparsers.add_parser(
        "experiment",
        help="Run a fixed-panel concurrent experiment.",
    )
    experiment_parser.add_argument("action", choices=("run",))
    experiment_parser.add_argument("--experiment-id", required=True)
    experiment_parser.add_argument("--agent", required=True)
    experiment_parser.add_argument(
        "--selection",
        default="benchmarks/panel-60.yaml",
        help="Formal panel selection YAML.",
    )
    experiment_parser.add_argument("--output-directory", required=True)
    experiment_parser.add_argument("--concurrency", type=int, required=True)
    experiment_parser.add_argument("--seed", type=int, default=42)
    experiment_timeout_group = experiment_parser.add_mutually_exclusive_group()
    experiment_timeout_group.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_RUN_TIMEOUT,
        help="Agent prompt timeout seconds.",
    )
    experiment_timeout_group.add_argument(
        "--no-timeout",
        action="store_const",
        const=None,
        dest="timeout",
        help="Disable the Agent prompt deadline.",
    )
    experiment_parser.add_argument(
        "--verifier-timeout", type=float, default=900.0
    )
    experiment_parser.add_argument("--interval-ms", type=int, default=100)

    serving_parser = subparsers.add_parser("serving", help="Manage local model serving from the selected profile.")
    serving_parser.add_argument("action", choices=("config", "up", "down"))
    serving_parser.add_argument("--backend", choices=("cuda", "vulkan"), required=True)
    panel_parser = subparsers.add_parser("panel", help="Build task images without running a benchmark.")
    panel_parser.add_argument("action", choices=("build",))
    panel_parser.add_argument("--selection", default="benchmarks/panel-60.yaml")
    panel_parser.add_argument("--dry-run", action="store_true")
    # Accept this option before or after the subcommand without overwriting a parsed global value.
    for command_parser in [run_parser, service_parser, resources_parser, experiment_parser, serving_parser, panel_parser]:
        command_parser.add_argument("--device-env", default=argparse.SUPPRESS, help="Device env file, relative to project root.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and execute a benchmark attempt.

    Args:
        argv: Arguments excluding the executable name. Defaults to `sys.argv`.

    Returns:
        0 on success, or 1 on execution failure.
    """

    arguments = _parser().parse_args(argv)
    try:
        repository_root = _repository_root(arguments.project_root)
        with device_environment(repository_root, arguments.device_env) as device:
            if arguments.command == "panel":
                count = build_panel(repository_root, arguments.selection, dry_run=arguments.dry_run)
                print(f"images: {count}")
                return 0
            if arguments.command == "serving":
                return manage_serving(repository_root, arguments.action, arguments.backend, arguments.device_env or DEFAULT_DEVICE_ENV)
            if arguments.command == "resources":
                output_directory = Path(
                    arguments.output_directory
                    or repository_root
                    / ".agbench/experiments"
                    / arguments.experiment_id
                )
                collector = ResourceCollector(
                    arguments.experiment_id,
                    output_directory,
                    interval_ms=arguments.interval_ms,
                )
                records = asyncio.run(collect_until_signal(collector))
                print(f"experiment_id: {arguments.experiment_id}")
                print(f"records: {records}")
                return 0

            agent = load_agent_config(arguments.agent)
            uses_local = (agent.model or "").startswith("local/") or dict(agent.runtime.environment).get("PI_SUBAGENT_MODEL", "").startswith("local/")
            if uses_local and not device and (arguments.command in {"run", "experiment"} or (arguments.command == "agent-service" and arguments.action == "start")):
                raise ValueError("Local Agent requires device.env; copy services/llama-cpp/device.env.example or pass --device-env PATH")
            if arguments.command == "experiment":
                result = asyncio.run(
                    run_experiment(
                        experiment_id=arguments.experiment_id,
                        selection_path=(repository_root / arguments.selection),
                        repository_root=repository_root,
                        agent=agent,
                        output_directory=arguments.output_directory,
                        concurrency=arguments.concurrency,
                        seed=arguments.seed,
                        agent_timeout=arguments.timeout,
                        verifier_timeout=arguments.verifier_timeout,
                        interval_ms=arguments.interval_ms,
                    )
                )
                print(f"experiment_id: {result.experiment_id}")
                print(f"tasks: {result.task_count}")
                print(f"successes: {result.success_count}")
                print(f"duration_seconds: {result.duration_seconds:.3f}")
                print(f"artifacts: {result.output_directory}")
                return 0
            if arguments.command == "agent-service":
                runtime_directory = Path(
                    arguments.runtime_directory
                    or repository_root / ".agbench/runtime"
                )
                if arguments.action == "start":
                    service = start_agent_service(
                        agent,
                        runtime_directory,
                    )
                    print(f"service: {service.name}")
                    print("status: running")
                    print(f"container_id: {service.container_id}")
                    print(f"runtime: {service.runtime_root}")
                    return 0
                if arguments.action == "status":
                    service = inspect_agent_service(agent)
                    if service is None:
                        print(
                            f"service: agbench-agent-service-{agent.id}"
                        )
                        print("status: absent")
                        return 1
                    print(f"service: {service.name}")
                    print("status: running")
                    print(f"container_id: {service.container_id}")
                    print(f"runtime: {service.runtime_root}")
                    return 0
                stop_agent_service(agent)
                print(f"service: agbench-agent-service-{agent.id}")
                print("status: stopped")
                return 0

            workload = load_workload(arguments.workload)
            attempt_id = (
                arguments.attempt_id
                or _default_attempt_id(
                    workload.id,
                    agent.id,
                )
            )
            runs_directory = Path(
                arguments.runs_directory
                or repository_root / ".agbench/runs"
            )
            benchmark_extension = (
                repository_root
                / "runtime/pi/mcp-adapter/src/extension.ts"
            )

            result = asyncio.run(
                run_attempt(
                    workload=workload,
                    agent=agent,
                    attempt_id=attempt_id,
                    runs_directory=runs_directory,
                    benchmark_extension=benchmark_extension,
                    build=arguments.build,
                    model=arguments.model,
                    timeout=arguments.timeout,
                    verifier_timeout=(
                        arguments.verifier_timeout
                    ),
                    agent_mode=arguments.agent_mode,
                )
            )
    except KeyboardInterrupt:
        print("agbench: interrupted", file=sys.stderr)
        return 130
    except Exception as error:
        print(f"agbench: {error}", file=sys.stderr)
        return 1

    print(f"attempt_id: {result.attempt_id}")
    print(f"status: {result.status}")
    print(f"reward: {result.reward}")
    print(f"artifacts: {result.attempt_directory}")
    return 0
