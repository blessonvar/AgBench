"""Validate private MNIST test assets before scoring; failures produce no reward or network access."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import sys


ASSET_ROOT = Path(__file__).resolve().with_name("assets")
_EXPECTED = {
    "MNIST/raw/t10k-images-idx3-ubyte": (7840016, [2051, 10000, 28, 28]),
    "MNIST/raw/t10k-labels-idx1-ubyte": (10008, [2049, 10000]),
}


def _read_regular(path: Path, limit: int) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError(f"invalid verifier asset type/size: {path.name}")
        payload = stream.read(limit + 1)
    if len(payload) > limit:
        raise ValueError(f"oversized verifier asset: {path.name}")
    return payload


def validate_assets(root: Path = ASSET_ROOT) -> dict:
    """Validate the two fixed test IDX files under root and return size/SHA256 evidence.

    root and MNIST/raw must be real directories. Missing files raise OSError;
    Raise ValueError on manifest/hash/size/IDX-shape mismatch. Read locally without downloading or modifying inputs.
    """

    root = Path(root)
    for directory in (root, root / "MNIST", root / "MNIST/raw"):
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f"invalid verifier asset directory: {directory}")
    manifest = json.loads(_read_regular(root / "manifest.json", 65536))
    if not isinstance(manifest, dict):
        raise ValueError("invalid verifier asset manifest")
    files = manifest.get("files", [])
    if (manifest.get("schema_version") != 1 or manifest.get("split") != "test"
            or manifest.get("torchvision_version") != "0.22.1"
            or not isinstance(files, list) or len(files) != 2
            or any(not isinstance(item, dict) for item in files)
            or {item.get("path") for item in files} != set(_EXPECTED)):
        raise ValueError("manifest must pin exactly the two MNIST test IDX files")
    evidence = []
    for item in files:
        size, header = _EXPECTED[item["path"]]
        if item.get("size") != size or item.get("idx_header") != header:
            raise ValueError(f"invalid MNIST test shape: {item['path']}")
        payload = _read_regular(root / item["path"], size)
        digest = hashlib.sha256(payload).hexdigest()
        header_bytes = 4 * len(header)
        actual_header = (list(struct.unpack(">" + "I" * len(header), payload[:header_bytes]))
                         if len(payload) >= header_bytes else [])
        if len(payload) != size or digest != item.get("sha256") or actual_header != header:
            raise ValueError(f"verifier asset integrity mismatch: {item['path']}")
        evidence.append({"path": item["path"], "size": size, "sha256": digest})
    return {"status": "passed", "revision": manifest["revision"], "files": evidence}


def main() -> int:
    """Check late-injected assets; print JSON on success, stderr/exit 2 on failure, without rewards."""

    try:
        evidence = validate_assets()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Verifier asset preflight failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps(evidence))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
