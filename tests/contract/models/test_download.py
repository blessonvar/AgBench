"""Validate direct HF local_dir downloads, path containment, and SHA-256 boundaries without downloading model weights."""
import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import sys
import yaml
import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("model_download", ROOT / "models/download.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.mark.parametrize("filename,path,local_dir", [
    ("model.gguf", "models/model.gguf", "models"),
    ("subdir/model.gguf", "models/subdir/model.gguf", "models"),
    ("draft.gguf", "models/MTP/draft.gguf", "models/MTP"),
])
def test_direct_download_preserves_paths_and_reuses_verified_files(tmp_path, monkeypatch, filename, path, local_dir):
    content = b"model fixture"
    calls = []
    def download(**kwargs):
        calls.append(kwargs)
        result = Path(kwargs["local_dir"]) / kwargs["filename"]
        result.parent.mkdir(parents=True, exist_ok=True)
        result.write_bytes(content)
        return str(result)
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(hf_hub_download=download))
    entry = {"repo_id": "org/model", "revision": "a" * 40, "filename": filename,
             "sha256": hashlib.sha256(content).hexdigest()}
    target = tmp_path / path
    assert module.fetch(entry, target) == "downloaded and verified"
    assert target.read_bytes() == content
    assert calls == [{"repo_id": "org/model", "revision": "a" * 40, "filename": filename,
                      "local_dir": str(tmp_path / local_dir)}]
    assert module.fetch(entry, target) == "verified existing"
    assert len(calls) == 1


def test_existing_bad_model_is_not_overwritten(tmp_path, monkeypatch):
    target = tmp_path / "model.gguf"
    target.write_bytes(b"keep original")
    def forbidden(**kwargs):
        pytest.fail("existing mismatched file must not be downloaded over")
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(hf_hub_download=forbidden))
    with pytest.raises(ValueError, match="existing model checksum mismatch"):
        module.fetch({"sha256": "0" * 64}, target)
    assert target.read_bytes() == b"keep original"


def test_corrupt_download_fails_and_preserves_file_for_inspection(tmp_path, monkeypatch):
    target = tmp_path / "model.gguf"
    def download(**kwargs):
        target.write_bytes(b"wrong")
        return str(target)
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(hf_hub_download=download))
    entry = {"repo_id": "org/model", "revision": "a" * 40, "filename": "model.gguf", "sha256": "0" * 64}
    with pytest.raises(ValueError, match="download checksum mismatch"):
        module.fetch(entry, target)
    assert target.read_bytes() == b"wrong"
    with pytest.raises(ValueError, match="existing model checksum mismatch"):
        module.fetch(entry, target)


def test_profile_rejects_renaming_before_download(tmp_path):
    profile = yaml.safe_load((ROOT / "models/qwen-q6-deepseek-flash.yaml").read_text())
    profile["local"]["download"][0]["filename"] = "different.gguf"
    source = tmp_path / "profile.yaml"
    source.write_text(yaml.safe_dump(profile))
    with pytest.raises(ValueError, match="complete repository filename"):
        module.download_plan(source, tmp_path)
    assert not (tmp_path / "Qwen3.8-27B-GGUF").exists()


def test_unexpected_hf_path_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(hf_hub_download=lambda **kw: str(tmp_path / "unexpected.gguf")))
    with pytest.raises(ValueError, match="unexpected download path"):
        module.fetch({"repo_id": "org/model", "revision": "a" * 40, "filename": "model.gguf", "sha256": "0" * 64}, tmp_path / "model.gguf")


def test_profile_covers_serving_and_rejects_path_escape(tmp_path):
    source = ROOT / "models/qwen-q6-deepseek-flash.yaml"
    assert len(module.download_plan(source, tmp_path)) == 2
    profile = yaml.safe_load(source.read_text())
    profile["local"]["download"][0]["path"] = "../outside.gguf"
    modified = tmp_path / "profile.yaml"
    modified.write_text(yaml.safe_dump(profile))
    with pytest.raises(ValueError, match="invalid download.path"):
        module.download_plan(modified, tmp_path)


def test_download_and_serving_share_configured_model_root(tmp_path, monkeypatch):
    from agbench_runner import serving
    device = tmp_path / "device.env"
    device.write_text("LLAMA_MODEL_ROOT=.data/models\n")
    captured = {}
    def run(command, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(serving.subprocess, "run", run)
    monkeypatch.chdir(tmp_path)
    assert serving.manage_serving(ROOT, "config", "cuda", str(device)) == 0
    assert module.model_root(device) == ROOT / ".data/models"
    assert captured["env"]["LLAMA_MODEL_ROOT"] == str(module.model_root(device))


