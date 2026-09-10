"""Validate initial container discovery races with real Docker event replay."""

import asyncio
import json
import os
from pathlib import Path
import subprocess
import uuid

import pytest

from agbench_runner.resources import collector as module


IMAGE = os.environ.get("AGBENCH_TEST_RESOURCE_IMAGE")


@pytest.mark.skipif(not IMAGE, reason="AGBENCH_TEST_RESOURCE_IMAGE is not set")
@pytest.mark.parametrize("count", [1, 8])
def test_startup_gap_replayed(tmp_path: Path, monkeypatch, count: int) -> None:
    identifiers: list[str] = []
    original_listing = module.list_scopes

    def listing_with_gap():
        snapshot = original_listing()
        for index in range(count):
            result = subprocess.run([
                "docker", "run", "--detach", "--rm", "--network", "none",
                "--name", f"agbench-resource-test-{uuid.uuid4().hex}",
                "--label", "agbench.role=workload",
                "--label", f"agbench.attempt_id=resource-test-{index}",
                "--log-driver", "json-file", "--log-opt", "max-size=20m",
                "--log-opt", "max-file=3", IMAGE,
            ], check=True, capture_output=True, text=True, timeout=60)
            identifiers.append(result.stdout.strip())
        return snapshot

    monkeypatch.setattr(module, "list_scopes", listing_with_gap)

    async def scenario():
        collector = module.ResourceCollector("startup-gap", tmp_path, interval_ms=100)
        sampled: set[str] = set()
        sample = collector._sample

        async def sample_and_track(index):
            await sample(index)
            sampled.update(set(identifiers).intersection(collector._scopes))
            if len(sampled) == count:
                collector.stop()

        monkeypatch.setattr(collector, "_sample", sample_and_track)
        try:
            await asyncio.wait_for(collector.run(), timeout=90)
        finally:
            collector.stop()

    try:
        asyncio.run(scenario())
        records = [json.loads(line) for line in (tmp_path / "resources.jsonl").read_text().splitlines()]
        for identifier in identifiers:
            starts = [row for row in records if row["record_type"] == "scope_start"
                      and row["scope_id"] == identifier]
            samples = [row for row in records if row["record_type"] == "sample"
                       and row["scope_id"] == identifier]
            assert len(starts) == 1
            assert samples
    finally:
        for identifier in identifiers:
            subprocess.run(["docker", "stop", "--time", "2", identifier],
                           check=True, capture_output=True, timeout=15)
