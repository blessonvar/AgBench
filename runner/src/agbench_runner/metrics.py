"""Derive attempt-level benchmark metrics from observation logs."""

import argparse
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
import hashlib
import json
from pathlib import Path
from typing import Any


TOKEN_FIELDS = {
    "uncached_input_tokens": "input",
    "output_tokens": "output",
    "reasoning_tokens": "reasoning",
    "cached_input_tokens": "cacheRead",
    "cache_write_tokens": "cacheWrite",
    "total_tokens": "totalTokens",
}
STREAM_DELTA_TYPES = frozenset(
    {"thinking_delta", "text_delta", "toolcall_delta"}
)


class MetricsError(RuntimeError):
    """Indicate unparseable observation inputs or metric pairing."""


def _milliseconds(nanoseconds: int | None) -> float | None:
    if nanoseconds is None:
        return None
    return round(nanoseconds / 1_000_000, 3)


def _duration(start: int | None, end: int | None) -> int | None:
    if start is None or end is None or end < start:
        return None
    return end - start


def _merge_intervals(
    intervals: Iterable[tuple[int, int]],
) -> list[tuple[int, int]]:
    ordered = sorted(
        (start, end) for start, end in intervals if end >= start
    )
    merged: list[list[int]] = []
    for start, end in ordered:
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return [(start, end) for start, end in merged]


def _interval_stats(
    intervals: Iterable[tuple[int, int]],
) -> dict[str, float | int | None]:
    valid = [
        (start, end) for start, end in intervals if end >= start
    ]
    points: dict[int, int] = defaultdict(int)
    for start, end in valid:
        points[start] += 1
        points[end] -= 1

    active = 0
    maximum = 0
    previous: int | None = None
    union = 0
    for timestamp in sorted(points):
        if previous is not None and active > 0:
            union += timestamp - previous
        active += points[timestamp]
        maximum = max(maximum, active)
        previous = timestamp

    total = sum(end - start for start, end in valid)
    return {
        "sum_ms": _milliseconds(total),
        "active_union_ms": _milliseconds(union),
        "max_concurrency": maximum,
        "parallelism_factor": round(total / union, 3) if union > 0 else None,
    }


def _overlap(
    left: Iterable[tuple[int, int]],
    right: Iterable[tuple[int, int]],
) -> int:
    left_merged = _merge_intervals(left)
    right_merged = _merge_intervals(right)
    left_index = 0
    right_index = 0
    total = 0
    while left_index < len(left_merged) and right_index < len(right_merged):
        left_start, left_end = left_merged[left_index]
        right_start, right_end = right_merged[right_index]
        total += max(0, min(left_end, right_end) - max(left_start, right_start))
        if left_end <= right_end:
            left_index += 1
        else:
            right_index += 1
    return total


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _digest(*parts: bytes) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part)
    return digest.hexdigest()


def _load_observations(events_path: Path) -> list[dict[str, Any]]:
    try:
        stream = events_path.open(encoding="utf-8")
    except OSError as error:
        raise MetricsError(f"cannot read events: {events_path}") from error

    observations: list[dict[str, Any]] = []
    with stream:
        for line_number, line in enumerate(stream, 1):
            try:
                value = json.loads(line)
            except json.JSONDecodeError as error:
                raise MetricsError(
                    f"invalid observation JSON at line {line_number}"
                ) from error
            if not isinstance(value, dict):
                raise MetricsError(
                    f"observation must be an object at line {line_number}"
                )
            if not isinstance(value.get("observed_at_monotonic_ns"), int):
                raise MetricsError(
                    "observation requires monotonic timestamp at line "
                    f"{line_number}"
                )
            if not isinstance(value.get("source"), dict):
                raise MetricsError(
                    f"observation requires source at line {line_number}"
                )
            if not isinstance(value.get("event"), dict):
                raise MetricsError(
                    f"observation requires event at line {line_number}"
                )
            observations.append(value)
    if not observations:
        raise MetricsError("events file must not be empty")
    return observations


def _first_timestamp(
    observations: Iterable[Mapping[str, Any]], event_type: str
) -> int | None:
    for observation in observations:
        if observation["event"].get("type") == event_type:
            return observation["observed_at_monotonic_ns"]
    return None


def _last_timestamp(
    observations: Iterable[Mapping[str, Any]], event_type: str
) -> int | None:
    result: int | None = None
    for observation in observations:
        if observation["event"].get("type") == event_type:
            result = observation["observed_at_monotonic_ns"]
    return result


def _assistant_message(
    event: Mapping[str, Any],
) -> Mapping[str, Any] | None:
    message = event.get("message")
    if isinstance(message, dict) and message.get("role") == "assistant":
        return message
    return None


def _usage_tokens(usage: Mapping[str, Any]) -> dict[str, int | float | None]:
    tokens: dict[str, int | float | None] = {}
    for metric_name, provider_name in TOKEN_FIELDS.items():
        value = usage.get(provider_name)
        tokens[metric_name] = (
            value
            if isinstance(value, (int, float)) and not isinstance(value, bool)
            else None
        )
    uncached = tokens["uncached_input_tokens"]
    cached = tokens["cached_input_tokens"]
    prompt = (
        uncached + cached
        if isinstance(uncached, (int, float))
        and isinstance(cached, (int, float))
        else uncached
    )
    tokens["prompt_tokens"] = prompt
    tokens["cache_hit_ratio"] = (
        round(cached / prompt, 6)
        if isinstance(cached, (int, float))
        and isinstance(prompt, (int, float))
        and prompt > 0
        else None
    )
    return tokens


def _cost(
    message: Mapping[str, Any], usage: Mapping[str, Any]
) -> dict[str, Any]:
    provider = message.get("provider")
    value = usage.get("cost")
    total = value.get("total") if isinstance(value, dict) else None
    amount = (
        float(total)
        if isinstance(total, (int, float)) and not isinstance(total, bool)
        else None
    )
    is_local = provider == "local"
    return {
        "amount": 0.0 if is_local else amount,
        "currency": "USD",
        "source": "local_zero" if is_local else "pi_estimated_usd",
        "complete": is_local or amount is not None,
    }


def _agent_metrics(
    agent_id: str,
    observations: list[dict[str, Any]],
    source: Mapping[str, Any],
) -> tuple[
    dict[str, Any],
    list[tuple[int, int]],
    list[tuple[int, int]],
]:
    anomalies: list[str] = []
    tool_starts: dict[str, tuple[int, Mapping[str, Any]]] = {}
    tool_intervals: list[tuple[int, int]] = []
    tools: list[dict[str, Any]] = []
    pending_turns: list[dict[str, int | None]] = []
    llm_intervals: list[tuple[int, int]] = []
    llm_calls: list[dict[str, Any]] = []
    token_values: dict[str, list[float]] = {
        name: [] for name in (*TOKEN_FIELDS, "prompt_tokens")
    }
    cost_records: list[dict[str, Any]] = []
    assistant_messages = 0
    tool_errors = 0
    execution_intervals: list[tuple[int, int]] = []
    active_since: int | None = None
    compaction_since: int | None = None
    compaction_intervals: list[tuple[int, int]] = []
    compactions: list[dict[str, Any]] = []
    provider: str | None = None
    model: str | None = None

    for observation in observations:
        event = observation["event"]
        event_type = event.get("type")
        timestamp = observation["observed_at_monotonic_ns"]

        if event_type == "agbench.subagent_spawn_start":
            selector = event.get("model")
            if isinstance(selector, str) and "/" in selector:
                provider, model = selector.split("/", 1)
        if event_type == "agent_start" and active_since is None:
            active_since = timestamp
        if event_type == "agent_settled" and active_since is not None:
            execution_intervals.append((active_since, timestamp))
            active_since = None
        if event_type == "compaction_start":
            compaction_since = timestamp
        if event_type == "compaction_end":
            if compaction_since is not None:
                compaction_intervals.append((compaction_since, timestamp))
            result = event.get("result")
            usage = result.get("usage") if isinstance(result, dict) else None
            record = {
                "reason": event.get("reason"),
                "provider": provider, "model": model,
                "duration_ms": _milliseconds(_duration(compaction_since, timestamp)),
                "aborted": bool(event.get("aborted", False)),
                "error_message": event.get("errorMessage"),
                "tokens": _usage_tokens(usage) if isinstance(usage, dict) else None,
                "cost": _cost({"provider": provider}, usage) if isinstance(usage, dict) else None,
            }
            compactions.append(record)
            if isinstance(usage, dict):
                for name, value in record["tokens"].items():
                    if name in token_values and isinstance(value, (int, float)):
                        token_values[name].append(float(value))
                cost_records.append(record["cost"])
            compaction_since = None

        if event_type == "turn_start":
            pending_turns.append(
                {
                    "turn_start": timestamp,
                    "message_start": None,
                    "first_delta": None,
                }
            )

        if event_type == "message_start" and _assistant_message(event):
            if pending_turns:
                pending_turns[0]["message_start"] = timestamp

        if event_type == "message_update" and pending_turns:
            update = event.get("assistantMessageEvent")
            if (
                isinstance(update, dict)
                and update.get("type") in STREAM_DELTA_TYPES
                and pending_turns[0]["first_delta"] is None
            ):
                pending_turns[0]["first_delta"] = timestamp

        if event_type == "tool_execution_start":
            tool_call_id = event.get("toolCallId")
            if not isinstance(tool_call_id, str):
                anomalies.append("tool_execution_start without toolCallId")
            elif tool_call_id in tool_starts:
                anomalies.append(f"duplicate tool start: {tool_call_id}")
            else:
                tool_starts[tool_call_id] = (timestamp, event)

        if event_type == "tool_execution_end":
            tool_call_id = event.get("toolCallId")
            start = (
                tool_starts.pop(tool_call_id, None)
                if isinstance(tool_call_id, str)
                else None
            )
            if start is None:
                anomalies.append(f"tool end without start: {tool_call_id}")
            else:
                start_time, start_event = start
                tool_intervals.append((start_time, timestamp))
                arguments = start_event.get("args")
                result_present = "result" in event
                result = event.get("result")
                argument_document = arguments if isinstance(arguments, dict) else {}
                argument_bytes = _canonical_bytes(argument_document)
                result_bytes = _canonical_bytes(result) if result_present else None
                tool_name = start_event.get("toolName")
                tools.append(
                    {
                        "tool_call_id": tool_call_id,
                        "tool_name": tool_name,
                        "node": argument_document.get("node"),
                        "duration_ms": _milliseconds(timestamp - start_time),
                        "is_error": bool(event.get("isError", False)),
                        "argument_bytes": len(argument_bytes),
                        "result_bytes": (
                            len(result_bytes) if result_bytes is not None else None
                        ),
                        "call_hash": _digest(
                            str(tool_name).encode("utf-8"), b"\0", argument_bytes
                        ),
                        "result_hash": (
                            _digest(result_bytes) if result_bytes is not None else None
                        ),
                    }
                )
                if event.get("isError") is True:
                    tool_errors += 1

        if event_type != "message_end":
            continue
        message = _assistant_message(event)
        if message is None:
            continue

        provider = message.get("provider") or provider
        model = message.get("model") or model
        assistant_messages += 1
        turn = pending_turns.pop(0) if pending_turns else None
        if turn is None:
            anomalies.append("assistant message_end without turn_start")
        else:
            start_time = turn["turn_start"]
            assert isinstance(start_time, int)
            llm_intervals.append((start_time, timestamp))

        usage = message.get("usage")
        usage_mapping = usage if isinstance(usage, dict) else {}
        tokens = _usage_tokens(usage_mapping)
        for name in token_values:
            value = tokens.get(name)
            if isinstance(value, (int, float)):
                token_values[name].append(float(value))
        cost_record = _cost(message, usage_mapping)
        cost_records.append(cost_record)

        first_delta = turn.get("first_delta") if turn else None
        turn_start = turn.get("turn_start") if turn else None
        stream_ns = _duration(first_delta, timestamp)
        output_tokens = tokens.get("output_tokens")
        llm_calls.append(
            {
                "provider": message.get("provider"),
                "model": message.get("model"),
                "response_id": message.get("responseId"),
                "stop_reason": message.get("stopReason"),
                "llm_call_ms": _milliseconds(_duration(turn_start, timestamp)),
                "observed_ttft_ms": _milliseconds(
                    _duration(turn_start, first_delta)
                ),
                "observed_stream_ms": _milliseconds(stream_ns),
                "observed_output_tokens_per_second": (
                    round(output_tokens / (stream_ns / 1_000_000_000), 3)
                    if isinstance(output_tokens, (int, float))
                    and stream_ns is not None
                    and stream_ns > 0
                    else None
                ),
                "tokens": tokens,
                "cost": cost_record,
            }
        )

    for tool_call_id in tool_starts:
        anomalies.append(f"tool start without end: {tool_call_id}")
    if pending_turns:
        anomalies.extend(
            "turn_start without assistant message_end" for _ in pending_turns
        )

    process_start = _first_timestamp(
        observations, "agbench.subagent_spawn_start"
    )
    process_exit = _last_timestamp(
        observations, "agbench.subagent_process_exit"
    )
    call_counts = Counter(tool["call_hash"] for tool in tools)
    duplicate_calls = sum(count - 1 for count in call_counts.values())
    seen_calls: set[str] = set()
    duplicate_result_bytes = 0
    for tool in tools:
        call_hash = tool["call_hash"]
        if call_hash in seen_calls:
            duplicate_result_bytes += tool["result_bytes"] or 0
        seen_calls.add(call_hash)
    amount_values = [
        item["amount"]
        for item in cost_records
        if isinstance(item["amount"], (int, float))
    ]
    execution_ns = sum(end - start for start, end in execution_intervals) if execution_intervals else None
    llm_union_ns = sum(end - begin for begin, end in _merge_intervals(llm_intervals))
    tool_union_ns = sum(
        end - begin for begin, end in _merge_intervals(tool_intervals)
    )
    llm_tool_overlap_ns = _overlap(llm_intervals, tool_intervals)
    agent_tokens = {
        name: (sum(values) if values else None)
        for name, values in token_values.items()
    }
    agent_prompt = agent_tokens["prompt_tokens"]
    agent_cached = agent_tokens["cached_input_tokens"]
    agent_tokens["cache_hit_ratio"] = (
        round(agent_cached / agent_prompt, 6)
        if isinstance(agent_cached, (int, float))
        and isinstance(agent_prompt, (int, float))
        and agent_prompt > 0
        else None
    )

    return (
        {
            "agent_id": agent_id,
            "parent_agent_id": source.get("parent_agent_id"),
            "parent_tool_call_id": source.get("parent_tool_call_id"),
            "parent_tool_call_ids": list(dict.fromkeys(
                item["source"]["parent_tool_call_id"] for item in observations
                if isinstance(item["source"].get("parent_tool_call_id"), str)
            )),
            "execution_ms": _milliseconds(execution_ns),
            "process_wall_ms": _milliseconds(
                _duration(process_start, process_exit)
            ),
            "turn_count": len(llm_intervals),
            "assistant_message_count": assistant_messages,
            "observed_llm_turns": {
                "count": len(llm_intervals),
                **_interval_stats(llm_intervals),
            },
            "llm_calls": llm_calls,
            "compactions": compactions,
            "tokens": agent_tokens,
            "cost": {
                "amount": sum(amount_values) if amount_values else None,
                "currency": "USD",
                "sources": sorted({item["source"] for item in cost_records}),
                "complete": bool(cost_records)
                and all(item["complete"] for item in cost_records),
            },
            "tools": {
                "call_count": len(tools),
                "error_count": tool_errors,
                "argument_bytes": sum(tool["argument_bytes"] for tool in tools),
                "result_bytes": sum(tool["result_bytes"] or 0 for tool in tools),
                **_interval_stats(tool_intervals),
                "calls": tools,
            },
            "redundancy": {
                "unique_tool_calls": len(call_counts),
                "duplicate_tool_calls": duplicate_calls,
                "duplicate_tool_call_ratio": (
                    round(duplicate_calls / len(tools), 6) if tools else 0.0
                ),
                "duplicate_result_bytes": duplicate_result_bytes,
            },
            "activity": {
                "session_active_ms": _milliseconds(execution_ns),
                "llm_active_union_ms": _milliseconds(llm_union_ns),
                "compaction_active_union_ms": _interval_stats(compaction_intervals)["active_union_ms"],
                "tool_active_union_ms": _milliseconds(tool_union_ns),
                "llm_tool_overlap_ms": _milliseconds(
                    llm_tool_overlap_ns
                ),
                "unattributed_active_ms": _milliseconds(
                    max(
                        0,
                        (execution_ns or 0) - sum(
                            end - start for start, end in _merge_intervals(
                                [*llm_intervals, *tool_intervals, *compaction_intervals]
                            )
                        ),
                    )
                ),
            },
            "anomalies": anomalies,
        },
        execution_intervals,
        llm_intervals,
    )


def calculate_metrics(events_path: str | Path) -> dict[str, Any]:
    """Calculate the derived metrics document for an attempt.

    Args:
        events_path: `events.jsonl` or its containing attempt directory.

    Returns:
        A JSON-compatible metrics document with `schema_version: 1`.

    Raises:
        MetricsError: The input is unreadable or the observation schema is invalid.
    """

    path = Path(events_path).resolve()
    if path.is_dir():
        path = path / "events.jsonl"
    observations = _load_observations(path)
    attempt_ids = {item.get("attempt_id") for item in observations}
    if len(attempt_ids) != 1:
        raise MetricsError("events must contain exactly one attempt_id")

    runner = [
        item for item in observations if item["source"].get("kind") == "runner"
    ]
    root = [
        item
        for item in observations
        if item["source"].get("kind") == "pi_rpc_stdout"
    ]
    child_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for observation in observations:
        source = observation["source"]
        agent_id = source.get("agent_id")
        if source.get("kind") == "pi_subagent" and isinstance(agent_id, str):
            child_groups[agent_id].append(observation)

    root_metrics, _, root_llm_intervals = _agent_metrics(
        "root",
        root,
        {"parent_agent_id": None, "parent_tool_call_id": None},
    )
    child_metrics: list[dict[str, Any]] = []
    child_intervals: list[tuple[int, int]] = []
    all_llm_intervals = list(root_llm_intervals)
    for agent_id, records in sorted(child_groups.items()):
        metrics, intervals, llm_intervals = _agent_metrics(
            agent_id, records, records[0]["source"]
        )
        child_metrics.append(metrics)
        child_intervals.extend(intervals)
        all_llm_intervals.extend(llm_intervals)

    reward: float | None = None
    persistent_state: dict[str, Any] | None = None
    for observation in reversed(runner):
        event = observation["event"]
        if event.get("type") == "runner.attempt_end":
            value = event.get("reward")
            if isinstance(value, (int, float)):
                reward = float(value)
        if (
            persistent_state is None
            and event.get("type") == "runner.state_snapshot"
        ):
            persistent_state = {
                "mode": event.get("state_mode"),
                "nodes": event.get("nodes"),
            }
        if reward is not None and persistent_state is not None:
            break

    all_agents = [root_metrics, *child_metrics]

    def total_optional(path_fields: tuple[str, ...]) -> float | int | None:
        values: list[float | int] = []
        for agent in all_agents:
            value: Any = agent
            for field in path_fields:
                value = value[field]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                values.append(value)
        return sum(values) if values else None

    cost_amounts = [
        agent["cost"]["amount"]
        for agent in all_agents
        if isinstance(agent["cost"]["amount"], (int, float))
    ]
    total_tokens = {
        name: total_optional(("tokens", name))
        for name in (*TOKEN_FIELDS, "prompt_tokens")
    }
    total_prompt = total_tokens["prompt_tokens"]
    total_cached = total_tokens["cached_input_tokens"]
    total_tokens["cache_hit_ratio"] = (
        round(total_cached / total_prompt, 6)
        if isinstance(total_cached, (int, float))
        and isinstance(total_prompt, (int, float))
        and total_prompt > 0
        else None
    )
    agents_with_calls = [agent for agent in all_agents if agent["llm_calls"] or agent["compactions"]]
    all_tool_calls = [
        tool
        for agent in all_agents
        for tool in agent["tools"]["calls"]
    ]
    global_call_counts = Counter(
        tool["call_hash"] for tool in all_tool_calls
    )
    global_duplicate_calls = sum(
        count - 1 for count in global_call_counts.values()
    )
    seen_global_calls: set[str] = set()
    global_duplicate_result_bytes = 0
    for tool in all_tool_calls:
        call_hash = tool["call_hash"]
        if call_hash in seen_global_calls:
            global_duplicate_result_bytes += tool["result_bytes"] or 0
        seen_global_calls.add(call_hash)
    return {
        "schema_version": 1,
        "kind": "agbench.attempt_metrics",
        "attempt_id": next(iter(attempt_ids)),
        "reward": reward,
        "attempt_wall_ms": _milliseconds(
            _duration(
                _first_timestamp(runner, "runner.attempt_start"),
                _last_timestamp(runner, "runner.attempt_end"),
            )
        ),
        "agent_execution_ms": _milliseconds(
            _duration(
                _first_timestamp(runner, "runner.prompt_send_end"),
                _last_timestamp(root, "agent_settled"),
            )
        ),
        "agent_count": 1 + len(child_metrics),
        "persistent_state": persistent_state,
        "totals": {
            "turn_count": sum(agent["turn_count"] for agent in all_agents),
            "tool_call_count": sum(
                agent["tools"]["call_count"] for agent in all_agents
            ),
            "tool_error_count": sum(
                agent["tools"]["error_count"] for agent in all_agents
            ),
            "tool_argument_bytes": sum(
                agent["tools"]["argument_bytes"] for agent in all_agents
            ),
            "tool_result_bytes": sum(
                agent["tools"]["result_bytes"] for agent in all_agents
            ),
            "llm": _interval_stats(all_llm_intervals),
            "redundancy": {
                "unique_tool_calls": len(global_call_counts),
                "duplicate_tool_calls": global_duplicate_calls,
                "duplicate_tool_call_ratio": (
                    round(global_duplicate_calls / len(all_tool_calls), 6)
                    if all_tool_calls
                    else 0.0
                ),
                "duplicate_result_bytes": global_duplicate_result_bytes,
            },
            "tokens": total_tokens,
            "cost": {
                "amount": sum(cost_amounts) if cost_amounts else None,
                "currency": "USD",
                "sources": sorted(
                    {
                        source
                        for agent in all_agents
                        for source in agent["cost"]["sources"]
                    }
                ),
                "complete": bool(agents_with_calls) and all(
                    agent["cost"]["complete"]
                    for agent in agents_with_calls
                ),
            },
        },
        "root": root_metrics,
        "subagents": {
            "count": len(child_metrics),
            "execution": _interval_stats(child_intervals),
            "agents": child_metrics,
        },
    }


def write_metrics(
    events_path: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    """Generate an exclusive `metrics.json` artifact from events.

    Args:
        events_path: Source observation JSONL path.
        output_path: Derived artifact path, which must not already exist.

    Returns:
        The written metrics document.

    Raises:
        MetricsError: The input is invalid, the output exists, or writing fails.
    """

    document = calculate_metrics(events_path)
    path = Path(output_path)
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(document, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    except FileExistsError as error:
        raise MetricsError(f"metrics output already exists: {path}") from error
    except OSError as error:
        raise MetricsError(f"cannot write metrics: {path}") from error
    return document


def main() -> None:
    """Run the attempt metrics CLI."""

    parser = argparse.ArgumentParser(
        description="Inspect AgBench metrics from events.jsonl."
    )
    parser.add_argument(
        "events", help="Path to events.jsonl or its attempt directory."
    )
    arguments = parser.parse_args()
    print(
        json.dumps(
            calculate_metrics(arguments.events),
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
