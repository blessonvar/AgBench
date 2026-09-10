"""Validate Pi RPC subprocess startup and JSONL transport."""

import asyncio
import json
from pathlib import Path
import sys

import pytest

from agbench_runner.events import EventWriter
from agbench_runner.pi_rpc import (
    DEFAULT_STARTUP_TIMEOUT,
    PiRpcError,
    PiRpcProcess,
    PiRpcProtocolError,
)


FIXTURE = Path(__file__).with_name(
    "fake_pi_rpc.py"
)
PI_WRAPPER = (
    Path(__file__).parents[4]
    / "runtime/pi/container/pi-wrapper.mjs"
)


def test_wrapper_forwards_exact_shared_startup_deadline(tmp_path: Path) -> None:
    output = tmp_path / "events.jsonl"
    deadline_path = tmp_path / "pi-startup.json"

    async def scenario(writer: EventWriter) -> None:
        async with PiRpcProcess(
            command=("node", str(PI_WRAPPER), "--", sys.executable, str(FIXTURE)),
            working_directory=tmp_path,
            event_writer=writer,
            startup_deadline_path=deadline_path,
            environment={
                "FAKE_PI_RPC_MODE": "deadline",
                "AGBENCH_PI_STARTUP_DEADLINE_FILE": str(deadline_path),
            },
            multiplexed_stderr=True,
        ):
            pass

    with EventWriter(attempt_id="deadline", output_path=output) as writer:
        asyncio.run(scenario(writer))

    observations = _read_observations(output)
    start = observations[0]["event"]
    child = next(row["event"] for row in observations
                 if row["event"]["type"] == "fixture.deadline")
    deadline = json.loads(deadline_path.read_text())["deadline_monotonic_ns"]
    assert start["startup_timeout_seconds"] == DEFAULT_STARTUP_TIMEOUT == 120
    assert start["startup_deadline_monotonic_ns"] == child["deadline_ns"] == deadline
    assert int(child["now_ns"]) < int(deadline)
    assert child["deadline_file"] is None


@pytest.mark.parametrize("delayed_spawn", [False, True])
def test_startup_budget_is_not_reset_after_spawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, delayed_spawn: bool,
) -> None:
    output = tmp_path / "events.jsonl"
    spawn = asyncio.create_subprocess_exec
    if delayed_spawn:
        async def slow_spawn(*args, **kwargs):
            process = await spawn(*args, **kwargs)
            await asyncio.sleep(0.15)
            return process
        monkeypatch.setattr(asyncio, "create_subprocess_exec", slow_spawn)

    async def scenario(writer: EventWriter) -> None:
        process = PiRpcProcess(
            command=(sys.executable, str(FIXTURE)),
            working_directory=tmp_path,
            event_writer=writer,
            startup_timeout=0.05,
            shutdown_timeout=0.1,
            environment={"FAKE_PI_RPC_MODE": "normal" if delayed_spawn else "readiness-timeout"},
        )
        with pytest.raises(PiRpcError, match="readiness handshake timed out"):
            await process.start()
        assert process.return_code is not None

    with EventWriter(attempt_id="deadline-timeout", output_path=output) as writer:
        asyncio.run(scenario(writer))
    events = [row["event"] for row in _read_observations(output)]
    assert not any(event["type"] == "runner.rpc_ready" for event in events)
    assert any(event.get("stage") == "agent_startup" for event in events)


def _read_observations(
    output_path: Path,
) -> list[dict[str, object]]:
    records = output_path.read_text(
        encoding="utf-8"
    ).split("\n")

    return [
        json.loads(record)
        for record in records
        if record
    ]


def test_start_send_read_and_close(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"

    async def scenario(
        writer: EventWriter,
    ) -> None:
        async with PiRpcProcess(
            command=(
                sys.executable,
                "-u",
                str(FIXTURE),
            ),
            working_directory=tmp_path,
            event_writer=writer,
        ) as process:
            assert process.process_id is not None

            await process.send_command(
                {
                    "id": "echo-1",
                    "type": "echo",
                    "message": "\u4f60\u597d\u2028world",
                }
            )
            response = await process.wait_for_response(
                "echo-1"
            )

            assert response["success"] is True
            assert response["data"] == {
                "message": "\u4f60\u597d\u2028world",
            }

    with EventWriter(
        attempt_id="attempt-01",
        output_path=output_path,
    ) as writer:
        asyncio.run(scenario(writer))

    observations = _read_observations(
        output_path
    )
    event_types = [
        observation["event"]["type"]
        for observation in observations
    ]

    assert event_types[0] == (
        "runner.agent_process_spawn_start"
    )
    assert "runner.agent_process_spawn_end" in (
        event_types
    )
    assert "future_startup_event" in event_types
    assert "runner.rpc_ready" in event_types
    assert "process.stderr" in event_types
    assert [
        observation["sequence"]
        for observation in observations
    ] == list(range(1, len(observations) + 1))


def test_collects_multiplexed_subagent_events(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"

    async def scenario(
        writer: EventWriter,
    ) -> None:
        async with PiRpcProcess(
            command=(
                "node",
                str(PI_WRAPPER),
                "--",
                sys.executable,
                "-u",
                str(FIXTURE),
            ),
            working_directory=tmp_path,
            event_writer=writer,
            environment={
                "FAKE_PI_RPC_MODE": "subagent-events",
            },
            multiplexed_stderr=True,
        ):
            pass

    with EventWriter(
        attempt_id="attempt-subagents",
        output_path=output_path,
    ) as writer:
        asyncio.run(scenario(writer))

    observations = _read_observations(output_path)
    child_observations = [
        observation
        for observation in observations
        if observation["source"]["kind"]
        == "pi_subagent"
    ]

    assert [
        observation["source"]["agent_id"]
        for observation in child_observations
    ] == [
        "root/call-subagent/1",
        "root/call-subagent/2",
        "root/call-subagent/1",
    ]
    assert child_observations[0]["source"] == {
        "kind": "pi_subagent",
        "agent_id": "root/call-subagent/1",
        "parent_agent_id": "root",
        "parent_tool_call_id": "call-subagent",
    }
    assert child_observations[0]["event"] == {
        "type": "agent_start",
        "future": {"preserved": True},
    }
    assert any(
        observation["source"]["kind"]
        == "pi_rpc_stderr"
        and observation["event"]["text"]
        == "fake stderr line"
        for observation in observations
    )


def test_rejects_invalid_subagent_event_stream(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"

    async def scenario(
        writer: EventWriter,
    ) -> None:
        with pytest.raises(
            PiRpcProtocolError,
            match="invalid subagent event stream",
        ):
            async with PiRpcProcess(
                command=(
                    "node",
                    str(PI_WRAPPER),
                    "--",
                    sys.executable,
                    "-u",
                    str(FIXTURE),
                ),
                working_directory=tmp_path,
                event_writer=writer,
                environment={
                    "FAKE_PI_RPC_MODE": (
                        "invalid-subagent-events"
                    ),
                },
                multiplexed_stderr=True,
            ):
                pass

    with EventWriter(
        attempt_id="attempt-invalid-subagent",
        output_path=output_path,
    ) as writer:
        asyncio.run(scenario(writer))

    errors = [
        observation["event"]
        for observation in _read_observations(
            output_path
        )
        if observation["event"]["type"]
        == "runner.protocol_error"
    ]

    assert errors == [
        {
            "type": "runner.protocol_error",
            "channel": "subagent_events",
            "message": (
                "subagent event frame is not valid JSON"
            ),
            "raw_line": "not-json",
        }
    ]


def test_rejects_invalid_stdout_json(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"

    async def scenario(
        writer: EventWriter,
    ) -> None:
        process = PiRpcProcess(
            command=(
                sys.executable,
                "-u",
                str(FIXTURE),
            ),
            working_directory=tmp_path,
            event_writer=writer,
            environment={
                "FAKE_PI_RPC_MODE": "invalid-json",
            },
        )

        with pytest.raises(
            PiRpcProtocolError,
            match="invalid JSONL record",
        ):
            await process.start()

    with EventWriter(
        attempt_id="attempt-02",
        output_path=output_path,
    ) as writer:
        asyncio.run(scenario(writer))

    events = [
        observation["event"]
        for observation in _read_observations(
            output_path
        )
    ]

    assert {
        "type": "runner.protocol_error",
        "raw_line": "not-json",
    } in events


def test_rejects_unsuccessful_readiness_response(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"

    async def scenario(
        writer: EventWriter,
    ) -> None:
        process = PiRpcProcess(
            command=(
                sys.executable,
                "-u",
                str(FIXTURE),
            ),
            working_directory=tmp_path,
            event_writer=writer,
            environment={
                "FAKE_PI_RPC_MODE": (
                    "readiness-failure"
                ),
            },
        )

        with pytest.raises(
            PiRpcError,
            match="readiness handshake failed",
        ):
            await process.start()

    with EventWriter(
        attempt_id="attempt-03",
        output_path=output_path,
    ) as writer:
        asyncio.run(scenario(writer))

    event_types = [
        observation["event"]["type"]
        for observation in _read_observations(
            output_path
        )
    ]

    assert "response" in event_types
    assert "runner.rpc_ready" not in event_types


def test_runs_prompt_until_settled_and_extracts_final_text(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"

    async def scenario(
        writer: EventWriter,
    ) -> None:
        async with PiRpcProcess(
            command=(
                sys.executable,
                "-u",
                str(FIXTURE),
            ),
            working_directory=tmp_path,
            event_writer=writer,
        ) as process:
            result = await process.run_prompt(
                request_id="prompt-1",
                message="Read hello.md.",
            )

            assert result.request_id == "prompt-1"
            assert result.response["success"] is True
            assert result.settled_event == {
                "type": "agent_settled",
            }
            assert result.final_text == "hello \u4e16\u754c"
            assert result.final_message is not None

            with pytest.raises(
                PiRpcError,
                match="already received",
            ):
                await process.run_prompt(
                    request_id="prompt-2",
                    message="Run again.",
                )

    with EventWriter(
        attempt_id="attempt-04",
        output_path=output_path,
    ) as writer:
        asyncio.run(scenario(writer))

    observations = _read_observations(
        output_path
    )
    event_types = [
        observation["event"]["type"]
        for observation in observations
    ]

    prompt_start = event_types.index(
        "runner.prompt_send_start"
    )
    prompt_end = event_types.index(
        "runner.prompt_send_end"
    )
    settled = event_types.index("agent_settled")

    assert prompt_start < prompt_end < settled
    assert event_types.count("message_end") == 2


def test_rejects_prompt_acceptance_failure(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"

    async def scenario(
        writer: EventWriter,
    ) -> None:
        async with PiRpcProcess(
            command=(
                sys.executable,
                "-u",
                str(FIXTURE),
            ),
            working_directory=tmp_path,
            event_writer=writer,
            environment={
                "FAKE_PI_RPC_MODE": (
                    "prompt-rejection"
                ),
            },
        ) as process:
            with pytest.raises(
                PiRpcError,
                match="rejected benchmark prompt",
            ):
                await process.run_prompt(
                    request_id="prompt-1",
                    message="Read hello.md.",
                )

    with EventWriter(
        attempt_id="attempt-05",
        output_path=output_path,
    ) as writer:
        asyncio.run(scenario(writer))

    events = [
        observation["event"]
        for observation in _read_observations(
            output_path
        )
    ]

    assert any(
        event.get("type") == "runner.failure"
        and event.get("stage") == "prompt_run"
        for event in events
    )
    assert not any(
        event.get("type") == "agent_settled"
        for event in events
    )


def test_aborts_prompt_after_hard_timeout(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"

    async def scenario(
        writer: EventWriter,
    ) -> None:
        async with PiRpcProcess(
            command=(
                sys.executable,
                "-u",
                str(FIXTURE),
            ),
            working_directory=tmp_path,
            event_writer=writer,
            environment={
                "FAKE_PI_RPC_MODE": "prompt-timeout",
            },
        ) as process:
            with pytest.raises(
                PiRpcError,
                match="execution timed out",
            ):
                await process.run_prompt(
                    request_id="prompt-1",
                    message="Never settle.",
                    timeout=0.05,
                )

    with EventWriter(
        attempt_id="attempt-06",
        output_path=output_path,
    ) as writer:
        asyncio.run(scenario(writer))

    events = [
        observation["event"]
        for observation in _read_observations(
            output_path
        )
    ]

    assert any(
        event.get("type") == "runner.failure"
        and event.get("stage")
        == "prompt_run_timeout"
        for event in events
    )


def test_allows_prompt_without_deadline(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "events.jsonl"

    async def scenario(
        writer: EventWriter,
    ) -> None:
        async with PiRpcProcess(
            command=(
                sys.executable,
                "-u",
                str(FIXTURE),
            ),
            working_directory=tmp_path,
            event_writer=writer,
        ) as process:
            result = await process.run_prompt(
                request_id="prompt-1",
                message="Complete normally.",
                timeout=None,
            )

        assert result.settled_event["type"] == "agent_settled"

    with EventWriter(
        attempt_id="attempt-no-timeout",
        output_path=output_path,
    ) as writer:
        asyncio.run(scenario(writer))
