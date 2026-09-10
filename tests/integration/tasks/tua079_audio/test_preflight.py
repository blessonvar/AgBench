"""Validate build preflight with real codecs without running an Agent or Verifier."""

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

import pytest


ENVIRONMENT = (Path(__file__).resolve().parents[4]
               / "tasks/agtasks/tua-079-fix-mp3-metadata/environment")
pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg/ffprobe are required",
)


@pytest.fixture
def audio():
    spec = importlib.util.spec_from_file_location("tua079_real_audio", ENVIRONMENT / "audio_inputs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _item(path):
    return {"name": path.name, "size": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _mp3(path, metadata=None):
    command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.1",
               "-map_metadata", "-1"]
    if metadata:
        command.extend(["-metadata", metadata])
    subprocess.run([*command, "-codec:a", "libmp3lame", str(path)], check=True)


def test_five_blank_inputs_pass_real_codec_and_existing_target_validation(audio, tmp_path):
    manifest = tmp_path / "audio-inputs.json"
    items = []
    for index in range(5):
        path = tmp_path / f"synthetic-{index}.mp3"
        _mp3(path)
        items.append({**_item(path), "snapshot": path.name})
    manifest.write_text(json.dumps({"schema_version": 1, "files": items}))
    results = audio.prepare_audio_inputs(manifest, tmp_path / "Music", tmp_path / "cache")
    assert len(results) == 5
    assert all(item["duration_seconds"] > 0 and item["decode_exit_code"] == 0 for item in results)
    assert audio.prepare_audio_inputs(manifest, tmp_path / "Music", tmp_path / "cache") == results


def test_html_with_matching_hash_is_not_audio(audio, tmp_path):
    path = tmp_path / "invalid.mp3"
    path.write_text("<!DOCTYPE html><title>Google Drive - Virus scan warning</title>")
    with pytest.raises(subprocess.CalledProcessError):
        audio._validate(path, _item(path))


@pytest.mark.parametrize("metadata", ["title=Already filled", "artist=Already filled"])
def test_filled_metadata_is_not_an_initial_input(audio, tmp_path, metadata):
    path = tmp_path / "tagged.mp3"
    _mp3(path, metadata)
    with pytest.raises(ValueError, match="must be blank"):
        audio._validate(path, _item(path))
