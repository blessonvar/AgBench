#!/opt/effbench/asr/venv/bin/python
"""Transcribe user-specified audio with fixed English CPU ASR without interpreting answers or reading private GT."""

import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import resource
import sys
import time

ROOT = Path(__file__).resolve().parent
MODEL_DIRECTORY = ROOT / "model"
ENVIRONMENT = {
    "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
    "OMP_NUM_THREADS": "2", "MKL_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1", "TOKENIZERS_PARALLELISM": "false",
}
MODEL_OPTIONS = {"device": "cpu", "compute_type": "int8", "cpu_threads": 2,
                 "num_workers": 1, "local_files_only": True}
TRANSCRIBE_OPTIONS = {"language": "en", "task": "transcribe", "beam_size": 5,
                      "temperature": 0.0, "vad_filter": False,
                      "condition_on_previous_text": True, "word_timestamps": False}


def load_model():
    """Load only the pinned local model; fail on missing files, wrong versions, or unavailable CPU int8; never download or fall back to GPU."""
    os.environ.update(ENVIRONMENT)
    spec = json.loads((ROOT / "model.json").read_text(encoding="utf-8"))
    for name, expected in spec["files"].items():
        path = MODEL_DIRECTORY / name
        if not path.is_file() or path.stat().st_size != expected["bytes"]:
            raise ValueError(f"missing or incomplete local ASR asset: {name}")
    versions = {name: version(name) for name in ("faster-whisper", "ctranslate2", "av", "numpy")}
    if versions["faster-whisper"] != "1.2.1" or versions["ctranslate2"] != "4.8.2":
        raise ValueError("ASR engine version mismatch")
    from faster_whisper import WhisperModel
    model = WhisperModel(str(MODEL_DIRECTORY), **MODEL_OPTIONS)
    if model.model.device != "cpu" or not model.model.compute_type.startswith("int8"):
        raise ValueError("CPU int8 ASR backend unavailable")
    metadata = {"repository": spec["repository"], "revision": spec["revision"],
                "versions": versions, "model_options": MODEL_OPTIONS,
                "transcribe_options": TRANSCRIBE_OPTIONS, "environment": ENVIRONMENT,
                "effective_compute_type": model.model.compute_type}
    return model, metadata


def transcribe(path: Path) -> dict:
    """Transcribe a path into segments/text and wall/RSS evidence; write no answers and let callers handle errors."""
    if not path.is_file():
        raise ValueError(f"audio input is not a file: {path}")
    started = time.monotonic()
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    model, metadata = load_model()
    segments, info = model.transcribe(str(path), **TRANSCRIBE_OPTIONS)
    rows = [{"start_s": segment.start, "end_s": segment.end, "text": segment.text}
            for segment in segments]
    return {"schema_version": 1, "model": metadata,
            "input": {"path": str(path), "sha256": digest.hexdigest()},
            "audio": {"duration_s": info.duration, "language": info.language},
            "segments": rows, "text": "".join(row["text"] for row in rows).strip(),
            "elapsed_s": time.monotonic() - started,
            "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def main(argv=None) -> int:
    """Accept audio and optional --output; --check only loads the model; failures exit nonzero."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", nargs="?", type=Path)
    parser.add_argument("--output", type=Path, help="JSON output path; omitted means stdout")
    parser.add_argument("--check", action="store_true", help="load offline model only, without transcription")
    args = parser.parse_args(argv)
    if args.check and args.audio is not None:
        parser.error("--check does not accept an audio input")
    if not args.check and args.audio is None:
        parser.error("audio input is required")
    try:
        payload = {"check": "passed", "model": load_model()[1]} if args.check else transcribe(args.audio)
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text, encoding="utf-8")
        else:
            print(text, end="")
    except Exception as exc:
        print(f"effbench-asr: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
