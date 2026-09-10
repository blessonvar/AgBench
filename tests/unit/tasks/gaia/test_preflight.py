"""Validate preflight input integrity and the audio process boundary."""

import json
from pathlib import Path
import runpy
import subprocess
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[4]
TASKS = (
    ("bfcd99e1-0690-4b53-a85c-0174a8629083", ("pypdf", "openpyxl")),
    ("7dd30055-0198-452e-8c25-f73dbe27dcb8", ("Bio",)),
    ("6359a0b1-8f7b-499b-9336-840f9ab90688", ("PIL",)),
    ("1f975693-876d-457b-a649-393859e79bf3", ()),
)
AUDIO = ROOT / "tasks/agtasks" / f"gaia-{TASKS[-1][0]}" / "environment"


@pytest.mark.parametrize("task,dependencies", TASKS)
def test_rejects_modified_input_before_decoding(tmp_path: Path, task: str, dependencies: tuple) -> None:
    for name in dependencies:
        pytest.importorskip(name)
    module = runpy.run_path(str(ROOT / "tasks/agtasks" / f"gaia-{task}" / "environment/preflight.py"))
    invalid = tmp_path / "modified-input"
    invalid.write_bytes(b"not the pinned attachment")
    with pytest.raises(ValueError, match="SHA256"):
        module["validate_input"](invalid)
    with pytest.raises(FileNotFoundError):
        module["validate_input"](tmp_path / "missing")


def test_audio_runs_probe_and_full_decode_without_transcription(monkeypatch) -> None:
    module = runpy.run_path(str(AUDIO / "preflight.py"))
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        data = {"streams": [{"codec_name": "mp3", "sample_rate": "44100", "channels": 1}],
                "format": {"duration": "1.0"}}
        return SimpleNamespace(stdout=json.dumps(data))

    monkeypatch.setattr(module["subprocess"], "run", run)
    result = module["validate_input"](AUDIO / "workspace" / f"{TASKS[-1][0]}.mp3")
    assert [command[0] for command, _ in calls] == ["ffprobe", "ffmpeg"]
    assert "-xerror" in calls[1][0] and "null" in calls[1][0]
    assert all(kwargs["check"] and kwargs["timeout"] > 0 for _, kwargs in calls)
    assert result["transcription"] == "not_performed"


@pytest.mark.parametrize("failure", [FileNotFoundError("ffprobe"), subprocess.CalledProcessError(1, "ffprobe")])
def test_audio_tool_failure_is_not_reported_as_pass(monkeypatch, failure: Exception) -> None:
    module = runpy.run_path(str(AUDIO / "preflight.py"))

    def run(*args, **kwargs):
        raise failure

    monkeypatch.setattr(module["subprocess"], "run", run)
    with pytest.raises(type(failure)):
        module["validate_input"](AUDIO / "workspace" / f"{TASKS[-1][0]}.mp3")


def test_audio_rejects_probe_without_valid_mp3_stream(monkeypatch) -> None:
    module = runpy.run_path(str(AUDIO / "preflight.py"))
    monkeypatch.setattr(module["subprocess"], "run", lambda *a, **k: SimpleNamespace(stdout="{}"))
    with pytest.raises(ValueError, match="metadata"):
        module["validate_input"](AUDIO / "workspace" / f"{TASKS[-1][0]}.mp3")
