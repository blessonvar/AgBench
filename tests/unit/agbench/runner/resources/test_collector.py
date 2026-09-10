"""Validate race recovery between initial discovery and Docker event subscription."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from agbench_runner.resources import collector as module


def test_replays_events_since_before_initial_listing(tmp_path: Path, monkeypatch) -> None:
    async def scenario():
        clock = {"now": 100}
        monkeypatch.setattr(module.time, "time", lambda: clock["now"])
        gpu = SimpleNamespace(available=False, error=None, close=lambda: None)
        collector = module.ResourceCollector("fixture", tmp_path, gpu_reader=gpu)
        monkeypatch.setattr(collector, "_write_experiment_metadata", lambda: None)
        consumed = asyncio.Event()
        scope = SimpleNamespace(
            container_id="new-workload", role="workload", labels={},
            metadata=lambda: {"scope_id": "new-workload", "role": "workload"},
        )

        def list_scopes():
            # The container appears after the snapshot and requires a start event replayed from the earlier watermark.
            clock["now"] = 200
            return ()

        monkeypatch.setattr(module, "list_scopes", list_scopes)
        monkeypatch.setattr(module, "inspect_scope", lambda identifier: scope)
        records = iter([
            b'{"Action":"start","id":"new-workload"}\n',
            b'{"Action":"start","id":"new-workload"}\n',
            b"",
        ])

        async def readline():
            line = next(records)
            if not line:
                consumed.set()
            return line

        async def spawn(*arguments, **kwargs):
            assert arguments[:4] == ("docker", "events", "--since", "100")
            return SimpleNamespace(stdout=SimpleNamespace(readline=readline), returncode=0)

        monkeypatch.setattr(module.asyncio, "create_subprocess_exec", spawn)

        async def sample(index):
            await asyncio.wait_for(consumed.wait(), 2)
            assert "new-workload" in collector._scopes
            collector.stop()

        monkeypatch.setattr(collector, "_sample", sample)
        await collector.run()
        events = [json.loads(line) for line in (tmp_path / "resources.jsonl").read_text().splitlines()]
        starts = [event for event in events if event["record_type"] == "scope_start"]
        assert len(starts) == 1
        assert starts[0]["scope_id"] == "new-workload"

    asyncio.run(scenario())
