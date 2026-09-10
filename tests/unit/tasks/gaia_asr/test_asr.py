"""Validate pinned CPU ASR offline, parameter, input, and download boundaries without running models."""

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
WORKLOAD = ROOT / "tasks/agtasks/gaia-1f975693-876d-457b-a649-393859e79bf3"
ASR = WORKLOAD / "environment/asr"


def module(name):
    spec = importlib.util.spec_from_file_location(f"asr_test_{name}", ASR / f"{name}.py")
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


@pytest.fixture
def cli(tmp_path, monkeypatch):
    value = module("cli")
    for key in value.ENVIRONMENT:
        monkeypatch.setenv(key, "external-override")
    model = tmp_path / "model"
    model.mkdir()
    spec = json.loads((ASR / "model.json").read_text())
    for name in spec["files"]:
        (model / name).write_bytes(b"test")
        spec["files"][name]["bytes"] = 4
    (tmp_path / "model.json").write_text(json.dumps(spec))
    monkeypatch.setattr(value, "ROOT", tmp_path)
    monkeypatch.setattr(value, "MODEL_DIRECTORY", model)
    versions = {"faster-whisper": "1.2.1", "ctranslate2": "4.8.2", "av": "18.1.0", "numpy": "2.4.6"}
    monkeypatch.setattr(value, "version", versions.__getitem__)
    return value


def test_exact_offline_cpu_settings_and_effective_environment(cli, monkeypatch):
    calls = []
    def factory(path, **options):
        calls.append((path, options))
        return NS(model=NS(device="cpu", compute_type="int8_float32"))
    monkeypatch.setitem(sys.modules, "faster_whisper", NS(WhisperModel=factory))
    _, info = cli.load_model()
    assert calls == [(str(cli.MODEL_DIRECTORY), {"device": "cpu", "compute_type": "int8", "cpu_threads": 2,
                                               "num_workers": 1, "local_files_only": True})]
    assert info["transcribe_options"] == {"language": "en", "task": "transcribe", "beam_size": 5,
                                          "temperature": 0.0, "vad_filter": False,
                                          "condition_on_previous_text": True, "word_timestamps": False}
    assert {key: os.environ[key] for key in cli.ENVIRONMENT} == cli.ENVIRONMENT
    assert info["effective_compute_type"] == "int8_float32"


@pytest.mark.parametrize("failure", ["missing", "size", "version", "gpu", "float32"])
def test_no_download_or_backend_fallback(cli, monkeypatch, failure):
    calls = []
    def factory(*args, **kwargs):
        calls.append(True)
        return NS(model=NS(device="cuda" if failure == "gpu" else "cpu",
                           compute_type="float32" if failure == "float32" else "int8_float32"))
    monkeypatch.setitem(sys.modules, "faster_whisper", NS(WhisperModel=factory))
    if failure == "missing": (cli.MODEL_DIRECTORY / "tokenizer.json").unlink()
    if failure == "size": (cli.MODEL_DIRECTORY / "model.bin").write_bytes(b"bad")
    if failure == "version": monkeypatch.setattr(cli, "version", lambda _: "wrong")
    with pytest.raises(ValueError):
        cli.load_model()
    assert len(calls) == int(failure in {"gpu", "float32"})


def test_transcribe_consumes_generator_without_answer_writes(cli, tmp_path, monkeypatch):
    path = tmp_path / "input.mp3"
    path.write_bytes(b"test audio")
    consumed = []
    def segments():
        consumed.append(True)
        yield NS(start=0.0, end=1.0, text=" example")
        yield NS(start=1.0, end=2.0, text=" words")
    def infer(input_path, **options):
        assert input_path == str(path)
        assert options == cli.TRANSCRIBE_OPTIONS
        return segments(), NS(duration=2.0, language="en")
    monkeypatch.setattr(cli, "load_model", lambda: (NS(transcribe=infer), {"revision": "test"}))
    result = cli.transcribe(path)
    assert consumed == [True]
    assert result["text"] == "example words"
    assert result["input"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert result["elapsed_s"] >= 0 and result["max_rss_kib"] > 0
    assert not (tmp_path / "answer.txt").exists()


def test_missing_audio_fails_before_model_load(cli, tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "load_model", lambda: pytest.fail("model should not load"))
    with pytest.raises(ValueError, match="not a file"):
        cli.transcribe(tmp_path / "missing")


def test_check_never_transcribes_and_cli_json_routing(cli, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_model", lambda: (object(), {"revision": "test"}))
    monkeypatch.setattr(cli, "transcribe", lambda _: pytest.fail("--check must not transcribe"))
    assert cli.main(["--check"]) == 0
    assert json.loads(capsys.readouterr().out)["check"] == "passed"
    monkeypatch.setattr(cli, "transcribe", lambda _: {"text": "example"})
    output = tmp_path / "output.json"
    assert cli.main(["audio.mp3", "--output", str(output)]) == 0
    assert capsys.readouterr().out == ""
    assert json.loads(output.read_text()) == {"text": "example"}


def test_cli_error_has_nonzero_exit_and_stderr_only(cli, monkeypatch, capsys):
    def fail(path):
        raise RuntimeError("ASR unavailable")
    monkeypatch.setattr(cli, "transcribe", fail)
    assert cli.main(["audio.mp3"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "ASR unavailable" in captured.err


@pytest.mark.parametrize("args", [[], ["--check", "audio.mp3"], ["--threads", "8", "audio.mp3"]])
def test_cli_rejects_missing_or_unfixed_options(cli, args):
    with pytest.raises(SystemExit) as error:
        cli.main(args)
    assert error.value.code == 2


def test_download_streams_exact_fixed_assets(tmp_path, monkeypatch):
    downloader = module("download_model")
    requests = []
    class Response(io.BytesIO):
        def read(self, size=-1):
            assert size == 1024 * 1024
            return super().read(size)
    data = b"model test"
    spec = {"repository": "Systran/faster-whisper-small.en", "revision": "a" * 40,
            "files": {name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()} for name in downloader.FILES}}
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(spec))
    def request(url, **kwargs):
        requests.append(url)
        return Response(data)
    monkeypatch.setattr(downloader, "urlopen", request)
    result = downloader.download_model(manifest, tmp_path / "output")
    assert set(result["verified"]) == downloader.FILES
    assert all(f"/resolve/{'a' * 40}/" in url for url in requests)
    assert all((tmp_path / "output" / name).read_bytes() == data for name in downloader.FILES)
    assert not list((tmp_path / "output").glob(".download-*"))


@pytest.mark.parametrize("data", [b"too long", b"bad!", b"x"])
def test_failed_asset_never_replaces_existing_file(tmp_path, monkeypatch, data):
    downloader = module("download_model")
    expected = b"good"
    spec = {"repository": "Systran/faster-whisper-small.en", "revision": "a" * 40,
            "files": {name: {"bytes": 4, "sha256": hashlib.sha256(expected).hexdigest()} for name in sorted(downloader.FILES)}}
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(spec))
    output = tmp_path / "output"
    output.mkdir()
    (output / "config.json").write_bytes(expected)
    monkeypatch.setattr(downloader, "urlopen", lambda *a, **kw: io.BytesIO(data))
    with pytest.raises(ValueError):
        downloader.download_model(manifest, output)
    assert (output / "config.json").read_bytes() == expected
    assert not list(output.glob(".download-*"))


def test_build_and_task_exposure_preserve_private_boundary():
    task = yaml.safe_load((WORKLOAD / "task.yaml").read_text())
    assert task["schema_version"] == 2 and "tools" not in task
    assert task["environments"]["workspace"]["workspace"] == "/app"
    assert "mcp" not in task["environments"]["workspace"]
    assert task["environments"]["workspace"]["network"] == "none"
    assert "/app/TOOLS.md" in task["environments"]["workspace"]["description"]
    dockerfile = (WORKLOAD / "environment/Dockerfile.agbench").read_text()
    assert "--require-hashes" in dockerfile and "--only-binary=:all:" in dockerfile
    assert "cli.py --check" in dockerfile
    assert "cli.py /app/files/" not in dockerfile
    assert "COPY tests" not in dockerfile and "COPY evidence" not in dockerfile
    for relative, digest in {
        "instruction.md": "74bf90e992ca87e0c15a3099d3ed282c67b46779b0078c40766a7ed1c261ffb9",
        "tests/expected_answer.txt": "245661e4b4d4c23250f9353f786ca2fcfb4c8a6ab748b0a6169560a7cd7b080a",
        "tests/test.sh": "9dafd308aea24587db58dbf78fbbde1341b4ece5aa436602f18e16f5f9b1dd22",
        "solution/solve.sh": "63e0a8f8e9f502dab85eaa7575d661567a9d92fe29468b3b2b12e43e9780e8bd",
    }.items():
        assert hashlib.sha256((WORKLOAD / relative).read_bytes()).hexdigest() == digest
