"""Validate fixed PNG integrity and Pillow decoding without OCR or solving the task."""

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

from PIL import Image


def validate_input(path: Path) -> dict:
    """Check the hash, PNG format, and full pixel decoding; raise on failure."""
    asset = json.loads(Path(__file__).with_name("assets.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != asset["sha256"]:
        raise ValueError("input SHA256 mismatch")
    with Image.open(path) as image:
        if image.format != "PNG":
            raise ValueError("expected PNG input")
        image.verify()
    with Image.open(path) as image:
        image.load()
        size = image.size
        if min(size) <= 0:
            raise ValueError("empty image")
    return {"input_sha256": asset["sha256"], "size": size, "pillow": version("Pillow")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path,
                        default=Path("/app/files/6359a0b1-8f7b-499b-9336-840f9ab90688.png"))
    print(json.dumps(validate_input(parser.parse_args().path), sort_keys=True))
