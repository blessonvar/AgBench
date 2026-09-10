"""Coordinate Docker scope discovery, cgroup sampling, and resource artifacts."""

import asyncio
import json
import os
from pathlib import Path
import platform
import re
import signal
import subprocess
import time
from typing import Any

from agbench_runner.resources.cgroup import CgroupError
from agbench_runner.resources.discovery import (
    ContainerScope,
    DiscoveryError,
    inspect_scope,
    list_scopes,
)
from agbench_runner.resources.gpu import GpuReader
from agbench_runner.resources.host import HostMetricsError, HostMetricsReader
from agbench_runner.resources.network import NetworkError
from agbench_runner.resources.records import ResourceRecordWriter
from agbench_runner.resources.serving import (
    ServingMetricsError,
    ServingMetricsReader,
)


class ResourceCollector:
    """Sample all AgBench containers within one experiment window.

    Args:
        experiment_id: Stable experiment identity.
        output_directory: Experiment artifact directory.
        interval_ms: Sampling interval in milliseconds.
        gpu_reader: Injectable GPU telemetry reader, primarily for tests.
        host_reader: Injectable host metrics reader, primarily for tests.
    """

    def __init__(
        self,
        experiment_id: str,
        output_directory: Path,
        *,
        interval_ms: int = 100,
        gpu_reader: GpuReader | None = None,
        host_reader: HostMetricsReader | None = None,
    ) -> None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", experiment_id):
            raise ValueError(f"invalid experiment ID: {experiment_id}")
        if interval_ms <= 0:
            raise ValueError("sampling interval must be positive")
        self.experiment_id = experiment_id
        self.output_directory = output_directory
        self.interval_seconds = interval_ms / 1000
        self.gpu = gpu_reader or GpuReader()
        self.host = host_reader or HostMetricsReader()
        self._stop = asyncio.Event()
        self._scopes: dict[str, ContainerScope] = {}
        self._writer: ResourceRecordWriter | None = None
        self._events: asyncio.subprocess.Process | None = None
        self._serving: dict[str, ServingMetricsReader] = {}
        self._serving_tasks: dict[str, asyncio.Task[None]] = {}
        self._serving_interval_ticks = max(
            1, round(0.25 / self.interval_seconds)
        )

    def stop(self) -> None:
        """Request that the collector stop after the current sampling tick."""

        self._stop.set()

    def _add_scope(self, scope: ContainerScope) -> None:
        if scope.container_id in self._scopes:
            return
        self._scopes[scope.container_id] = scope
        metrics_url = scope.labels.get("agbench.metrics_url")
        if scope.role == "llm-service" and metrics_url:
            self._serving[scope.container_id] = ServingMetricsReader(
                metrics_url
            )
        assert self._writer is not None
        self._writer.write("scope_start", scope.metadata())

    def _remove_scope(self, container_id: str, reason: str) -> None:
        scope = self._scopes.pop(container_id, None)
        if scope is None:
            return
        self._serving.pop(container_id, None)
        assert self._writer is not None
        self._writer.write(
            "scope_end",
            {"scope_id": container_id, "reason": reason},
        )

    async def _watch_docker_events(self, since: int) -> None:
        assert self._writer is not None
        self._events = await asyncio.create_subprocess_exec(
            "docker",
            "events",
            "--since",
            str(since),
            "--format",
            "{{json .}}",
            "--filter",
            "type=container",
            "--filter",
            "label=agbench.role",
            "--filter",
            "event=start",
            "--filter",
            "event=die",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        assert self._events.stdout is not None
        while not self._stop.is_set():
            try:
                raw = await asyncio.wait_for(
                    self._events.stdout.readline(), timeout=0.25
                )
            except TimeoutError:
                continue
            if not raw:
                break
            try:
                event = json.loads(raw)
                container_id = event.get("id") or event.get("Actor", {}).get("ID")
                action = event.get("Action") or event.get("status")
                if not container_id:
                    continue
                if action == "start":
                    scope = await asyncio.to_thread(inspect_scope, container_id)
                    if scope is not None:
                        self._add_scope(scope)
                elif action == "die":
                    self._remove_scope(container_id, "container_die")
            except Exception as error:
                self._writer.write(
                    "discovery_error", {"message": str(error)}
                )

    async def _sample(self, sample_index: int) -> None:
        assert self._writer is not None
        monotonic_ns = time.monotonic_ns()
        unix_ns = time.time_ns()
        try:
            host = self.host.sample()
        except HostMetricsError as error:
            self._writer.write(
                "host_error",
                {"sample_index": sample_index, "message": str(error)},
                monotonic_ns=monotonic_ns,
                unix_ns=unix_ns,
            )
        else:
            self._writer.write(
                "host_sample",
                {
                    "sample_index": sample_index,
                    "host": host,
                    "gpu": self.gpu.sample(),
                },
                monotonic_ns=monotonic_ns,
                unix_ns=unix_ns,
            )
        for scope in tuple(self._scopes.values()):
            try:
                values = scope.cgroup.sample()
            except CgroupError as error:
                if not scope.cgroup.path.exists():
                    self._remove_scope(
                        scope.container_id,
                        "cgroup_disappeared",
                    )
                    continue
                self._writer.write(
                    "sample_error",
                    {"scope_id": scope.container_id, "message": str(error)},
                    monotonic_ns=monotonic_ns,
                    unix_ns=unix_ns,
                )
                continue
            if scope.network is not None:
                try:
                    values["network"] = scope.network.sample()
                except NetworkError as error:
                    self._writer.write(
                        "network_error",
                        {
                            "scope_id": scope.container_id,
                            "sample_index": sample_index,
                            "message": str(error),
                        },
                        monotonic_ns=monotonic_ns,
                        unix_ns=unix_ns,
                    )
            payload: dict[str, Any] = {
                "scope_id": scope.container_id,
                "sample_index": sample_index,
                **values,
            }
            self._writer.write(
                "sample",
                payload,
                monotonic_ns=monotonic_ns,
                unix_ns=unix_ns,
            )

            reader = self._serving.get(scope.container_id)
            pending = self._serving_tasks.get(scope.container_id)
            if pending is not None and pending.done():
                pending.result()
                self._serving_tasks.pop(scope.container_id)
                pending = None
            if reader is not None and pending is None and sample_index % self._serving_interval_ticks == 0:
                self._serving_tasks[scope.container_id] = asyncio.create_task(
                    self._sample_serving(scope.container_id, reader, sample_index)
                )

    async def _sample_serving(self, scope_id: str, reader: ServingMetricsReader, sample_index: int) -> None:
        """Observe one HTTP response independently; never fabricate snapshots while a request is pending."""
        started = time.monotonic_ns()
        payload: dict[str, Any] = {"scope_id": scope_id, "sample_index": sample_index}
        try:
            payload["serving"] = await asyncio.to_thread(reader.sample)
            record_type = "serving_sample"
        except ServingMetricsError as error:
            payload["message"] = str(error)
            record_type = "serving_error"
        finished = time.monotonic_ns()
        if scope_id not in self._scopes:
            return
        payload.update(request_started_monotonic_ns=started, request_duration_ms=(finished - started) / 1_000_000)
        assert self._writer is not None
        self._writer.write(record_type, payload, monotonic_ns=finished, unix_ns=time.time_ns())

    def _write_experiment_metadata(self) -> None:
        docker_version = None
        try:
            result = subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                docker_version = result.stdout.strip()
        except OSError:
            pass
        page_size = os.sysconf("SC_PAGE_SIZE")
        pages = os.sysconf("SC_PHYS_PAGES")
        metadata = {
            "schema_version": 2,
            "experiment_id": self.experiment_id,
            "sampling_interval_ms": int(self.interval_seconds * 1000),
            "host": {
                "platform": platform.platform(),
                "cpu_count": os.cpu_count(),
                "memory_bytes": page_size * pages,
                "docker_version": docker_version,
                "cgroup_version": 2,
                "gpus": self.gpu.metadata(),
            },
        }
        (self.output_directory / "experiment.json").write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    async def run(self) -> Path:
        """Collect until `stop()` is called or a process signal arrives.

        Returns:
            The generated `resources.jsonl` path.

        Raises:
            DiscoveryError: Initial Docker discovery fails.
        """

        self.output_directory.mkdir(parents=True, exist_ok=True)
        existing = [
            self.output_directory / name
            for name in (
                "experiment.json",
                "resources.jsonl",
            )
            if (self.output_directory / name).exists()
        ]
        if existing:
            self.gpu.close()
            raise FileExistsError(
                "experiment artifacts already exist: "
                + ", ".join(str(path) for path in existing)
            )
        self._write_experiment_metadata()
        records_path = self.output_directory / "resources.jsonl"
        self._writer = ResourceRecordWriter(records_path, self.experiment_id)
        self._writer.write(
            "collector_start",
            {
                "sampling_interval_ms": int(self.interval_seconds * 1000),
                "gpu_available": self.gpu.available,
                "gpu_error": self.gpu.error,
            },
        )
        # Replay events between initial enumeration and subscription to retain the first containers.
        events_since = int(time.time())
        for scope in await asyncio.to_thread(list_scopes):
            self._add_scope(scope)

        watcher = asyncio.create_task(self._watch_docker_events(events_since))
        sample_index = 0
        try:
            while not self._stop.is_set():
                started = asyncio.get_running_loop().time()
                await self._sample(sample_index)
                sample_index += 1
                remaining = self.interval_seconds - (
                    asyncio.get_running_loop().time() - started
                )
                try:
                    await asyncio.wait_for(
                        self._stop.wait(), timeout=max(0, remaining)
                    )
                except TimeoutError:
                    pass
        finally:
            self._stop.set()
            if self._events is not None and self._events.returncode is None:
                self._events.terminate()
                await self._events.wait()
            await watcher
            await asyncio.gather(*self._serving_tasks.values())
            self._serving_tasks.clear()
            for container_id in tuple(self._scopes):
                self._remove_scope(container_id, "collector_stop")
            self._writer.write("collector_stop", {"sample_count": sample_index})
            self._writer.close()
            self.gpu.close()

        return records_path


async def collect_until_signal(collector: ResourceCollector) -> Path:
    """Run the collector and convert SIGINT/SIGTERM into a graceful stop."""

    loop = asyncio.get_running_loop()
    installed: list[signal.Signals] = []
    for event in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(event, collector.stop)
            installed.append(event)
        except NotImplementedError:
            pass
    try:
        return await collector.run()
    finally:
        for event in installed:
            loop.remove_signal_handler(event)
