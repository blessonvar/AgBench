"""Validate unified device configuration syntax, precedence, and environment restoration after CLI calls."""
import os
from pathlib import Path
import pytest
from agbench_runner.device import load_device, device_environment


def test_file_overrides_host_and_derives_endpoint(tmp_path, monkeypatch):
    path = tmp_path / "device.env"
    path.write_text('LLAMA_MODEL_ROOT="/data/my models" # comment\nLLAMA_PORT=9090\n')
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://stale/v1")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")
    with device_environment(tmp_path, "device.env") as values:
        assert values["LLAMA_MODEL_ROOT"] == "/data/my models"
        assert os.environ["LOCAL_LLM_BASE_URL"] == "http://127.0.0.1:9090/v1"
        assert os.environ["DEEPSEEK_API_KEY"] == "fixture"
    assert os.environ["LOCAL_LLM_BASE_URL"] == "http://stale/v1"


def test_default_missing_is_optional_but_explicit_missing_fails(tmp_path):
    assert load_device(tmp_path) == {}
    with pytest.raises(FileNotFoundError):load_device(tmp_path, "missing.env")


@pytest.mark.parametrize("content", ["LLAMA_PORT=9000\nLLAMA_PORT=9001", "LLAMA_MODEL_ALIAS=wrong-layer", "LLAMA_PORT=70000"])
def test_invalid_device_configuration_is_rejected(tmp_path, content):
    (tmp_path / "device.env").write_text(content)
    with pytest.raises(ValueError):load_device(tmp_path, "device.env")


def test_configured_model_root_is_relative_to_project(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    device = project / "device.env"
    device.write_text("LLAMA_MODEL_ROOT=.data/models\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LLAMA_MODEL_ROOT", "/stale-host-models")
    with device_environment(project, "device.env") as values:
        assert values["LLAMA_MODEL_ROOT"] == str(project / ".data/models")
    assert not (project / ".data").exists()


@pytest.mark.parametrize("content", ["", "LLAMA_MODEL_ROOT=\n"])
def test_model_root_has_no_implicit_default(tmp_path, content):
    (tmp_path / "device.env").write_text(content)
    assert not load_device(tmp_path, "device.env").get("LLAMA_MODEL_ROOT")
