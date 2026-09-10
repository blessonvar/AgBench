"""Orchestrate a fixed-panel concurrent benchmark experiment."""

import asyncio
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import platform
import random
import time
from typing import Any

import yaml

from agbench_runner.agent import AgentConfig
from agbench_runner.agent_service import inspect_agent_service
from agbench_runner.attempt import run_attempt
from agbench_runner.docker import DockerError, missing_environment_images
from agbench_runner.mcp_bundle import prepare_mcp_bundle
from agbench_runner.pi_rpc import DEFAULT_STARTUP_TIMEOUT
from agbench_runner.resources.collector import ResourceCollector
from agbench_runner.workload import load_workload


class ExperimentError(RuntimeError):
    """Indicate an invalid experiment declaration or artifact lifecycle."""


@dataclass(frozen=True, slots=True)
class QueueEntry:
    """Store a workload in the fixed experiment queue."""

    queue_index: int
    source: str
    workload_id: str
    workload_class: str
    task_path: str


@dataclass(frozen=True, slots=True)
class ExperimentResult:
    """Store the result of a complete concurrent experiment."""

    experiment_id: str
    output_directory: Path
    task_count: int
    success_count: int
    duration_seconds: float


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _write_json_exclusive(path: Path, document: object) -> None:
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(document, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    except FileExistsError as error:
        raise ExperimentError(f"experiment artifact already exists: {path}") from error


def _write_configuration(output: Path, settings: dict[str, object]) -> None:
    """Save nonsensitive configuration before execution, including failed or interrupted experiments."""

    rows = []
    for key, value in settings.items():
        text = str(value).replace("|", "\\|").replace("\n", " ")
        rows.append(f"| {key} | `{text}` |")
    with (output / "CONFIGURATION.md").open("x", encoding="utf-8") as stream:
        stream.write(
            "# Experiment Configuration\n\n"
            "This file records the configuration before execution and does not imply completion. Credentials are omitted.\n\n"
            "| Item | Value |\n| --- | --- |\n"
            + "\n".join(rows)
            + "\n\nSee [queue.json](queue.json) for the queue, "
            "[experiment.json](experiment.json) for actual host metadata and final results, and [schedule.jsonl](schedule.jsonl) for attempt statuses.\n"
            "Session concurrency is distinct from inference server parallel slots. "
            "Record server startup arguments and model hashes separately in experiment deployment records.\n"
        )


def create_queue(
    selection_path: str | Path,
    repository_root: str | Path,
    *,
    seed: int,
) -> tuple[QueueEntry, ...]:
    """Create a full permutation without replacement from a formal panel selection.

    Args:
        selection_path: Path to the panel `selection.yaml`.
        repository_root: Repository root containing `tasks/`.
        seed: Stable pseudo-random permutation seed.

    Returns:
        An ordered queue containing each selected workload exactly once.

    Raises:
        ExperimentError: The selection schema, task path, or readiness is invalid.
    """

    path = Path(selection_path).resolve()
    root = Path(repository_root).resolve()
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        if document["schema_version"] != 1:
            raise ValueError("unsupported panel schema")
        tasks = document["tasks"]
        if not isinstance(tasks, list) or not tasks:
            raise ValueError("panel tasks must be a nonempty list")
        items: list[dict[str, str]] = []
        seen_paths: set[Path] = set()
        for task in tasks:
            task_path = (path.parent / task["path"]).resolve()
            relative = task_path.relative_to(root)
            load_workload(task_path)
            if task_path in seen_paths:
                raise ValueError("duplicate task path")
            seen_paths.add(task_path)
            items.append({
                "source": str(task["source"]),
                "workload_id": str(task["id"]),
                "workload_class": str(task["class"]),
                "task_path": str(relative),
            })
        panel_size = len(items)
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError) as error:
        raise ExperimentError(f"cannot load panel selection: {path}: {error}") from error

    identities = [(item["source"], item["workload_id"]) for item in items]
    if len(items) != panel_size or len(set(identities)) != panel_size:
        raise ExperimentError(
            f"panel size mismatch: declared={panel_size}, resolved={len(items)}"
        )
    items.sort(key=lambda item: (item["source"], item["workload_id"]))
    random.Random(seed).shuffle(items)
    return tuple(
        QueueEntry(queue_index=index, **item)
        for index, item in enumerate(items, start=1)
    )


def write_queue(
    output_path: str | Path,
    queue: tuple[QueueEntry, ...],
    *,
    seed: int,
) -> str:
    """Write a queue reusable across Agent organizations and return its SHA-256."""

    path = Path(output_path)
    document = {
        "schema_version": 1,
        "sampling": "full_without_replacement",
        "seed": seed,
        "task_count": len(queue),
        "tasks": [asdict(entry) for entry in queue],
    }
    _write_json_exclusive(path, document)
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def run_experiment(
    *,
    experiment_id: str,
    selection_path: str | Path,
    repository_root: str | Path,
    agent: AgentConfig,
    output_directory: str | Path,
    concurrency: int,
    seed: int,
    agent_timeout: float | None,
    verifier_timeout: float,
    interval_ms: int,
) -> ExperimentResult:
    """Execute a concurrent experiment that continuously fills slots from a fixed queue.

    Callers must first start the matching Agent service and required inference service.
    The experiment window excludes service startup and image builds.

    Args:
        experiment_id: Stable experiment identity.
        selection_path: Formal panel selection file.
        repository_root: AgBench repository root.
        agent: Agent organization declaration shared by all sessions.
        output_directory: Exclusive artifact directory for this experiment.
        concurrency: Independent session slots kept continuously filled.
        seed: Full-panel permutation seed.
        agent_timeout: Hard timeout in seconds per Agent prompt; `None` disables it.
        verifier_timeout: Hard timeout in seconds per Verifier.
        interval_ms: Resource sampling interval in milliseconds.

    Returns:
        The experiment outcome and artifact location.

    Raises:
        ExperimentError: Inputs, Agent service, or artifact lifecycle are invalid.
    """

    if concurrency <= 0:
        raise ExperimentError("concurrency must be positive")
    if agent_timeout is not None and agent_timeout <= 0:
        raise ExperimentError("Agent timeout must be positive")
    if verifier_timeout <= 0:
        raise ExperimentError("Verifier timeout must be positive")
    root = Path(repository_root).resolve()
    output = Path(output_directory).resolve()
    if output.exists():
        raise ExperimentError(f"experiment output already exists: {output}")
    if inspect_agent_service(agent) is None:
        raise ExperimentError(f"Agent service is not running: {agent.id}")

    queue = create_queue(selection_path, root, seed=seed)
    tasks = {
        entry.task_path: load_workload(root / entry.task_path)
        for entry in queue
    }
    try:
        missing_images = missing_environment_images(tasks.values())
    except DockerError as error:
        raise ExperimentError(
            f"cannot inspect workload images: {error}"
        ) from error
    if missing_images:
        raise ExperimentError(
            "missing workload images; build them before the experiment: "
            + ", ".join(missing_images)
        )
    output.mkdir(parents=True)
    runs_directory = output / "runs"
    runs_directory.mkdir()
    bundle = prepare_mcp_bundle(agent.mcp, output / "cache" / "mcp")
    queue_sha256 = write_queue(output / "queue.json", queue, seed=seed)
    _write_configuration(output, {
        "experiment_id": experiment_id,
        "host": platform.node(),
        "agent_id": agent.id,
        "model": agent.model,
        "agent_image": agent.runtime.image,
        "mcp_image": bundle.mcp.image,
        "mcp_image_id": bundle.image_id,
        "mcp_tools": list(bundle.mcp.tools),
        "agent_mode": "service",
        "session_concurrency": concurrency,
        "task_count": len(queue),
        "sampling": "full_without_replacement",
        "seed": seed,
        "queue_sha256": queue_sha256,
        "startup_timeout_seconds": DEFAULT_STARTUP_TIMEOUT,
        "agent_timeout_seconds": agent_timeout,
        "verifier_timeout_seconds": verifier_timeout,
        "resource_interval_ms": interval_ms,
        "selection": str(Path(selection_path).resolve()),
        "output_directory": str(output),
    })
    schedule_path = output / "schedule.jsonl"
    benchmark_extension = root / "runtime/pi/mcp-adapter/src/extension.ts"
    pending: asyncio.Queue[QueueEntry] = asyncio.Queue()
    for entry in queue:
        pending.put_nowait(entry)

    schedule: list[dict[str, Any]] = []
    schedule_stream = schedule_path.open("x", encoding="utf-8")
    collector = ResourceCollector(
        experiment_id,
        output,
        interval_ms=interval_ms,
    )
    collector_task = asyncio.create_task(collector.run())
    await asyncio.sleep(0)
    if collector_task.done():
        await collector_task

    started_at = _utc_now()
    started_monotonic_ns = time.monotonic_ns()

    async def worker(slot: int) -> None:
        while not pending.empty():
            try:
                entry = pending.get_nowait()
            except asyncio.QueueEmpty:
                return
            attempt_id = f"{experiment_id}-{entry.queue_index:03d}"
            record: dict[str, Any] = {
                **asdict(entry),
                "slot": slot,
                "attempt_id": attempt_id,
                "started_at": _utc_now(),
                "started_monotonic_ns": time.monotonic_ns(),
            }
            try:
                workload = tasks[entry.task_path]
                result = await run_attempt(
                    workload=workload,
                    agent=agent,
                    attempt_id=attempt_id,
                    runs_directory=runs_directory,
                    benchmark_extension=benchmark_extension,
                    timeout=agent_timeout,
                    verifier_timeout=verifier_timeout,
                    agent_mode="service",
                    prepared_mcp_bundle=bundle,
                )
                record.update(status=result.status, reward=result.reward, failure=None)
            except BaseException as error:
                if isinstance(error, (KeyboardInterrupt, asyncio.CancelledError)):
                    raise
                record.update(
                    status="failed",
                    reward=None,
                    failure={"type": type(error).__name__, "message": str(error)},
                )
            finally:
                record["ended_at"] = _utc_now()
                record["ended_monotonic_ns"] = time.monotonic_ns()
                record["wall_seconds"] = (
                    record["ended_monotonic_ns"] - record["started_monotonic_ns"]
                ) / 1_000_000_000
                schedule.append(record)
                schedule_stream.write(
                    json.dumps(record, separators=(",", ":"), ensure_ascii=False)
                    + "\n"
                )
                schedule_stream.flush()
                pending.task_done()

    try:
        await asyncio.gather(
            *(worker(slot) for slot in range(1, min(concurrency, len(queue)) + 1))
        )
    finally:
        ended_monotonic_ns = time.monotonic_ns()
        ended_at = _utc_now()
        schedule_stream.close()
        collector.stop()
        await collector_task

    duration_seconds = (ended_monotonic_ns - started_monotonic_ns) / 1_000_000_000
    successes = sum(record.get("reward") == 1 for record in schedule)
    experiment_path = output / "experiment.json"
    metadata = json.loads(experiment_path.read_text(encoding="utf-8"))
    metadata["benchmark"] = {
        "selection": str(Path(selection_path).resolve()),
        "agent_id": agent.id,
        "model": agent.model,
        "agent_mode": "service",
        "concurrency": concurrency,
        "seed": seed,
        "sampling": "full_without_replacement",
        "queue_sha256": queue_sha256,
        "task_count": len(queue),
        "agent_timeout_seconds": agent_timeout,
        "startup_timeout_seconds": DEFAULT_STARTUP_TIMEOUT,
        "verifier_timeout_seconds": verifier_timeout,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": duration_seconds,
        "success_count": successes,
    }
    experiment_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return ExperimentResult(
        experiment_id=experiment_id,
        output_directory=output,
        task_count=len(queue),
        success_count=successes,
        duration_seconds=duration_seconds,
    )
