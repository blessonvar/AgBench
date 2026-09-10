"""Define the append-only JSONL writer for resource artifacts."""

from datetime import UTC, datetime
import json
from pathlib import Path
import time
from typing import Any, Mapping


class ResourceRecordWriter:
    """Write resource records with a global sequence and both clocks.

    Args:
        path: Output JSONL path; its parent directory is created automatically.
        experiment_id: Stable ID for the current experiment.
    """

    def __init__(self, path: Path, experiment_id: str) -> None:
        self.path = path
        self.experiment_id = experiment_id
        self._sequence = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        self._stream = path.open("w", encoding="utf-8")

    def write(
        self,
        record_type: str,
        payload: Mapping[str, Any] | None = None,
        *,
        monotonic_ns: int | None = None,
        unix_ns: int | None = None,
    ) -> dict[str, Any]:
        """Write one record and flush immediately.

        Args:
            record_type: Stable record discriminator.
            payload: Record-specific fields.
            monotonic_ns: Injectable monotonic timestamp.
            unix_ns: Injectable wall-clock timestamp.

        Returns:
            The complete written record.
        """

        wall_ns = time.time_ns() if unix_ns is None else unix_ns
        record = {
            "schema_version": 2,
            "record_type": record_type,
            "experiment_id": self.experiment_id,
            "sequence": self._sequence,
            "observed_at": datetime.fromtimestamp(
                wall_ns / 1_000_000_000,
                tz=UTC,
            ).isoformat(),
            "unix_ns": wall_ns,
            "monotonic_ns": (
                time.monotonic_ns()
                if monotonic_ns is None
                else monotonic_ns
            ),
            **dict(payload or {}),
        }
        self._sequence += 1
        self._stream.write(json.dumps(record, separators=(",", ":")))
        self._stream.write("\n")
        self._stream.flush()
        return record

    def close(self) -> None:
        """Flush and close the output stream."""

        if not self._stream.closed:
            self._stream.close()

    def __enter__(self) -> "ResourceRecordWriter":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
