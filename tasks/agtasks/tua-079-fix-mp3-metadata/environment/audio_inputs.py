"""Prepare fixed MP3 inputs, rejecting corrupt audio or prefilled target metadata during build."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile


def _validate(path: Path, item: dict) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path}: expected a regular MP3 file")
    size = path.stat().st_size
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if size != item["size"] or digest != item["sha256"]:
        raise ValueError(f"{path.name}: input size/SHA256 mismatch")
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        check=True, capture_output=True, text=True, timeout=60,
    )
    media = json.loads(probe.stdout)
    audio = [stream for stream in media["streams"] if stream.get("codec_type") == "audio"]
    duration = float(media["format"].get("duration", "nan"))
    if (media["format"]["format_name"] != "mp3" or not audio
            or any(stream.get("codec_name") != "mp3" for stream in audio)
            or not math.isfinite(duration) or duration <= 0):
        raise ValueError(f"{path.name}: expected MP3 audio with positive duration")
    for metadata in [media["format"], *media["streams"]]:
        for name, value in metadata.get("tags", {}).items():
            if name.lower() in {"title", "artist"} and str(value).strip():
                raise ValueError(f"{path.name}: initial {name} must be blank")
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "1", "-i", str(path),
         "-map", "0:a", "-f", "null", "-"],
        check=True, capture_output=True, text=True, timeout=180,
    )
    return {"name": item["name"], "size": size, "sha256": digest,
            "duration_seconds": duration, "title": "", "artist": "", "decode_exit_code": 0}


def prepare_audio_inputs(manifest_path: Path, output_dir: Path, cache_dir: Path) -> list[dict]:
    """Prepare inputs from a manifest and return per-file evidence.

    manifest_path pins sources, sizes, and SHA256; output_dir is Music; cache_dir holds downloads.
    Validate existing inputs/caches too; never overwrite corrupt files. Invalid formats/metadata raise ValueError;
    Download, probe, and full-decode failures retain subprocess errors. Build-only, not a Verifier.
    """

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1 or len(manifest.get("files", [])) != 5:
        raise ValueError("audio manifest must describe exactly five pinned MP3 inputs")
    names = [item["name"] for item in manifest["files"]]
    if len(set(names)) != 5 or any(Path(name).name != name or not name.endswith(".mp3") for name in names):
        raise ValueError("audio input names must be distinct MP3 basenames")
    output_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    evidence = []
    for item in manifest["files"]:
        target = output_dir / item["name"]
        if not target.exists() and not target.is_symlink():
            if "snapshot" in item:
                source = manifest_path.parent / item["snapshot"]
                _validate(source, item)
            else:
                source = cache_dir / item["name"]
                if source.exists() or source.is_symlink():
                    _validate(source, item)
                else:
                    with tempfile.TemporaryDirectory(prefix="mp3-download-", dir=cache_dir) as temporary:
                        downloaded = Path(temporary) / item["name"]
                        subprocess.run(
                            ["curl", "-fL", "--retry", "3", "--max-time", "180",
                             item["url"], "-o", str(downloaded)], check=True,
                        )
                        _validate(downloaded, item)
                        downloaded.replace(source)
            with tempfile.TemporaryDirectory(prefix="mp3-install-", dir=output_dir) as temporary:
                staged = Path(temporary) / item["name"]
                shutil.copyfile(source, staged)
                _validate(staged, item)
                staged.replace(target)
        evidence.append(_validate(target, item))
    return evidence


def main() -> None:
    """Accept manifest/output/cache paths; print JSON on success and exit nonzero on failure."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("audio-inputs.json"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare_audio_inputs(args.manifest, args.output_dir, args.cache_dir), indent=2))


if __name__ == "__main__":
    main()
