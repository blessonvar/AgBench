"""Validate GPU discovery, field semantics, and unavailable telemetry boundaries."""

from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from agbench_runner.resources.gpu import GpuReader


def _nvml(monkeypatch: pytest.MonkeyPatch, *, available: bool) -> list:
    closed = []

    def initialize():
        if not available:
            raise RuntimeError("NVML unavailable")

    def unsupported(*args):
        raise RuntimeError("unsupported")

    monkeypatch.setitem(sys.modules, "pynvml", SimpleNamespace(
        nvmlInit=initialize,
        nvmlShutdown=lambda: closed.append(True),
        nvmlDeviceGetCount=lambda: 1,
        nvmlDeviceGetHandleByIndex=lambda index: index,
        nvmlDeviceGetUUID=lambda handle: "GPU-nvidia",
        nvmlDeviceGetName=lambda handle: "NVIDIA fixture",
        nvmlDeviceGetUtilizationRates=lambda handle: SimpleNamespace(gpu=75, memory=25),
        nvmlDeviceGetMemoryInfo=lambda handle: SimpleNamespace(used=1024, total=4096),
        nvmlDeviceGetPowerUsage=unsupported,
        nvmlDeviceGetTemperature=unsupported,
        nvmlDeviceGetClockInfo=unsupported,
        nvmlDeviceGetTotalEnergyConsumption=unsupported,
        NVML_TEMPERATURE_GPU=0, NVML_CLOCK_SM=0, NVML_CLOCK_MEM=1,
    ))
    return closed


def _amd(tmp_path: Path) -> Path:
    device = tmp_path / "pci" / "0000:c5:00.0"
    device.mkdir(parents=True)
    for name, value in {
        "vendor": "0x1002", "device": "0x1586", "gpu_busy_percent": "42",
        "mem_info_vram_used": "1024", "mem_info_vram_total": "8192",
        "mem_busy_percent": "73", "mem_info_gtt_used": "512",
    }.items():
        (device / name).write_text(value)
    for name in ("card1", "card1-DP-1"):
        card = tmp_path / "drm" / name
        card.mkdir(parents=True)
        (card / "device").symlink_to(device)
    return device


@pytest.mark.parametrize(("nvidia", "amd"), [(True, False), (False, True), (True, True), (False, False)])
def test_discovers_available_backends_without_duplicate_connectors(tmp_path, monkeypatch, nvidia, amd):
    closed = _nvml(monkeypatch, available=nvidia)
    if amd:
        _amd(tmp_path)
    reader = GpuReader(drm_root=tmp_path / "drm")
    assert reader.available == (nvidia or amd)
    assert (reader.error is None) == reader.available
    assert len(reader.metadata()) == int(nvidia) + int(amd)
    samples = reader.sample()
    assert len(samples) == len(reader.metadata())
    assert [sample["index"] for sample in samples] == list(range(len(samples)))
    if nvidia:
        assert samples[0]["uuid"] == "GPU-nvidia"
        assert samples[0]["gpu_utilization_percent"] == 75
    if amd:
        sample = samples[-1]
        assert sample["uuid"] == "amd-pci:0000:c5:00.0"
        assert sample["gpu_utilization_percent"] == 42
        assert sample["memory_used_bytes"] == 1024
        assert sample["memory_total_bytes"] == 8192
        assert sample["memory_utilization_percent"] == 73
        assert "read_errors" not in sample
        assert "power_mw" not in sample
    reader.close()
    assert bool(closed) == nvidia


def test_amd_missing_and_invalid_fields_preserve_other_gauges(tmp_path, monkeypatch):
    _nvml(monkeypatch, available=False)
    device = _amd(tmp_path)
    (device / "gpu_busy_percent").write_text("101")
    (device / "mem_info_vram_used").unlink()
    (device / "mem_busy_percent").unlink()
    reader = GpuReader(drm_root=tmp_path / "drm")
    sample = reader.sample()[0]
    assert sample["memory_total_bytes"] == 8192
    assert "gpu_utilization_percent" not in sample
    assert "memory_used_bytes" not in sample
    assert "memory_utilization_percent" not in sample
    assert set(sample["read_errors"]) == {"gpu_utilization_percent", "memory_used_bytes"}
