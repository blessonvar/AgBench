"""Probe and fully decode the fixed MP3 without transcription or answer generation."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess


def validate_input(path: Path) -> dict:
    """Check the hash, audio stream, and full decoding; raise for missing tools or failures."""
    asset = json.loads(Path(__file__).with_name("assets.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != asset["sha256"]:
        raise ValueError("input SHA256 mismatch")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
         "stream=codec_name,sample_rate,channels:format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True, timeout=60,
    )
    metadata = json.loads(result.stdout)
    streams = metadata.get("streams", [])
    duration = float(metadata.get("format", {}).get("duration", "nan"))
    if (len(streams) != 1 or streams[0].get("codec_name") != "mp3"
            or int(streams[0].get("sample_rate", 0)) <= 0
            or int(streams[0].get("channels", 0)) <= 0
            or not math.isfinite(duration) or duration <= 0):
        raise ValueError("invalid MP3 metadata")
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
         "-map", "0:a:0", "-f", "null", "-"],
        check=True, capture_output=True, text=True, timeout=120,
    )
    return {"input_sha256": asset["sha256"], "duration_seconds": duration,
            "stream": streams[0], "decode": "passed", "transcription": "not_performed"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path,
                        default=Path("/app/files/1f975693-876d-457b-a649-393859e79bf3.mp3"))
    print(json.dumps(validate_input(parser.parse_args().path), sort_keys=True))
