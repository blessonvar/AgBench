"""Read cumulative interface counters from an isolated Linux network namespace."""

from dataclasses import dataclass
from pathlib import Path


class NetworkError(RuntimeError):
    """Indicate unreadable container network namespace counters."""


@dataclass(frozen=True, slots=True)
class NetworkReader:
    """Read non-loopback counters in the network namespace of a process."""

    path: Path

    @classmethod
    def from_pid(
        cls,
        pid: int,
        *,
        proc_root: Path = Path("/proc"),
    ) -> "NetworkReader":
        """Create a reader for the network counters of the specified host PID."""

        return cls(proc_root / str(pid) / "net/dev")

    def sample(self) -> dict[str, int]:
        """Return cumulative RX/TX counters for all non-loopback interfaces.

        Raises:
            NetworkError: The counter file is unreadable or malformed.
        """

        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()[2:]
        except OSError as error:
            raise NetworkError(f"cannot read {self.path}") from error

        result = {
            "rx_bytes": 0,
            "rx_packets": 0,
            "rx_errors": 0,
            "rx_dropped": 0,
            "tx_bytes": 0,
            "tx_packets": 0,
            "tx_errors": 0,
            "tx_dropped": 0,
            "interface_count": 0,
        }
        for line in lines:
            name, separator, counters = line.partition(":")
            if not separator:
                continue
            if name.strip() == "lo":
                continue
            fields = counters.split()
            if len(fields) < 16:
                raise NetworkError(f"invalid network counters in {self.path}")
            try:
                values = [int(field) for field in fields]
            except ValueError as error:
                raise NetworkError(f"invalid network counters in {self.path}") from error
            result["rx_bytes"] += values[0]
            result["rx_packets"] += values[1]
            result["rx_errors"] += values[2]
            result["rx_dropped"] += values[3]
            result["tx_bytes"] += values[8]
            result["tx_packets"] += values[9]
            result["tx_errors"] += values[10]
            result["tx_dropped"] += values[11]
            result["interface_count"] += 1
        return result
