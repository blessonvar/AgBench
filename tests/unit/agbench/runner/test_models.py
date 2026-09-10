"""Validate shared organization/serving profiles, capability boundaries, and conflict rejection."""
import copy
from pathlib import Path
import yaml
import pytest
from agbench_runner.models import load_profile, resolve_agent_models, serving_environment, ModelProfileError

ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture
def project(tmp_path):
    (tmp_path / "agbench.toml").write_text('model_profile = "model.yaml"\n')
    profile = yaml.safe_load((ROOT / "models/qwen-q6-deepseek-flash.yaml").read_text())
    (tmp_path / "model.yaml").write_text(yaml.safe_dump(profile))
    return tmp_path, profile


def declaration():
    return {"model": "local", "runtime": {"command": ["pi"], "extensions": [],
        "environment": {"PI_SUBAGENT_MODEL": "cloud"}, "inherit_environment": []}}


def test_switch_profile_changes_local_cloud_and_serving_together(project):
    root, profile = project
    profile["local"].update(alias="another-model", context_window=32768, reasoning=False, thinking="off", compatibility={})
    profile["local"]["serving"] = {"model_file": "another.gguf"}
    profile["cloud"]["model"] = "another/cloud"
    (root / "model.yaml").write_text(yaml.safe_dump(profile))
    original = declaration()
    resolved = resolve_agent_models(original, root / "agents/agent.yaml")
    assert original["model"] == "local"
    assert resolved["model"] == "local/another-model"
    assert resolved["runtime"]["command"] == ["pi", "--thinking", "off"]
    env = resolved["runtime"]["environment"]
    assert env["PI_SUBAGENT_MODEL"] == "another/cloud"
    assert env["PI_LOCAL_COMPAT"] == "{}"
    assert env["PI_LOCAL_CONTEXT_WINDOW"] == "32768"
    assert resolved["runtime"]["inherit_environment"] == ["DEEPSEEK_API_KEY"]
    serving = serving_environment(load_profile(root))
    assert serving["LLAMA_MODEL_ALIAS"] == "another-model"
    assert serving["LLAMA_MODEL_FILE"] == "another.gguf"
    assert serving["LLAMA_DRAFT_FILE"] == ""


@pytest.mark.parametrize("change", ["context", "reasoning", "path"])
def test_invalid_profile_fails_before_execution(project, change):
    root, profile = project
    if change == "context": profile["local"]["context_window"] = 1
    if change == "reasoning": profile["local"]["reasoning"] = False
    if change == "path": profile["local"]["serving"]["model_file"] = "../outside.gguf"
    (root / "model.yaml").write_text(yaml.safe_dump(profile))
    with pytest.raises(ModelProfileError): load_profile(root)


def test_agent_cannot_override_profile_metadata(project):
    root, _ = project
    document = declaration()
    document["runtime"]["environment"]["PI_LOCAL_COMPAT"] = "{}"
    with pytest.raises(ModelProfileError, match="model profile"):
        resolve_agent_models(document, root / "agent.yaml")
