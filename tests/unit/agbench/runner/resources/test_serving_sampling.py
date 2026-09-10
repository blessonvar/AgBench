"""Validate delayed serving responses without blocking system sampling or losing shutdown records."""
import asyncio
import json
import threading
from types import SimpleNamespace

import pytest

from agbench_runner.resources import collector as module
from agbench_runner.resources.records import ResourceRecordWriter
from agbench_runner.resources.serving import ServingMetricsError


def fixture(tmp_path):
    collector = module.ResourceCollector(
        "fixture", tmp_path,
        host_reader=SimpleNamespace(sample=lambda: {"cpu": {}, "memory": {}}),
        gpu_reader=SimpleNamespace(sample=lambda: [], available=False, error=None, close=lambda: None),
    )
    scope = SimpleNamespace(container_id="llm", role="llm-service", labels={}, network=None,
                            cgroup=SimpleNamespace(sample=lambda: {"cpu": {}, "memory": {}}),
                            metadata=lambda: {"scope_id": "llm", "role": "llm-service"})
    collector._writer = ResourceRecordWriter(tmp_path / "resources.jsonl", "fixture")
    collector._add_scope(scope)
    return collector, scope


@pytest.mark.parametrize("fail", [False, True])
def test_slow_response_does_not_block_ticks_or_queue_duplicate_requests(tmp_path, fail):
    async def scenario():
        collector, _ = fixture(tmp_path)
        started, release = threading.Event(), threading.Event()
        calls = []

        def sample():
            calls.append(1)
            started.set()
            assert release.wait(2)
            if fail:
                raise ServingMetricsError("fixture timeout")
            return {"predicted_tokens_total": 42}

        collector._serving["llm"] = SimpleNamespace(sample=sample)
        try:
            await asyncio.wait_for(collector._sample(0), .5)
            assert await asyncio.to_thread(started.wait, 1)
            await asyncio.wait_for(collector._sample(2), .5)
            assert len(calls) == 1
            records = [json.loads(l) for l in (tmp_path / "resources.jsonl").read_text().splitlines()]
            assert sum(r["record_type"] == "host_sample" for r in records) == 2
            assert not any(r["record_type"].startswith("serving_") for r in records)
        finally:
            release.set()
            await asyncio.gather(*collector._serving_tasks.values())
            collector._writer.close()
        records = [json.loads(l) for l in (tmp_path / "resources.jsonl").read_text().splitlines()]
        result = records[-1]
        assert result["record_type"] == ("serving_error" if fail else "serving_sample")
        assert result["sample_index"] == 0
        assert result["monotonic_ns"] >= records[-2]["monotonic_ns"]
        assert result["request_duration_ms"] >= 0
        assert result["request_started_monotonic_ns"] <= result["monotonic_ns"]
    asyncio.run(scenario())


def test_removed_scope_drops_pending_response(tmp_path):
    async def scenario():
        collector, _ = fixture(tmp_path)
        collector._serving["llm"] = SimpleNamespace(sample=lambda: {"predicted_tokens_total": 1})
        await collector._sample(0)
        collector._remove_scope("llm", "container_die")
        await asyncio.gather(*collector._serving_tasks.values())
        collector._writer.close()
        records = [json.loads(l) for l in (tmp_path / "resources.jsonl").read_text().splitlines()]
        assert records[-1]["record_type"] == "scope_end"
        assert not any(r["record_type"].startswith("serving_") for r in records)
    asyncio.run(scenario())


def test_stop_drains_response_before_closing_writer(tmp_path, monkeypatch):
    async def scenario():
        collector, scope = fixture(tmp_path)
        collector._writer.close()
        (tmp_path / "resources.jsonl").unlink()
        collector._scopes.clear()
        monkeypatch.setattr(module, "list_scopes", lambda: (scope,))
        monkeypatch.setattr(collector, "_write_experiment_metadata", lambda: None)
        async def watcher(since):
            await collector._stop.wait()
        monkeypatch.setattr(collector, "_watch_docker_events", watcher)
        collector._serving["llm"] = SimpleNamespace(sample=lambda: {"predicted_tokens_total": 7})
        original = collector._sample
        async def tick(index):
            await original(index)
            collector.stop()
        monkeypatch.setattr(collector, "_sample", tick)
        await collector.run()
        records = [json.loads(l) for l in (tmp_path / "resources.jsonl").read_text().splitlines()]
        types = [r["record_type"] for r in records]
        assert types.index("serving_sample") < types.index("scope_end") < types.index("collector_stop")
    asyncio.run(scenario())
