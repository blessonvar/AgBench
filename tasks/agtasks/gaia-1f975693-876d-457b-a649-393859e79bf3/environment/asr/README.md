# Offline CPU ASR

This directory provides English ASR for the workload. All Agent architectures use the same image and existing
`bash` tool, without adding an MCP tool or persistent ASR service, task answers, or pregenerated transcripts.

## Quick Start

After building the workload image:

```bash
effbench-asr --check
effbench-asr /app/files/1f975693-876d-457b-a649-393859e79bf3.mp3 --output /app/transcript.json
```

`/app/TOOLS.md` documents discoverable Agent usage. `cli.py:transcribe(path)` returns JSON-compatible
segments/text, actual wall time, and Linux process peak RSS; `main(argv)` is the CLI entry point.
`--check` checks dependencies and loads the local model without reading task recordings or transcribing.

## Fixed Boundary

- `requirements.lock` pins the complete Python dependency closure and wheel hashes, resolved with Python 3.11
  Linux x86_64 binary wheels; builds use `pip --require-hashes --only-binary=:all:`.
- `download_model.py:download_model(manifest_path, output)` downloads, at build time only, the
  four runtime files declared in `model.json`, replacing destinations only after streaming size/SHA256 validation; large weights are not added to Git.
- The model uses an immutable Hub revision and must load from `/opt/effbench/asr/model` at runtime;
  `local_files_only=True` and `HF_HUB_OFFLINE=1` disable network fallback. Missing files cause failure.
- CPU int8,CT2 `cpu_threads=2`,`num_workers=1`,English,beam size 5,temperature 0,VAD off.
  OMP/MKL/OpenBLAS/NumExpr settings are also fixed and tokenizer parallelism disabled. CT2's two threads specify
  inference configuration, not process-wide thread limits or Docker CPU quotas; parallel Agent calls add resource demand.
- Bitwise-identical transcripts across CPUs/backends and sufficient memory at 2 GiB are not guaranteed.
  Original OS/base tags are not fully snapshot-locked; actual image IDs/packages are recorded without claiming bit-for-bit reproducibility.
- The tool neither reads private GT nor writes answer files. Real transcription smoke tests demonstrate tool availability, not oracle validation.

## Sources

- [faster-whisper v1.2.1](https://github.com/SYSTRAN/faster-whisper/tree/v1.2.1)
- [CTranslate2 installation](https://opennmt.net/CTranslate2/installation.html)
- [Pinned model](https://huggingface.co/Systran/faster-whisper-small.en/tree/d1d751a5f8271d482d14ca55d9e2deeebbae577f)

The model is MIT-licensed and approximately 464 MiB; measure runtime RAM and latency on the target platform.
Dependency updates require resolving the lock again, validating hashes, rerunning ASR tool tests, and creating a new workload revision.
