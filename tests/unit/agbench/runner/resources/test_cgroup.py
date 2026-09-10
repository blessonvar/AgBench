"""Validate the cgroup v2 resource accounting reader."""

from pathlib import Path

from agbench_runner.resources.cgroup import CgroupReader


def _write(root: Path, name: str, value: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")


def test_resolves_pid_and_reads_resource_sample(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    cgroups = tmp_path / "cgroup"
    group = cgroups / "system.slice/docker-fixture.scope"
    _write(proc, "42/cgroup", "0::/system.slice/docker-fixture.scope\n")
    _write(
        group,
        "cpu.stat",
        "usage_usec 120\nuser_usec 80\nsystem_usec 40\n"
        "nr_periods 5\nnr_throttled 2\nthrottled_usec 9\n",
    )
    _write(group, "memory.current", "1024\n")
    _write(group, "memory.swap.current", "12\n")
    _write(group, "memory.stat", "anon 700\nfile 200\nkernel 100\n")
    _write(group, "memory.events", "oom 1\noom_kill 0\n")
    _write(
        group,
        "io.stat",
        "8:0 rbytes=10 wbytes=20 rios=1 wios=2 dbytes=0 dios=0\n"
        "8:1 rbytes=30 wbytes=40 rios=3 wios=4 dbytes=5 dios=1\n",
    )
    _write(group, "pids.current", "7\n")

    sample = CgroupReader.from_pid(
        42, proc_root=proc, cgroup_root=cgroups
    ).sample()

    assert sample["cpu"]["usage_usec"] == 120
    assert sample["memory"] == {
        "current_bytes": 1024,
        "anon_bytes": 700,
        "file_bytes": 200,
        "kernel_bytes": 100,
        "swap_current_bytes": 12,
        "oom": 1,
        "oom_kill": 0,
    }
    assert sample["disk"]["rbytes"] == 40
    assert sample["disk"]["wbytes"] == 60
    assert sample["pids_current"] == 7
