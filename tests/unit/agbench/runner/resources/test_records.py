"""Validate the resource JSONL record envelope."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from agbench_runner.resources.records import ResourceRecordWriter
from agbench_runner.resources.collector import ResourceCollector


def test_writes_monotonic_global_sequence(tmp_path: Path) -> None:
    path = tmp_path / "resources.jsonl"
    with ResourceRecordWriter(path, "experiment-01") as writer:
        writer.write("collector_start", monotonic_ns=10, unix_ns=1_000)
        writer.write("collector_stop", monotonic_ns=20, unix_ns=2_000)

    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert [record["sequence"] for record in records] == [0, 1]
    assert records[0]["experiment_id"] == "experiment-01"
    assert records[1]["monotonic_ns"] == 20


def test_preserves_one_timestamp_across_a_sampling_tick(tmp_path: Path) -> None:
    path = tmp_path / "resources.jsonl"
    with ResourceRecordWriter(path, "experiment-01") as writer:
        writer.write(
            "host_sample", {"sample_index": 3}, monotonic_ns=10, unix_ns=1_000
        )
        writer.write(
            "sample", {"sample_index": 3}, monotonic_ns=10, unix_ns=1_000
        )

    records = [json.loads(line) for line in path.read_text().splitlines()]
    for field in ("observed_at", "unix_ns", "monotonic_ns"):
        assert records[0][field] == records[1][field]


def test_collector_uses_one_timestamp_for_all_tick_records(tmp_path: Path) -> None:
    class Host:
        def sample(self) -> dict:
            return {"cpu": {}, "memory": {}}

    class Gpu:
        def sample(self) -> list:
            return []

    path = tmp_path / "resources.jsonl"
    collector = ResourceCollector(
        "experiment-01",
        tmp_path,
        host_reader=Host(),  # type: ignore[arg-type]
        gpu_reader=Gpu(),  # type: ignore[arg-type]
    )
    collector._writer = ResourceRecordWriter(path, "experiment-01")
    collector._scopes["container-1"] = SimpleNamespace(
        container_id="container-1",
        cgroup=SimpleNamespace(sample=lambda: {"cpu": {}, "memory": {}}),
        network=None,
    )

    asyncio.run(collector._sample(7))
    collector._writer.close()

    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert [record["record_type"] for record in records] == [
        "host_sample",
        "sample",
    ]
    assert records[0]["sample_index"] == records[1]["sample_index"] == 7
    for field in ("observed_at", "unix_ns", "monotonic_ns"):
        assert records[0][field] == records[1][field]


def test_rejects_unsafe_experiment_id(tmp_path: Path) -> None:
    try:
        ResourceCollector("../outside", tmp_path)
    except ValueError as error:
        assert "invalid experiment ID" in str(error)
    else:
        raise AssertionError("unsafe experiment ID must be rejected")


def test_collector_refuses_to_overwrite_experiment(tmp_path: Path) -> None:
    (tmp_path / "resources.jsonl").write_text("existing\n")
    collector = ResourceCollector("experiment-01", tmp_path)

    try:
        asyncio.run(collector.run())
    except FileExistsError as error:
        assert "artifacts already exist" in str(error)
    else:
        raise AssertionError("existing experiment must not be overwritten")
