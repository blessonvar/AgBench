"""Validate separate device and profile parameter injection into Compose without starting services."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from agbench_runner import serving

ROOT = Path(__file__).resolve().parents[4]


def test_serving_uses_profile_and_explicit_device_file(tmp_path, monkeypatch):
    device = tmp_path / "device.env"
    device.write_text("LLAMA_MODEL_ROOT=/models\nLLAMA_CTX_SIZE=131072\n")
    monkeypatch.setenv("LLAMA_MODEL_ALIAS", "stale-model")
    monkeypatch.setenv("LLAMA_CTX_SIZE", "1")
    captured = {}
    def run(command, **kwargs):
        captured.update(command=command, **kwargs)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(serving.subprocess, "run", run)
    assert serving.manage_serving(ROOT, "config", "vulkan", str(device)) == 0
    assert captured["env"]["LLAMA_MODEL_ALIAS"] == "Qwen3.8-27B-UD-Q6_K_L"
    assert captured["env"]["LLAMA_CTX_SIZE"] == "131072"
    assert str(device) in captured["command"]
    assert captured["command"][-1] == "config"


def test_device_file_rejects_model_fields(tmp_path):
    device = tmp_path / "device.env"
    device.write_text("LLAMA_MODEL_ALIAS=wrong-place\n")
    with pytest.raises(ValueError, match="model profile"):
        serving.manage_serving(ROOT, "up", "cuda", str(device))
