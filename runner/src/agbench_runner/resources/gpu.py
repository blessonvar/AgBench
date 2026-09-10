"""Read device-wide telemetry from NVML and Linux amdgpu sysfs."""

from pathlib import Path
import re
from typing import Any


class _AmdDevice:
    """Map sysfs gauges for one PCI device to public GPU fields."""

    def __init__(self, path: Path) -> None:
        self.path = path
        pci_address = path.resolve().name
        self.identity = {
            "uuid": f"amd-pci:{pci_address}",
            "name": self._text("product_name") or f"AMD GPU ({self._text('device')})",
            "vendor": "amd",
            "backend": "amdgpu_sysfs",
            "pci_address": pci_address,
            "identity_source": "pci_address",
        }

    def _text(self, name: str) -> str | None:
        try:
            return (self.path / name).read_text().strip() or None
        except OSError:
            return None

    def sample(self) -> dict[str, Any]:
        result: dict[str, Any] = dict(self.identity)
        errors = {}
        fields = (
            ("gpu_utilization_percent", "gpu_busy_percent", True),
            ("memory_used_bytes", "mem_info_vram_used", True),
            ("memory_total_bytes", "mem_info_vram_total", True),
            ("memory_utilization_percent", "mem_busy_percent", False),
            ("gtt_used_bytes", "mem_info_gtt_used", False),
            ("gtt_total_bytes", "mem_info_gtt_total", False),
        )
        for key, name, required in fields:
            try:
                value = int((self.path / name).read_text())
                if value < 0 or (key.endswith("percent") and value > 100):
                    raise ValueError("invalid GPU gauge")
                result[key] = value
            except (OSError, ValueError) as error:
                if required or not isinstance(error, FileNotFoundError):
                    errors[key] = str(error)
        if errors:
            result["read_errors"] = errors
        return result


class GpuReader:
    """Discover NVIDIA and AMD GPUs and read device-wide metrics.

    Args:
        drm_root: Linux DRM sysfs root; tests may inject a fixture directory.

    If neither backend finds a device, `available` is false and CPU-only collection
    may continue. Failed AMD field reads populate `read_errors` while preserving
    other gauges from the same device.
    """

    def __init__(self, *, drm_root: Path = Path("/sys/class/drm")) -> None:
        self.available = False
        self.error: str | None = None
        self._nvml: Any = None
        self._devices: list[Any] = []
        self._amd_devices: list[_AmdDevice] = []
        try:
            import pynvml

            pynvml.nvmlInit()
            self._nvml = pynvml
            self._devices = [
                pynvml.nvmlDeviceGetHandleByIndex(index)
                for index in range(pynvml.nvmlDeviceGetCount())
            ]
            self.available = bool(self._devices)
        except Exception as error:
            self.error = str(error)
        for card in sorted(drm_root.glob("card*")):
            if not re.fullmatch(r"card\d+", card.name):
                continue
            device = _AmdDevice(card / "device")
            if device._text("vendor") == "0x1002":
                self._amd_devices.append(device)
        self.available = bool(self._devices or self._amd_devices)
        if self.available:
            self.error = None

    def metadata(self) -> list[dict[str, Any]]:
        """Return static identities for available devices."""

        if not self.available:
            return []
        nvml = self._nvml
        return [
            {
                "index": index,
                "uuid": nvml.nvmlDeviceGetUUID(handle),
                "name": nvml.nvmlDeviceGetName(handle),
            }
            for index, handle in enumerate(self._devices)
        ] + [
            {"index": len(self._devices) + index, **device.identity}
            for index, device in enumerate(self._amd_devices)
        ]

    def sample(self) -> list[dict[str, Any]]:
        """Return readable GPU gauges without replacing unsupported or failed reads with zero.

        AMD power and energy are not collected, avoiding attribution of APU package
        power to the GPU. AMD `uuid` is a prefixed PCI address, not a hardware serial
        number.
        """

        if not self.available:
            return []
        nvml = self._nvml
        samples: list[dict[str, Any]] = []
        for index, handle in enumerate(self._devices):
            utilization = nvml.nvmlDeviceGetUtilizationRates(handle)
            memory = nvml.nvmlDeviceGetMemoryInfo(handle)
            sample: dict[str, Any] = {
                "index": index,
                "uuid": nvml.nvmlDeviceGetUUID(handle),
                "gpu_utilization_percent": utilization.gpu,
                "memory_utilization_percent": utilization.memory,
                "memory_used_bytes": memory.used,
                "memory_total_bytes": memory.total,
            }
            optional = (
                ("power_mw", nvml.nvmlDeviceGetPowerUsage, (handle,)),
                (
                    "temperature_c",
                    nvml.nvmlDeviceGetTemperature,
                    (handle, nvml.NVML_TEMPERATURE_GPU),
                ),
                (
                    "sm_clock_mhz",
                    nvml.nvmlDeviceGetClockInfo,
                    (handle, nvml.NVML_CLOCK_SM),
                ),
                (
                    "memory_clock_mhz",
                    nvml.nvmlDeviceGetClockInfo,
                    (handle, nvml.NVML_CLOCK_MEM),
                ),
                (
                    "energy_total_mj",
                    nvml.nvmlDeviceGetTotalEnergyConsumption,
                    (handle,),
                ),
            )
            for key, function, arguments in optional:
                try:
                    sample[key] = function(*arguments)
                except Exception:
                    pass
            samples.append(sample)
        samples.extend(
            {"index": len(self._devices) + index, **device.sample()}
            for index, device in enumerate(self._amd_devices)
        )
        return samples

    def close(self) -> None:
        """Release NVML process state."""

        if self._nvml is not None:
            try:
                self._nvml.nvmlShutdown()
            except Exception:
                pass
