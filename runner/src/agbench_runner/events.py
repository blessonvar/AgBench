"""Record benchmark observations with consistent timestamps and identities."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import time
from types import TracebackType
from typing import Literal, TextIO


ATTEMPT_ID_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_-]*$"
)

SourceKind = Literal[
    "runner",
    "pi_rpc_stdout",
    "pi_rpc_stderr",
    "pi_subagent",
]
SOURCE_KINDS = frozenset(
    {
        "runner",
        "pi_rpc_stdout",
        "pi_rpc_stderr",
        "pi_subagent",
    }
)


class EventError(RuntimeError):
    """Indicate an observation validation or JSONL writing failure."""


@dataclass(frozen=True, slots=True)
class ObservationTime:
    """Store wall and monotonic clocks from a single observation capture."""

    observed_at: str
    unix_ns: int
    monotonic_ns: int


@dataclass(frozen=True, slots=True)
class EventSource:
    """Identify the process and Agent ancestry of an observation."""

    kind: SourceKind
    agent_id: str | None = None
    parent_agent_id: str | None = None
    parent_tool_call_id: str | None = None

    def __post_init__(self) -> None:
        """Validate a source identity combination."""

        if self.kind not in SOURCE_KINDS:
            raise EventError(
                f"unsupported event source: {self.kind}",
            )

        identities = {
            "agent_id": self.agent_id,
            "parent_agent_id": self.parent_agent_id,
            "parent_tool_call_id": (
                self.parent_tool_call_id
            ),
        }

        for field, value in identities.items():
            if value is not None and (
                not isinstance(value, str)
                or not value.strip()
            ):
                raise EventError(
                    f"source.{field} must be a "
                    "non-empty string or null",
                )

        if self.kind == "runner":
            if any(
                value is not None
                for value in identities.values()
            ):
                raise EventError(
                    "runner source cannot have "
                    "Agent identity",
                )
            return

        if not self.agent_id:
            raise EventError(
                f"{self.kind} source requires agent_id",
            )

        if self.kind in {
            "pi_rpc_stdout",
            "pi_rpc_stderr",
        }:
            if (
                self.parent_agent_id is not None
                or self.parent_tool_call_id is not None
            ):
                raise EventError(
                    f"{self.kind} source must represent "
                    "a root Agent",
                )
            return

        if (
            not self.parent_agent_id
            or not self.parent_tool_call_id
        ):
            raise EventError(
                "pi_subagent source requires "
                "parent_agent_id and "
                "parent_tool_call_id",
            )

    def to_document(self) -> dict[str, object]:
        """Convert to a JSON-compatible source document.

        Returns:
            A mapping containing the source kind and Agent ancestry.
        """

        return {
            "kind": self.kind,
            "agent_id": self.agent_id,
            "parent_agent_id": self.parent_agent_id,
            "parent_tool_call_id": (
                self.parent_tool_call_id
            ),
        }


@dataclass(frozen=True, slots=True)
class EventObservation:
    """Represent an observation with an assigned sequence and timestamp."""

    attempt_id: str
    sequence: int
    source: EventSource
    observed_time: ObservationTime
    event: dict[str, object]

    def to_document(self) -> dict[str, object]:
        """Convert to a V1 observation envelope.

        Returns:
            A mapping directly serializable to `events.jsonl`.
        """

        return {
            "schema_version": 1,
            "attempt_id": self.attempt_id,
            "sequence": self.sequence,
            "source": self.source.to_document(),
            "observed_at": (
                self.observed_time.observed_at
            ),
            "observed_at_unix_ns": (
                self.observed_time.unix_ns
            ),
            "observed_at_monotonic_ns": (
                self.observed_time.monotonic_ns
            ),
            "event": self.event,
        }


def _format_utc_timestamp(
    unix_ns: int,
) -> str:
    seconds, nanoseconds = divmod(
        unix_ns,
        1_000_000_000,
    )
    date_time = datetime.fromtimestamp(
        seconds,
        tz=UTC,
    )
    microseconds = nanoseconds // 1_000

    return (
        date_time.strftime("%Y-%m-%dT%H:%M:%S")
        + f".{microseconds:06d}Z"
    )


def capture_observation_time() -> ObservationTime:
    """Immediately capture the collector wall and monotonic clocks.

    Call after reading a Pi stdout line and before parsing its JSON.

    Returns:
        Wall and monotonic timestamps for the same observation.
    """

    monotonic_ns = time.monotonic_ns()
    unix_ns = time.time_ns()

    return ObservationTime(
        observed_at=_format_utc_timestamp(
            unix_ns
        ),
        unix_ns=unix_ns,
        monotonic_ns=monotonic_ns,
    )


class EventWriter:
    """Write observations to a JSONL artifact in receive order.

    Use the writer as a context manager. Create the target file exclusively to avoid
    overwriting existing attempt evidence.

    Args:
        attempt_id: Current benchmark attempt ID.
        output_path: Target path for `events.jsonl`.
        clock: Observation clock. Defaults to the system clock; tests may inject
            a deterministic clock.

    Raises:
        EventError: The attempt ID is invalid, the parent directory is absent,
            the output exists, or an observation cannot be written.
    """

    def __init__(
        self,
        attempt_id: str,
        output_path: str | Path,
        clock: Callable[
            [],
            ObservationTime,
        ] = capture_observation_time,
    ) -> None:
        if not ATTEMPT_ID_PATTERN.fullmatch(
            attempt_id
        ):
            raise EventError(
                f"invalid attempt ID: {attempt_id}",
            )

        self._attempt_id = attempt_id
        self._output_path = Path(
            output_path
        ).resolve()
        self._clock = clock
        self._sequence = 0
        self._stream: TextIO | None = None
        self._closed = False

    @property
    def output_path(self) -> Path:
        """Return the absolute path of the observation artifact."""

        return self._output_path

    @property
    def sequence(self) -> int:
        """Return the most recently written observation sequence."""

        return self._sequence

    def __enter__(self) -> "EventWriter":
        parent = self._output_path.parent

        if not parent.is_dir():
            raise EventError(
                "event output parent directory "
                f"does not exist: {parent}",
            )

        if self._closed:
            raise EventError(
                "event writer is already closed",
            )

        if self._stream is not None:
            raise EventError(
                "event writer is already open",
            )

        try:
            self._stream = self._output_path.open(
                mode="x",
                encoding="utf-8",
                buffering=1,
            )
        except FileExistsError as error:
            raise EventError(
                "event output already exists: "
                f"{self._output_path}",
            ) from error
        except OSError as error:
            raise EventError(
                "cannot open event output: "
                f"{self._output_path}",
            ) from error

        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def record(
        self,
        source: EventSource,
        event: Mapping[str, object],
        *,
        observed_time: ObservationTime | None = None,
    ) -> EventObservation:
        """Record a Pi or Runner event.

        The Pi stdout collector should call `capture_observation_time()` before
        parsing JSON and pass it as `observed_time`. Runner-generated events may
        omit this argument.

        Args:
            source: Event process and Agent identity.
            event: Raw Pi event or Runner lifecycle event.
            observed_time: Previously captured timestamp. If omitted, the writer
                captures it during this call.

        Returns:
            The successfully written observation.

        Raises:
            EventError: The writer is unopened or closed, the event is invalid,
                or the JSONL write fails.
        """

        if self._closed:
            raise EventError(
                "cannot record after writer close",
            )

        if self._stream is None:
            raise EventError(
                "event writer is not open",
            )

        event_type = event.get("type")

        if (
            not isinstance(event_type, str)
            or not event_type
        ):
            raise EventError(
                "event.type must be a non-empty string",
            )

        timestamp = (
            observed_time
            if observed_time is not None
            else self._clock()
        )
        observation = EventObservation(
            attempt_id=self._attempt_id,
            sequence=self._sequence + 1,
            source=source,
            observed_time=timestamp,
            event=dict(event),
        )

        try:
            serialized = json.dumps(
                observation.to_document(),
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
            self._stream.write(serialized + "\n")
        except (OSError, TypeError, ValueError) as error:
            raise EventError(
                "cannot write event observation",
            ) from error

        self._sequence = observation.sequence
        return observation

    def close(self) -> None:
        """Flush and close the JSONL artifact.

        This operation is idempotent. No observations may be recorded after closing.

        Raises:
            EventError: File flush or close fails.
        """

        if self._closed:
            return

        self._closed = True
        stream = self._stream
        self._stream = None

        if stream is None:
            return

        try:
            stream.close()
        except OSError as error:
            raise EventError(
                "cannot close event output: "
                f"{self._output_path}",
            ) from error
