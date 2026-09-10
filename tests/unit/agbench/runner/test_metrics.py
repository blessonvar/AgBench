"""Validate preview metrics pairing, usage, and parallel overlap."""

import json
from pathlib import Path

from agbench_runner.metrics import calculate_metrics, write_metrics


def _observation(
    sequence: int,
    timestamp: int,
    kind: str,
    event: dict[str, object],
    *,
    agent_id: str | None = None,
    parent_tool_call_id: str | None = None,
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "attempt_id": "attempt-metrics",
        "sequence": sequence,
        "source": {
            "kind": kind,
            "agent_id": agent_id,
            "parent_agent_id": (
                "root" if kind == "pi_subagent" else None
            ),
            "parent_tool_call_id": parent_tool_call_id,
        },
        "observed_at": "2026-08-30T00:00:00.000000Z",
        "observed_at_unix_ns": timestamp,
        "observed_at_monotonic_ns": timestamp,
        "event": event,
    }


def test_calculates_root_child_tool_and_overlap_metrics(
    tmp_path: Path,
) -> None:
    child_one = "root/call-subagent/1"
    child_two = "root/call-subagent/2"
    observations = [
        _observation(1, 0, "runner", {"type": "runner.attempt_start"}),
        _observation(2, 100_000_000, "runner", {"type": "runner.prompt_send_end"}),
        _observation(3, 110_000_000, "pi_rpc_stdout", {"type": "agent_start"}, agent_id="root"),
        _observation(4, 120_000_000, "pi_rpc_stdout", {"type": "turn_start"}, agent_id="root"),
        _observation(40, 125_000_000, "pi_rpc_stdout", {"type": "message_start", "message": {"role": "assistant"}}, agent_id="root"),
        _observation(41, 150_000_000, "pi_rpc_stdout", {"type": "message_update", "assistantMessageEvent": {"type": "text_delta", "delta": "ok"}}, agent_id="root"),
        _observation(
            5,
            140_000_000,
            "pi_subagent",
            {"type": "agbench.subagent_spawn_start"},
            agent_id=child_one,
            parent_tool_call_id="call-subagent",
        ),
        _observation(6, 150_000_000, "pi_subagent", {"type": "agent_start"}, agent_id=child_one, parent_tool_call_id="call-subagent"),
        _observation(7, 160_000_000, "pi_subagent", {"type": "turn_start"}, agent_id=child_one, parent_tool_call_id="call-subagent"),
        _observation(8, 170_000_000, "pi_subagent", {"type": "agent_start"}, agent_id=child_two, parent_tool_call_id="call-subagent"),
        _observation(9, 180_000_000, "pi_subagent", {"type": "turn_start"}, agent_id=child_two, parent_tool_call_id="call-subagent"),
        _observation(
            10,
            190_000_000,
            "pi_subagent",
            {"type": "tool_execution_start", "toolCallId": "read-1", "toolName": "read", "args": {"node": "node_1"}},
            agent_id=child_one,
            parent_tool_call_id="call-subagent",
        ),
        _observation(
            11,
            220_000_000,
            "pi_subagent",
            {"type": "tool_execution_end", "toolCallId": "read-1", "toolName": "read", "result": {"content": "hello"}, "isError": False},
            agent_id=child_one,
            parent_tool_call_id="call-subagent",
        ),
        _observation(
            12,
            230_000_000,
            "pi_subagent",
            {"type": "message_end", "message": {"role": "assistant", "provider": "deepseek", "model": "deepseek-v4-flash", "usage": {"input": 10, "output": 2, "cacheRead": 30, "totalTokens": 42, "cost": {"total": 0.5}}}},
            agent_id=child_one,
            parent_tool_call_id="call-subagent",
        ),
        _observation(13, 250_000_000, "pi_subagent", {"type": "agent_settled"}, agent_id=child_one, parent_tool_call_id="call-subagent"),
        _observation(
            14,
            270_000_000,
            "pi_subagent",
            {"type": "message_end", "message": {"role": "assistant", "provider": "local", "usage": {"input": 20, "output": 3, "cacheRead": 0, "totalTokens": 23, "cost": {"total": 0}}}},
            agent_id=child_two,
            parent_tool_call_id="call-subagent",
        ),
        _observation(15, 300_000_000, "pi_subagent", {"type": "agent_settled"}, agent_id=child_two, parent_tool_call_id="call-subagent"),
        _observation(
            16,
            320_000_000,
            "pi_rpc_stdout",
            {"type": "message_end", "message": {"role": "assistant", "provider": "deepseek", "usage": {"input": 30, "output": 4, "cacheRead": 10, "totalTokens": 44, "cost": {"total": 0.25}}}},
            agent_id="root",
        ),
        _observation(17, 350_000_000, "pi_rpc_stdout", {"type": "agent_settled"}, agent_id="root"),
        _observation(18, 400_000_000, "runner", {"type": "runner.attempt_end", "reward": 1.0}),
    ]
    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        "".join(
            json.dumps(value) + "\n"
            for value in observations
        ),
        encoding="utf-8",
    )

    metrics = calculate_metrics(events_path)

    assert metrics["schema_version"] == 1
    assert metrics["reward"] == 1.0
    assert metrics["attempt_wall_ms"] == 400.0
    assert metrics["agent_execution_ms"] == 250.0
    assert metrics["agent_count"] == 3
    assert metrics["totals"]["turn_count"] == 3
    assert metrics["totals"]["tool_call_count"] == 1
    assert metrics["totals"]["llm"] == {
        "sum_ms": 360.0,
        "active_union_ms": 200.0,
        "max_concurrency": 3,
        "parallelism_factor": 1.8,
    }
    assert metrics["totals"]["tokens"]["uncached_input_tokens"] == 60
    assert metrics["totals"]["tokens"]["cached_input_tokens"] == 40
    assert metrics["totals"]["tokens"]["prompt_tokens"] == 100
    assert metrics["totals"]["cost"] == {
        "amount": 0.75,
        "currency": "USD",
        "sources": ["local_zero", "pi_estimated_usd"],
        "complete": True,
    }
    assert metrics["root"]["tokens"]["uncached_input_tokens"] == 30
    assert metrics["root"]["llm_calls"][0]["observed_ttft_ms"] == 30.0
    assert metrics["root"]["llm_calls"][0][
        "observed_output_tokens_per_second"
    ] == 23.529
    assert metrics["subagents"]["execution"] == {
        "sum_ms": 230.0,
        "active_union_ms": 150.0,
        "max_concurrency": 2,
        "parallelism_factor": 1.533,
    }
    first_child = metrics["subagents"]["agents"][0]
    assert first_child["tools"]["call_count"] == 1
    tool = first_child["tools"]["calls"][0]
    assert tool["tool_call_id"] == "read-1"
    assert tool["tool_name"] == "read"
    assert tool["node"] == "node_1"
    assert tool["duration_ms"] == 30.0
    assert tool["argument_bytes"] > 0
    assert tool["result_bytes"] > 0
    assert len(tool["call_hash"]) == 64
    assert first_child["cost"]["amount"] == 0.5
    assert first_child["tokens"]["cache_hit_ratio"] == 0.75

    output_path = tmp_path / "metrics.json"
    assert write_metrics(events_path, output_path) == metrics
    assert json.loads(output_path.read_text()) == metrics


def test_preserves_unicode_line_separator_inside_json_string(
    tmp_path: Path,
) -> None:
    observations = [
        _observation(
            1,
            0,
            "runner",
            {
                "type": "runner.attempt_start",
                "binary_preview": "before\u0085after",
            },
        ),
        _observation(
            2,
            1_000_000,
            "runner",
            {"type": "runner.attempt_end", "reward": 1.0},
        ),
    ]
    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        "".join(
            json.dumps(value, ensure_ascii=False) + "\n"
            for value in observations
        ),
        encoding="utf-8",
    )

    metrics = calculate_metrics(events_path)

    assert metrics["reward"] == 1.0
    assert metrics["attempt_wall_ms"] == 1.0


def test_persistent_child_counts_active_stages_and_compaction_without_replaying_usage(tmp_path: Path) -> None:
    child = "root/first/1"
    events = [
        (0, "first", {"type": "agbench.subagent_spawn_start", "model": "local/test"}),
        (10, "first", {"type": "agent_start"}),
        (20, "first", {"type": "turn_start"}),
        (30, "first", {"type": "message_end", "message": {"role": "assistant", "provider": "local", "model": "test", "usage": {"input": 10, "output": 2, "cacheRead": 0, "totalTokens": 12}}}),
        (40, "first", {"type": "agent_settled"}),
        # The 60 ms waiting for Cloud must not count as Local execution.
        (100, "second", {"type": "agent_start"}),
        (110, "second", {"type": "turn_start"}),
        (120, "second", {"type": "message_end", "message": {"role": "assistant", "provider": "local", "model": "test", "usage": {"input": 5, "output": 1, "cacheRead": 8, "totalTokens": 14}}}),
        (130, "second", {"type": "compaction_start", "reason": "threshold"}),
        (140, "second", {"type": "compaction_end", "reason": "threshold", "result": {"usage": {"input": 3, "output": 1, "cacheRead": 2, "totalTokens": 6}}}),
        (150, "second", {"type": "agent_settled"}),
        (200, "second", {"type": "agbench.subagent_process_exit", "exit_code": 0}),
    ]
    observations = [_observation(index + 1, time * 1_000_000, "pi_subagent", event,
                                agent_id=child, parent_tool_call_id=parent)
                    for index, (time, parent, event) in enumerate(events)]
    source = tmp_path / "events.jsonl"
    source.write_text("\n".join(json.dumps(item) for item in observations) + "\n")
    metrics = calculate_metrics(source)
    local = metrics["subagents"]["agents"][0]
    assert metrics["agent_count"] == 2
    assert local["parent_tool_call_ids"] == ["first", "second"]
    assert local["parent_tool_call_id"] == "first"
    assert local["execution_ms"] == 80
    assert local["process_wall_ms"] == 200
    assert local["activity"]["session_active_ms"] == 80
    assert metrics["subagents"]["execution"]["max_concurrency"] == 1
    assert metrics["subagents"]["execution"]["active_union_ms"] == 80
    assert local["tokens"]["total_tokens"] == 32
    assert local["tokens"]["cached_input_tokens"] == 10
    assert local["assistant_message_count"] == 2
    assert len(local["llm_calls"]) == 2
    assert len(local["compactions"]) == 1
    assert local["compactions"][0]["provider"] == "local"
    assert local["compactions"][0]["tokens"]["total_tokens"] == 6
    assert local["activity"]["compaction_active_union_ms"] == 10
    assert local["cost"]["amount"] == 0
    assert local["anomalies"] == []
