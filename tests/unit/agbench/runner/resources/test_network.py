"""Validate the isolated network namespace counter reader."""

from pathlib import Path

import pytest

from agbench_runner.resources.network import NetworkError, NetworkReader


def test_sums_non_loopback_interface_counters(tmp_path: Path) -> None:
    path = tmp_path / "42/net/dev"
    path.parent.mkdir(parents=True)
    path.write_text(
        "Inter-| Receive | Transmit\n"
        " face |bytes packets errs drop fifo frame compressed multicast|"
        "bytes packets errs drop fifo colls carrier compressed\n"
        "lo: 100 1 0 0 0 0 0 0 100 1 0 0 0 0 0 0\n"
        "eth0: 200 2 1 3 0 0 0 0 400 4 2 5 0 0 0 0\n"
        "eth1: 10 1 0 0 0 0 0 0 20 2 0 0 0 0 0 0\n",
        encoding="utf-8",
    )

    sample = NetworkReader.from_pid(42, proc_root=tmp_path).sample()

    assert sample == {
        "rx_bytes": 210,
        "rx_packets": 3,
        "rx_errors": 1,
        "rx_dropped": 3,
        "tx_bytes": 420,
        "tx_packets": 6,
        "tx_errors": 2,
        "tx_dropped": 5,
        "interface_count": 2,
    }


@pytest.mark.parametrize("counters", ["1 2", "invalid " + "0 " * 15])
def test_invalid_counters_raise_network_error(tmp_path: Path, counters: str) -> None:
    path = tmp_path / "dev"
    path.write_text(f"header\nheader\neth0: {counters}\n", encoding="utf-8")

    with pytest.raises(NetworkError, match="invalid network counters"):
        NetworkReader(path).sample()
