"""Read Linux cgroup v2 container accounting files."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any


class CgroupError(RuntimeError):
    """Indicate that a container cgroup cannot be located or read."""


@dataclass(frozen=True, slots=True)
class CgroupReader:
    """Read cumulative counters and gauges from a cgroup v2 directory."""

    path: Path

    @classmethod
    def from_pid(
        cls,
        pid: int,
        *,
        proc_root: Path = Path("/proc"),
        cgroup_root: Path = Path("/sys/fs/cgroup"),
    ) -> "CgroupReader":
        """Resolve a unified cgroup path from a host PID.

        Raises:
            CgroupError: The host does not use unified cgroup v2 or the path escapes
                its boundary.
        """

        try:
            lines = (proc_root / str(pid) / "cgroup").read_text(
                encoding="utf-8"
            ).splitlines()
        except OSError as error:
            raise CgroupError(f"cannot read cgroup for PID {pid}") from error

        relative = next(
            (line[3:] for line in lines if line.startswith("0::")),
            None,
        )
        if relative is None:
            raise CgroupError("unified cgroup v2 entry is absent")

        root = cgroup_root.resolve()
        path = (root / relative.lstrip("/")).resolve()
        if path != root and root not in path.parents:
            raise CgroupError("resolved cgroup path escapes cgroup root")
        return cls(path)

    def _text(self, name: str) -> str:
        try:
            return (self.path / name).read_text(encoding="utf-8").strip()
        except OSError as error:
            raise CgroupError(f"cannot read {self.path / name}") from error

    def _integer(self, name: str) -> int:
        value = self._text(name)
        if value == "max":
            return 0
        return int(value)

    def _key_values(self, name: str) -> dict[str, int]:
        values: dict[str, int] = {}
        for line in self._text(name).splitlines():
            fields = line.split()
            if len(fields) == 2:
                values[fields[0]] = int(fields[1])
        return values

    def _io(self) -> dict[str, int]:
        totals = {
            key: 0
            for key in ("rbytes", "wbytes", "rios", "wios", "dbytes", "dios")
        }
        for line in self._text("io.stat").splitlines():
            for field in line.split()[1:]:
                key, separator, value = field.partition("=")
                if separator and key in totals:
                    totals[key] += int(value)
        return totals

    def sample(self) -> dict[str, Any]:
        """Return normalized CPU, memory, disk, and process metrics."""

        cpu = self._key_values("cpu.stat")
        memory = self._key_values("memory.stat")
        events = self._key_values("memory.events")
        return {
            "cpu": {
                key: cpu.get(key, 0)
                for key in (
                    "usage_usec",
                    "user_usec",
                    "system_usec",
                    "nr_periods",
                    "nr_throttled",
                    "throttled_usec",
                )
            },
            "memory": {
                "current_bytes": self._integer("memory.current"),
                "anon_bytes": memory.get("anon", 0),
                "file_bytes": memory.get("file", 0),
                "kernel_bytes": memory.get("kernel", 0),
                "swap_current_bytes": self._integer("memory.swap.current"),
                "oom": events.get("oom", 0),
                "oom_kill": events.get("oom_kill", 0),
            },
            "disk": self._io(),
            "pids_current": self._integer("pids.current"),
        }
