"""Provide a deterministic JSONL process for Pi RPC transport tests."""

import json
import os
import sys
import time


MODE = os.environ.get("FAKE_PI_RPC_MODE", "normal")


def _emit(value: object) -> None:
    sys.stdout.write(
        json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        + "\n"
    )
    sys.stdout.flush()


def _write_subagent_frame(value: object) -> None:
    raw_fd = os.environ.get(
        "AGBENCH_SUBAGENT_EVENT_FD"
    )

    if raw_fd is None:
        raise RuntimeError(
            "subagent event FD is unavailable"
        )

    payload = (
        json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        + b"\n"
    )
    offset = 0

    while offset < len(payload):
        offset += os.write(
            int(raw_fd),
            payload[offset:],
        )


def _emit_subagent_events() -> None:
    frames = (
        {
            "schema_version": 1,
            "agent_id": "root/call-subagent/1",
            "parent_agent_id": "root",
            "parent_tool_call_id": "call-subagent",
            "child_sequence": 1,
            "event": {
                "type": "agent_start",
                "future": {"preserved": True},
            },
        },
        {
            "schema_version": 1,
            "agent_id": "root/call-subagent/2",
            "parent_agent_id": "root",
            "parent_tool_call_id": "call-subagent",
            "child_sequence": 1,
            "event": {"type": "agent_start"},
        },
        {
            "schema_version": 1,
            "agent_id": "root/call-subagent/1",
            "parent_agent_id": "root",
            "parent_tool_call_id": "call-subagent",
            "child_sequence": 2,
            "event": {
                "type": "tool_execution_start",
                "toolCallId": "child-read-1",
            },
        },
    )

    for frame in frames:
        _write_subagent_frame(frame)


def main() -> None:
    """Read JSONL commands and produce deterministic responses."""

    for line in sys.stdin:
        command = json.loads(line)
        command_type = command.get("type")

        if command_type == "get_state":
            if MODE == "readiness-timeout":
                continue
            if MODE == "deadline":
                _emit({
                    "type": "fixture.deadline",
                    "deadline_ns": os.environ.get("AGBENCH_PI_STARTUP_DEADLINE_NS"),
                    "deadline_file": os.environ.get("AGBENCH_PI_STARTUP_DEADLINE_FILE"),
                    "now_ns": str(time.monotonic_ns()),
                })
            if MODE == "invalid-json":
                sys.stdout.write("not-json\n")
                sys.stdout.flush()
                continue

            sys.stderr.write("fake stderr line\n")
            sys.stderr.flush()

            if MODE == "subagent-events":
                _emit_subagent_events()
            elif MODE == "invalid-subagent-events":
                raw_fd = int(
                    os.environ[
                        "AGBENCH_SUBAGENT_EVENT_FD"
                    ]
                )
                os.write(raw_fd, b"not-json\n")

            _emit(
                {
                    "type": "future_startup_event",
                    "detail": {"preserved": True},
                }
            )
            _emit(
                {
                    "id": command.get("id"),
                    "type": "response",
                    "command": "get_state",
                    "success": MODE != "readiness-failure",
                    "data": {
                        "isStreaming": False,
                    },
                }
            )
            continue

        if command_type == "echo":
            _emit(
                {
                    "id": command.get("id"),
                    "type": "response",
                    "command": "echo",
                    "success": True,
                    "data": {
                        "message": command.get("message"),
                    },
                }
            )
            continue

        if command_type == "prompt":
            _emit(
                {
                    "id": command.get("id"),
                    "type": "response",
                    "command": "prompt",
                    "success": (
                        MODE != "prompt-rejection"
                    ),
                }
            )

            if MODE in {
                "prompt-rejection",
                "prompt-timeout",
            }:
                continue

            _emit({"type": "agent_start"})
            _emit({"type": "turn_start"})
            _emit(
                {
                    "type": "message_end",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "type": "toolCall",
                                "id": "call-1",
                                "name": "read",
                                "arguments": {
                                    "path": "hello.md",
                                },
                            }
                        ],
                    },
                }
            )
            _emit({"type": "turn_end"})
            _emit({"type": "turn_start"})
            _emit(
                {
                    "type": "message_end",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "type": "thinking",
                                "thinking": "hidden",
                            },
                            {
                                "type": "text",
                                "text": "hello ",
                            },
                            {
                                "type": "text",
                                "text": "\u4e16\u754c",
                            },
                        ],
                    },
                }
            )
            _emit({"type": "turn_end"})
            _emit(
                {
                    "type": "agent_end",
                    "messages": [],
                    "willRetry": False,
                }
            )
            _emit({"type": "agent_settled"})
            continue

        if command_type == "abort":
            _emit(
                {
                    "id": command.get("id"),
                    "type": "response",
                    "command": "abort",
                    "success": True,
                }
            )


if __name__ == "__main__":
    main()
