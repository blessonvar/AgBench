"""Validate the host-wide CPU and memory reader."""

from pathlib import Path

from agbench_runner.resources.host import HostMetricsReader


def test_reads_normalized_host_sample(tmp_path: Path) -> None:
    (tmp_path / "stat").write_text(
        "cpu  10 2 4 20 5 1 3 1 0 0\n", encoding="utf-8"
    )
    (tmp_path / "meminfo").write_text(
        "MemTotal: 1000 kB\n"
        "MemAvailable: 400 kB\n"
        "SwapTotal: 200 kB\n"
        "SwapFree: 150 kB\n",
        encoding="utf-8",
    )

    sample = HostMetricsReader(proc_root=tmp_path, clock_ticks=100).sample()

    assert sample["cpu"] == {
        "usage_usec": 210_000,
        "user_usec": 120_000,
        "system_usec": 80_000,
        "idle_usec": 250_000,
        "total_usec": 460_000,
    }
    assert sample["memory"] == {
        "total_bytes": 1_024_000,
        "available_bytes": 409_600,
        "used_bytes": 614_400,
        "swap_total_bytes": 204_800,
        "swap_free_bytes": 153_600,
        "swap_used_bytes": 51_200,
    }
