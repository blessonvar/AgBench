"""Validate observation timestamps, identities, sequences, and JSONL output."""

import json
from pathlib import Path

import pytest

from agbench_runner import events as events_module
from agbench_runner.events import (
    EventError,
    EventSource,
    EventWriter,
    ObservationTime,
    capture_observation_time,
)


def _time(
    sequence: int,
) -> ObservationTime:
    return ObservationTime(
        observed_at=(
            "2026-08-29T00:00:00."
            f"{sequence:06d}Z"
        ),
        unix_ns=1_000_000_000 + sequence,
        monotonic_ns=10_000 + sequence,
    )


def test_records_incrementing_sequence_and_jsonl(
    tmp_path: Path,
) -> None:
    times = iter([_time(1), _time(2)])
    output_path = tmp_path / "events.jsonl"

    with EventWriter(
        attempt_id="attempt-01",
        output_path=output_path,
        clock=lambda: next(times),
    ) as writer:
        first = writer.record(
            EventSource(kind="runner"),
            {"type": "runner.attempt_start"},
        )
        second = writer.record(
            EventSource(
                kind="pi_rpc_stdout",
                agent_id="root",
            ),
            {"type": "agent_start"},
        )

        assert first.sequence == 1
        assert second.sequence == 2
        assert writer.sequence == 2

    lines = output_path.read_text(
        encoding="utf-8"
    ).splitlines()

    assert len(lines) == 2
    assert [
        json.loads(line)["sequence"]
        for line in lines
    ] == [1, 2]


def test_preserves_raw_event_and_supplied_timestamp(
    tmp_path: Path,
) -> None:
    supplied_time = _time(7)
    event = {
        "type": "future_pi_event",
        "unknown": {
            "nested": [1, "two", None],
        },
    }

    def unexpected_clock() -> ObservationTime:
        raise AssertionError(
            "supplied timestamp must be used"
        )

    output_path = tmp_path / "events.jsonl"

    with EventWriter(
        attempt_id="attempt-01",
        output_path=output_path,
        clock=unexpected_clock,
    ) as writer:
        observation = writer.record(
            EventSource(
                kind="pi_rpc_stdout",
                agent_id="root",
            ),
            event,
            observed_time=supplied_time,
        )

    document = json.loads(
        output_path.read_text(encoding="utf-8")
    )

    assert observation.observed_time == supplied_time
    assert document["event"] == event
    assert document["observed_at_unix_ns"] == (
        supplied_time.unix_ns
    )
    assert document[
        "observed_at_monotonic_ns"
    ] == supplied_time.monotonic_ns


def test_captures_wall_and_monotonic_clocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        events_module.time,
        "monotonic_ns",
        lambda: 42,
    )
    monkeypatch.setattr(
        events_module.time,
        "time_ns",
        lambda: 1_787_961_600_123_456_789,
    )

    observed = capture_observation_time()

    assert observed.monotonic_ns == 42
    assert observed.unix_ns == (
        1_787_961_600_123_456_789
    )
    assert observed.observed_at == (
        "2026-08-29T00:00:00.123456Z"
    )


@pytest.mark.parametrize(
    "source",
    [
        EventSource(
            kind="pi_rpc_stdout",
            agent_id="root",
        ),
        EventSource(
            kind="pi_rpc_stderr",
            agent_id="root",
        ),
        EventSource(
            kind="pi_subagent",
            agent_id="child-01",
            parent_agent_id="root",
            parent_tool_call_id="call-01",
        ),
    ],
)
def test_accepts_valid_agent_sources(
    source: EventSource,
) -> None:
    assert source.to_document()["kind"] in {
        "pi_rpc_stdout",
        "pi_rpc_stderr",
        "pi_subagent",
    }


def test_rejects_invalid_source_identity() -> None:
    with pytest.raises(
        EventError,
        match="runner source cannot have Agent identity",
    ):
        EventSource(
            kind="runner",
            agent_id="root",
        )

    with pytest.raises(
        EventError,
        match="pi_subagent source requires",
    ):
        EventSource(
            kind="pi_subagent",
            agent_id="child-01",
        )


def test_requires_event_type(
    tmp_path: Path,
) -> None:
    with EventWriter(
        attempt_id="attempt-01",
        output_path=tmp_path / "events.jsonl",
        clock=lambda: _time(1),
    ) as writer:
        with pytest.raises(
            EventError,
            match="event.type",
        ):
            writer.record(
                EventSource(kind="runner"),
                {"detail": "missing type"},
            )

        assert writer.sequence == 0


def test_does_not_overwrite_existing_artifact(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"
    output_path.write_text(
        "existing evidence\n",
        encoding="utf-8",
    )

    with pytest.raises(
        EventError,
        match="event output already exists",
    ):
        with EventWriter(
            attempt_id="attempt-01",
            output_path=output_path,
        ):
            pass

    assert output_path.read_text(
        encoding="utf-8"
    ) == "existing evidence\n"


def test_rejects_record_after_close(
    tmp_path: Path,
) -> None:
    writer = EventWriter(
        attempt_id="attempt-01",
        output_path=tmp_path / "events.jsonl",
        clock=lambda: _time(1),
    )

    with writer:
        writer.record(
            EventSource(kind="runner"),
            {"type": "runner.attempt_start"},
        )

    with pytest.raises(
        EventError,
        match="cannot record after writer close",
    ):
        writer.record(
            EventSource(kind="runner"),
            {"type": "runner.attempt_end"},
        )
