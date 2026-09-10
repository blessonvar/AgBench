"""Read host-wide Linux CPU and memory metrics."""

import os
from pathlib import Path


class HostMetricsError(RuntimeError):
    """Indicate unreadable or unparseable host metrics."""


class HostMetricsReader:
    """Normalize host counters from `/proc` into a stable resource sample."""

    def __init__(
        self,
        *,
        proc_root: Path = Path("/proc"),
        clock_ticks: int | None = None,
    ) -> None:
        self.proc_root = proc_root
        self.clock_ticks = clock_ticks or os.sysconf("SC_CLK_TCK")

    def _cpu(self) -> dict[str, int]:
        try:
            line = (self.proc_root / "stat").read_text(
                encoding="utf-8"
            ).splitlines()[0]
            fields = [int(value) for value in line.split()[1:]]
        except (OSError, IndexError, ValueError) as error:
            raise HostMetricsError("cannot read host CPU counters") from error
        if len(fields) < 8:
            raise HostMetricsError("host CPU counters are incomplete")
        user, nice, system, idle, iowait, irq, softirq, steal = fields[:8]

        def usec(ticks: int) -> int:
            return ticks * 1_000_000 // self.clock_ticks

        return {
            "usage_usec": usec(user + nice + system + irq + softirq + steal),
            "user_usec": usec(user + nice),
            "system_usec": usec(system + irq + softirq),
            "idle_usec": usec(idle + iowait),
            "total_usec": usec(sum(fields[:8])),
        }

    def _memory(self) -> dict[str, int]:
        try:
            lines = (self.proc_root / "meminfo").read_text(
                encoding="utf-8"
            ).splitlines()
            values: dict[str, int] = {}
            for line in lines:
                parts = line.split()
                if len(parts) >= 2:
                    values[parts[0].rstrip(":")] = int(parts[1]) * 1024
        except (OSError, ValueError) as error:
            raise HostMetricsError("cannot read host memory metrics") from error
        required = ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")
        if any(key not in values for key in required):
            raise HostMetricsError("host memory metrics are incomplete")
        return {
            "total_bytes": values["MemTotal"],
            "available_bytes": values["MemAvailable"],
            "used_bytes": values["MemTotal"] - values["MemAvailable"],
            "swap_total_bytes": values["SwapTotal"],
            "swap_free_bytes": values["SwapFree"],
            "swap_used_bytes": values["SwapTotal"] - values["SwapFree"],
        }

    def sample(self) -> dict[str, dict[str, int]]:
        """Return host-wide cumulative CPU counters and memory gauges."""

        return {"cpu": self._cpu(), "memory": self._memory()}
