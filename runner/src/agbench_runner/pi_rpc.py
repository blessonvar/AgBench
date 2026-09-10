"""Control Pi RPC processes and JSONL transport."""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
import os
from pathlib import Path
import time
from types import TracebackType

from agbench_runner.events import (
    EventError,
    EventSource,
    EventWriter,
    ObservationTime,
    capture_observation_time,
)


DEFAULT_LINE_LIMIT = 64 * 1024 * 1024
DEFAULT_STARTUP_TIMEOUT = 120.0
DEFAULT_SHUTDOWN_TIMEOUT = 10.0
DEFAULT_RUN_TIMEOUT = 3600.0
SUBAGENT_EVENT_FD_ENV = (
    "AGBENCH_SUBAGENT_EVENT_FD"
)


class PiRpcError(RuntimeError):
    """Indicate a Pi RPC process or transport operation failure."""


class PiRpcProtocolError(PiRpcError):
    """Indicate invalid root or subagent JSONL transport."""


@dataclass(frozen=True, slots=True)
class PiPromptResult:
    """Store the authoritative result of a settled prompt."""

    request_id: str
    response: dict[str, object]
    settled_event: dict[str, object]
    final_message: dict[str, object] | None
    final_text: str


def _remove_record_delimiter(
    line: bytes,
) -> bytes:
    if line.endswith(b"\n"):
        line = line[:-1]

    if line.endswith(b"\r"):
        line = line[:-1]

    return line


def _extract_assistant_text(
    message: Mapping[str, object] | None,
) -> str:
    if message is None:
        return ""

    content = message.get("content")

    if isinstance(content, str):
        return content

    if not isinstance(content, list):
        return ""

    text_parts: list[str] = []

    for block in content:
        if (
            isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        ):
            text_parts.append(block["text"])

    return "".join(text_parts)


def _parse_subagent_event_frame(
    text: str,
) -> tuple[EventSource, int, dict[str, object]]:
    """Validate a subagent event frame from the dedicated FD."""

    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise PiRpcProtocolError(
            "subagent event frame is not valid JSON",
        ) from error

    if not isinstance(value, dict):
        raise PiRpcProtocolError(
            "subagent event frame must be a JSON object",
        )

    if value.get("schema_version") != 1:
        raise PiRpcProtocolError(
            "subagent event frame requires schema_version 1",
        )

    child_sequence = value.get("child_sequence")

    if (
        isinstance(child_sequence, bool)
        or not isinstance(child_sequence, int)
        or child_sequence < 1
    ):
        raise PiRpcProtocolError(
            "subagent event frame requires a positive "
            "child_sequence",
        )

    event_value = value.get("event")

    if not isinstance(event_value, dict):
        raise PiRpcProtocolError(
            "subagent event frame.event must be an object",
        )

    event = {
        str(key): item
        for key, item in event_value.items()
    }
    event_type = event.get("type")

    if (
        not isinstance(event_type, str)
        or not event_type
    ):
        raise PiRpcProtocolError(
            "subagent event frame.event.type must be "
            "a non-empty string",
        )

    try:
        source = EventSource(
            kind="pi_subagent",
            agent_id=value.get("agent_id"),
            parent_agent_id=value.get(
                "parent_agent_id"
            ),
            parent_tool_call_id=value.get(
                "parent_tool_call_id"
            ),
        )
    except EventError as error:
        raise PiRpcProtocolError(
            "subagent event frame has invalid source",
        ) from error

    if source.parent_agent_id != "root":
        raise PiRpcProtocolError(
            "subagent event frame parent_agent_id "
            "must be root in V1",
        )

    return source, child_sequence, event


class PiRpcProcess:
    """Manage a Pi RPC subprocess.

    Handle process startup, readiness handshakes, JSONL command writes, stdout event
    reads, stderr draining, and dedicated subagent event FD collection. Only one
    coroutine may call `read_event()` or `wait_for_response()` at a time.

    Args:
        command: Argv for the Agent application under test.
        working_directory: Agent process working directory.
        event_writer: Open attempt EventWriter.
        environment: Variables added to or overriding the current process environment.
        startup_timeout: Readiness handshake timeout in seconds.
        startup_deadline_path: Optional host runtime file passing this startup's
            monotonic deadline to a container worker sharing the same Linux kernel.
        shutdown_timeout: Graceful shutdown timeout in seconds.
        line_limit: Byte limit for one RPC JSONL record.
        multiplexed_stderr: Whether to parse framed stderr and subagent events emitted
            on stderr by the Agent container wrapper.

    Raises:
        PiRpcError: Configuration is invalid or a process operation fails.
    """

    def __init__(
        self,
        command: Sequence[str],
        working_directory: str | Path,
        event_writer: EventWriter,
        *,
        environment: Mapping[str, str] | None = None,
        startup_timeout: float = DEFAULT_STARTUP_TIMEOUT,
        startup_deadline_path: str | Path | None = None,
        shutdown_timeout: float = DEFAULT_SHUTDOWN_TIMEOUT,
        line_limit: int = DEFAULT_LINE_LIMIT,
        multiplexed_stderr: bool = False,
    ) -> None:
        if (
            not command
            or not all(
                isinstance(argument, str)
                and argument
                for argument in command
            )
        ):
            raise PiRpcError(
                "Pi RPC command must be a "
                "non-empty sequence of strings",
            )

        resolved_working_directory = Path(
            working_directory
        ).resolve()

        if not resolved_working_directory.is_dir():
            raise PiRpcError(
                "Pi RPC working directory "
                f"does not exist: "
                f"{resolved_working_directory}",
            )

        if startup_timeout <= 0:
            raise PiRpcError(
                "startup timeout must be positive",
            )

        if shutdown_timeout <= 0:
            raise PiRpcError(
                "shutdown timeout must be positive",
            )

        if line_limit <= 0:
            raise PiRpcError(
                "line limit must be positive",
            )

        process_environment = os.environ.copy()

        if environment is not None:
            for name, value in environment.items():
                if (
                    not isinstance(name, str)
                    or not name
                    or not isinstance(value, str)
                ):
                    raise PiRpcError(
                        "Pi RPC environment must map "
                        "non-empty strings to strings",
                    )

                process_environment[name] = value

        self._command = tuple(command)
        self._working_directory = (
            resolved_working_directory
        )
        self._event_writer = event_writer
        self._environment = process_environment
        self._startup_timeout = startup_timeout
        self._startup_deadline_path = (
            Path(startup_deadline_path)
            if startup_deadline_path is not None else None
        )
        self._shutdown_timeout = shutdown_timeout
        self._line_limit = line_limit
        self._multiplexed_stderr = multiplexed_stderr

        self._process: (
            asyncio.subprocess.Process | None
        ) = None
        self._stderr_task: (
            asyncio.Task[None] | None
        ) = None
        self._subagent_event_task: (
            asyncio.Task[None] | None
        ) = None
        self._subagent_event_transport: (
            asyncio.ReadTransport | None
        ) = None
        self._subagent_protocol_error: (
            PiRpcProtocolError | None
        ) = None
        self._subagent_sequences: dict[
            str,
            int,
        ] = {}
        self._closed = False
        self._prompt_started = False

        self._runner_source = EventSource(
            kind="runner"
        )
        self._stdout_source = EventSource(
            kind="pi_rpc_stdout",
            agent_id="root",
        )
        self._stderr_source = EventSource(
            kind="pi_rpc_stderr",
            agent_id="root",
        )

    @property
    def process_id(self) -> int | None:
        """Return the Pi process ID, or `None` if it has not started."""

        if self._process is None:
            return None

        return self._process.pid

    @property
    def return_code(self) -> int | None:
        """Return the Pi process return code, or `None` while it is running."""

        if self._process is None:
            return None

        return self._process.returncode

    async def __aenter__(self) -> "PiRpcProcess":
        await self.start()
        return self

    async def __aexit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()

    async def start(self) -> None:
        """Start the Pi process and complete the `get_state` readiness handshake.

        Raises:
            PiRpcError: The process cannot start, exits early, the handshake times
                out, or its response indicates failure.
            PiRpcProtocolError: Pi stdout contains an invalid JSONL record.
        """

        if self._closed:
            raise PiRpcError(
                "Pi RPC process is already closed",
            )

        if self._process is not None:
            raise PiRpcError(
                "Pi RPC process is already started",
            )

        deadline_ns = time.monotonic_ns() + int(
            self._startup_timeout * 1_000_000_000
        )
        if self._startup_deadline_path is not None:
            try:
                with self._startup_deadline_path.open(
                    "x", encoding="utf-8"
                ) as stream:
                    json.dump(
                        {"deadline_monotonic_ns": str(deadline_ns)}, stream
                    )
            except OSError as error:
                raise PiRpcError("cannot write Pi startup deadline") from error

        self._event_writer.record(
            self._runner_source,
            {
                "type": (
                    "runner.agent_process_spawn_start"
                ),
                "startup_timeout_seconds": self._startup_timeout,
                "startup_deadline_monotonic_ns": str(deadline_ns),
            },
        )

        if os.name != "posix" and not self._multiplexed_stderr:
            raise PiRpcError(
                "subagent event FD requires a POSIX host",
            )

        process_environment = self._environment.copy()
        process_environment["AGBENCH_PI_STARTUP_DEADLINE_NS"] = str(
            deadline_ns
        )
        subagent_read_fd: int | None = None
        subagent_write_fd: int | None = None

        if not self._multiplexed_stderr:
            try:
                subagent_read_fd, subagent_write_fd = os.pipe()
            except OSError as error:
                raise PiRpcError(
                    "cannot create subagent event pipe",
                ) from error

            process_environment[
                SUBAGENT_EVENT_FD_ENV
            ] = str(subagent_write_fd)

        try:
            self._process = (
                await asyncio.create_subprocess_exec(
                    *self._command,
                    cwd=self._working_directory,
                    env=process_environment,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    limit=self._line_limit,
                    pass_fds=(
                        ()
                        if subagent_write_fd is None
                        else (subagent_write_fd,)
                    ),
                )
            )
        except (OSError, ValueError) as error:
            if subagent_read_fd is not None:
                os.close(subagent_read_fd)
            self._event_writer.record(
                self._runner_source,
                {
                    "type": "runner.failure",
                    "stage": "agent_process_spawn",
                    "message": str(error),
                },
            )
            raise PiRpcError(
                "cannot start Pi RPC process",
            ) from error
        finally:
            if subagent_write_fd is not None:
                os.close(subagent_write_fd)

        process = self._process

        if subagent_read_fd is not None:
            self._subagent_event_task = (
                asyncio.create_task(
                    self._drain_subagent_events(
                        subagent_read_fd
                    ),
                    name="agbench-pi-subagent-events",
                )
            )

        if (
            process.stdin is None
            or process.stdout is None
            or process.stderr is None
        ):
            await self.close()
            raise PiRpcError(
                "Pi RPC process pipes are unavailable",
            )

        self._stderr_task = asyncio.create_task(
            self._drain_stderr(),
            name="agbench-pi-rpc-stderr",
        )

        self._event_writer.record(
            self._runner_source,
            {
                "type": (
                    "runner.agent_process_spawn_end"
                ),
                "process_id": process.pid,
            },
        )

        readiness_id = "agbench-readiness"

        try:
            remaining = (deadline_ns - time.monotonic_ns()) / 1_000_000_000
            if remaining <= 0:
                raise TimeoutError
            async with asyncio.timeout(remaining):
                await self.send_command(
                    {"id": readiness_id, "type": "get_state"}
                )
                response = await self.wait_for_response(
                    readiness_id
                )
                if time.monotonic_ns() >= deadline_ns:
                    raise TimeoutError
        except TimeoutError as error:
            self._event_writer.record(
                self._runner_source,
                {
                    "type": "runner.failure",
                    "stage": "agent_startup",
                    "message": "Pi RPC readiness handshake timed out",
                    "startup_timeout_seconds": self._startup_timeout,
                },
            )
            await self.close()
            raise PiRpcError(
                "Pi RPC readiness handshake timed out",
            ) from error
        except BaseException:
            await self.close()
            raise

        if response.get("success") is not True:
            await self.close()
            raise PiRpcError(
                "Pi RPC readiness handshake failed",
            )

        self._event_writer.record(
            self._runner_source,
            {
                "type": "runner.rpc_ready",
                "process_id": process.pid,
            },
        )

    async def run_prompt(
        self,
        request_id: str,
        message: str,
        *,
        timeout: float | None = DEFAULT_RUN_TIMEOUT,
    ) -> PiPromptResult:
        """Send the benchmark prompt and wait until the Agent fully settles.

        Args:
            request_id: Prompt command correlation ID.
            message: Workload instruction text.
            timeout: Hard timeout in seconds from sending the prompt to settling.
                `None` disables the deadline.

        Returns:
            Prompt acceptance, settled event, and final assistant response.

        Raises:
            PiRpcError: Inputs are invalid, the prompt is rejected, execution times
                out, the process exits early, or the result lifecycle is incomplete.
            PiRpcProtocolError: Pi stdout contains an invalid JSONL record.
        """

        if self._prompt_started:
            raise PiRpcError(
                "Pi RPC process already received "
                "a benchmark prompt",
            )

        if not request_id:
            raise PiRpcError(
                "prompt request ID must not be empty",
            )

        if not message.strip():
            raise PiRpcError(
                "prompt message must not be empty",
            )

        if timeout is not None and timeout <= 0:
            raise PiRpcError(
                "prompt timeout must be positive",
            )

        self._require_running_process()
        self._prompt_started = True

        try:
            async with asyncio.timeout(timeout):
                return await self._run_prompt(
                    request_id=request_id,
                    message=message,
                )
        except TimeoutError as error:
            self._event_writer.record(
                self._runner_source,
                {
                    "type": "runner.failure",
                    "stage": "prompt_run_timeout",
                    "request_id": request_id,
                    "message": (
                        "Agent did not settle "
                        "before timeout"
                    ),
                },
            )

            abort_failure: PiRpcError | None = None

            try:
                await self.send_command(
                    {
                        "id": f"{request_id}-abort",
                        "type": "abort",
                    }
                )
            except PiRpcError as abort_error:
                abort_failure = abort_error

            timeout_error = PiRpcError(
                "Pi Agent execution timed out",
            )

            if abort_failure is not None:
                timeout_error.add_note(
                    f"abort failure: {abort_failure}"
                )

            raise timeout_error from error
        except PiRpcError as error:
            self._event_writer.record(
                self._runner_source,
                {
                    "type": "runner.failure",
                    "stage": "prompt_run",
                    "request_id": request_id,
                    "message": str(error),
                },
            )
            raise

    async def _run_prompt(
        self,
        request_id: str,
        message: str,
    ) -> PiPromptResult:
        self._event_writer.record(
            self._runner_source,
            {
                "type": "runner.prompt_send_start",
                "request_id": request_id,
            },
        )

        await self.send_command(
            {
                "id": request_id,
                "type": "prompt",
                "message": message,
            }
        )

        self._event_writer.record(
            self._runner_source,
            {
                "type": "runner.prompt_send_end",
                "request_id": request_id,
            },
        )

        prompt_response: dict[str, object] | None = None
        final_message: dict[str, object] | None = None

        while True:
            event = await self.read_event()
            event_type = event.get("type")

            if (
                event_type == "response"
                and event.get("id") == request_id
            ):
                prompt_response = event

                if event.get("success") is not True:
                    raise PiRpcError(
                        "Pi rejected benchmark prompt",
                    )

                continue

            if event_type == "message_end":
                message_value = event.get("message")

                if (
                    isinstance(message_value, dict)
                    and message_value.get("role")
                    == "assistant"
                ):
                    final_message = {
                        str(key): value
                        for key, value
                        in message_value.items()
                    }

                continue

            if event_type != "agent_settled":
                continue

            if prompt_response is None:
                raise PiRpcProtocolError(
                    "agent_settled arrived before "
                    "prompt acceptance response",
                )

            return PiPromptResult(
                request_id=request_id,
                response=prompt_response,
                settled_event=event,
                final_message=final_message,
                final_text=_extract_assistant_text(
                    final_message
                ),
            )

    async def send_command(
        self,
        command: Mapping[str, object],
    ) -> None:
        """Write a JSONL command to Pi stdin.

        Args:
            command: RPC command object containing a nonempty `type`.

        Raises:
            PiRpcError: The process is not running, the command is invalid, JSON
                serialization fails, or writing to stdin fails.
        """

        process = self._require_running_process()
        stdin = process.stdin

        if stdin is None:
            raise PiRpcError(
                "Pi RPC stdin is unavailable",
            )

        command_type = command.get("type")

        if (
            not isinstance(command_type, str)
            or not command_type
        ):
            raise PiRpcError(
                "Pi RPC command.type must be "
                "a non-empty string",
            )

        try:
            serialized = json.dumps(
                dict(command),
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
        except (TypeError, ValueError) as error:
            raise PiRpcError(
                "Pi RPC command is not JSON serializable",
            ) from error

        try:
            stdin.write(
                serialized.encode("utf-8")
                + b"\n"
            )
            await stdin.drain()
        except (
            BrokenPipeError,
            ConnectionError,
            OSError,
        ) as error:
            raise PiRpcError(
                "cannot write Pi RPC command",
            ) from error

    async def read_event(
        self,
    ) -> dict[str, object]:
        """Read, parse, and record one Pi stdout JSONL event.

        Capture the timestamp after stdout `readline()` returns and before UTF-8
        decoding and JSON parsing.

        Returns:
            The recorded Pi RPC event object.

        Raises:
            PiRpcError: The process has not started or stdout ends early.
            PiRpcProtocolError: The record is not a valid UTF-8 JSON object or lacks
                a nonempty `type`.
        """

        process = self._require_started_process()
        stdout = process.stdout

        if stdout is None:
            raise PiRpcError(
                "Pi RPC stdout is unavailable",
            )

        try:
            line = await stdout.readline()
        except (
            ValueError,
            asyncio.LimitOverrunError,
        ) as error:
            raise PiRpcProtocolError(
                "Pi RPC stdout record exceeds "
                "the configured line limit",
            ) from error

        observed_time = capture_observation_time()

        if line == b"":
            return_code = await process.wait()
            raise PiRpcError(
                "Pi RPC stdout closed before "
                f"completion,return code: {return_code}",
            )

        record = _remove_record_delimiter(line)

        try:
            text = record.decode("utf-8")
            value = json.loads(text)
        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
        ) as error:
            self._record_protocol_error(
                record.decode(
                    "utf-8",
                    errors="replace",
                ),
                observed_time,
            )
            raise PiRpcProtocolError(
                "Pi RPC stdout contains an invalid "
                "JSONL record",
            ) from error

        if not isinstance(value, dict):
            self._record_protocol_error(
                text,
                observed_time,
            )
            raise PiRpcProtocolError(
                "Pi RPC stdout record must be "
                "a JSON object",
            )

        event = {
            str(key): item
            for key, item in value.items()
        }
        event_type = event.get("type")

        if (
            not isinstance(event_type, str)
            or not event_type
        ):
            self._record_protocol_error(
                text,
                observed_time,
            )
            raise PiRpcProtocolError(
                "Pi RPC stdout event.type must be "
                "a non-empty string",
            )

        self._event_writer.record(
            self._stdout_source,
            event,
            observed_time=observed_time,
        )

        return event

    async def wait_for_response(
        self,
        request_id: str,
    ) -> dict[str, object]:
        """Read events until a response matches the requested ID.

        All other Pi events encountered while waiting are still written to
        `events.jsonl`.

        Args:
            request_id: RPC command correlation ID.

        Returns:
            The matching response event.

        Raises:
            PiRpcError: The request ID is invalid or the process exits early.
            PiRpcProtocolError: An invalid protocol record is read.
        """

        if not request_id:
            raise PiRpcError(
                "request ID must not be empty",
            )

        while True:
            event = await self.read_event()

            if (
                event.get("type") == "response"
                and event.get("id") == request_id
            ):
                return event

    async def close(self) -> None:
        """Close stdin and wait for the Pi process to exit.

        If the graceful timeout expires, send terminate and wait for the same timeout
        again. Send kill if the process still has not exited.

        This operation is idempotent.
        """

        if self._closed:
            return

        self._closed = True
        process = self._process

        if process is None:
            return

        stdin = process.stdin

        if stdin is not None:
            stdin.close()

            try:
                await stdin.wait_closed()
            except (
                BrokenPipeError,
                ConnectionError,
                OSError,
            ):
                pass

        try:
            async with asyncio.timeout(
                self._shutdown_timeout
            ):
                await process.wait()
        except TimeoutError:
            try:
                process.terminate()
            except ProcessLookupError:
                pass

            try:
                async with asyncio.timeout(
                    self._shutdown_timeout
                ):
                    await process.wait()
            except TimeoutError:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()

        stderr_task = self._stderr_task
        self._stderr_task = None

        if stderr_task is not None:
            await stderr_task

        subagent_event_task = (
            self._subagent_event_task
        )
        self._subagent_event_task = None

        if subagent_event_task is not None:
            try:
                async with asyncio.timeout(
                    self._shutdown_timeout
                ):
                    await asyncio.shield(
                        subagent_event_task
                    )
            except TimeoutError:
                transport = (
                    self._subagent_event_transport
                )
                if transport is not None:
                    transport.close()
                await subagent_event_task

        self._subagent_event_transport = None

        if self._subagent_protocol_error is not None:
            raise self._subagent_protocol_error

    def _require_started_process(
        self,
    ) -> asyncio.subprocess.Process:
        process = self._process

        if process is None:
            raise PiRpcError(
                "Pi RPC process is not started",
            )

        return process

    def _require_running_process(
        self,
    ) -> asyncio.subprocess.Process:
        process = self._require_started_process()

        if process.returncode is not None:
            raise PiRpcError(
                "Pi RPC process is not running,"
                f"return code: {process.returncode}",
            )

        return process

    def _record_protocol_error(
        self,
        raw_line: str,
        observed_time: ObservationTime,
    ) -> None:
        self._event_writer.record(
            self._stdout_source,
            {
                "type": "runner.protocol_error",
                "raw_line": raw_line,
            },
            observed_time=observed_time,
        )

    async def _drain_stderr(self) -> None:
        process = self._require_started_process()
        stderr = process.stderr

        if stderr is None:
            return

        while True:
            line = await stderr.readline()
            observed_time = capture_observation_time()

            if line == b"":
                return

            text = _remove_record_delimiter(
                line
            ).decode(
                "utf-8",
                errors="replace",
            )

            if self._multiplexed_stderr and (
                self._record_wrapper_frame(
                    text,
                    observed_time,
                )
            ):
                continue

            self._record_stderr(text, observed_time)

    def _record_stderr(
        self,
        text: str,
        observed_time: ObservationTime,
    ) -> None:
        self._event_writer.record(
            self._stderr_source,
            {
                "type": "process.stderr",
                "text": text,
            },
            observed_time=observed_time,
        )

    def _record_wrapper_frame(
        self,
        text: str,
        observed_time: ObservationTime,
    ) -> bool:
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            return False

        if not isinstance(value, dict) or value.get(
            "kind"
        ) != "agbench.pi_wrapper":
            return False

        if value.get("schema_version") != 1:
            self._record_subagent_protocol_error(
                "Pi wrapper frame requires schema_version 1",
                text,
                observed_time,
                cause=PiRpcProtocolError(
                    "invalid Pi wrapper schema version"
                ),
            )
            return True

        channel = value.get("channel")
        if channel == "stderr" and isinstance(
            value.get("text"), str
        ):
            self._record_stderr(value["text"], observed_time)
            return True

        if channel == "subagent_event" and isinstance(
            value.get("record"), str
        ):
            self._record_subagent_event(
                value["record"], observed_time
            )
            return True

        self._record_subagent_protocol_error(
            "Pi wrapper frame has invalid channel payload",
            text,
            observed_time,
            cause=PiRpcProtocolError(
                "invalid Pi wrapper channel payload"
            ),
        )
        return True

    def _record_subagent_event(
        self,
        text: str,
        observed_time: ObservationTime,
    ) -> None:
        try:
            source, child_sequence, event = (
                _parse_subagent_event_frame(text)
            )
            previous_sequence = self._subagent_sequences.get(
                source.agent_id or ""
            )
            expected_sequence = (
                1
                if previous_sequence is None
                else previous_sequence + 1
            )
            if child_sequence != expected_sequence:
                raise PiRpcProtocolError(
                    "subagent child_sequence is not contiguous"
                )
            self._subagent_sequences[source.agent_id or ""] = (
                child_sequence
            )
        except (PiRpcProtocolError, ValueError) as error:
            self._record_subagent_protocol_error(
                str(error),
                text,
                observed_time,
                cause=error,
            )
            return

        self._event_writer.record(
            source,
            event,
            observed_time=observed_time,
        )

    async def _drain_subagent_events(
        self,
        read_fd: int,
    ) -> None:
        """Read the dedicated FD and record live child Pi events."""

        reader = asyncio.StreamReader(
            limit=self._line_limit
        )
        protocol = asyncio.StreamReaderProtocol(
            reader
        )
        pipe = os.fdopen(
            read_fd,
            mode="rb",
            buffering=0,
        )
        loop = asyncio.get_running_loop()

        try:
            transport, _ = (
                await loop.connect_read_pipe(
                    lambda: protocol,
                    pipe,
                )
            )
        except BaseException:
            pipe.close()
            raise

        self._subagent_event_transport = transport

        try:
            while True:
                try:
                    line = await reader.readline()
                except (
                    ValueError,
                    asyncio.LimitOverrunError,
                ) as error:
                    self._record_subagent_protocol_error(
                        "subagent event frame exceeds "
                        "the configured line limit",
                        "",
                        capture_observation_time(),
                        cause=error,
                    )
                    return

                observed_time = capture_observation_time()

                if line == b"":
                    return

                record = _remove_record_delimiter(line)

                try:
                    text = record.decode("utf-8")
                except UnicodeDecodeError as error:
                    self._record_subagent_protocol_error(
                        "subagent event frame is not valid UTF-8",
                        record.decode(
                            "utf-8",
                            errors="replace",
                        ),
                        observed_time,
                        cause=error,
                    )
                    continue

                self._record_subagent_event(
                    text,
                    observed_time,
                )
        finally:
            transport.close()

    def _record_subagent_protocol_error(
        self,
        message: str,
        raw_line: str,
        observed_time: ObservationTime,
        *,
        cause: BaseException,
    ) -> None:
        self._event_writer.record(
            self._runner_source,
            {
                "type": "runner.protocol_error",
                "channel": "subagent_events",
                "message": message,
                "raw_line": raw_line,
            },
            observed_time=observed_time,
        )

        if self._subagent_protocol_error is None:
            protocol_error = PiRpcProtocolError(
                "invalid subagent event stream"
            )
            protocol_error.__cause__ = cause
            self._subagent_protocol_error = (
                protocol_error
            )
