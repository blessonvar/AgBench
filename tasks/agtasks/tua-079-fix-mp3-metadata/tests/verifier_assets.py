"""Private Verifier asset resolver; each workload owns a separate offline copy."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


ASSET_ROOT = Path(__file__).absolute().parent / "assets"
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_ASSET_BYTES = 1024 * 1024 * 1024


class AssetError(RuntimeError):
    """A missing or untrusted private cache cannot fall back to downloads or continue scoring."""


def _parts(relative):
    if not isinstance(relative, str) or "\\" in relative or "\x00" in relative:
        raise AssetError("invalid asset path")
    parts = relative.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise AssetError("asset path must be relative and contained")
    return parts


@contextmanager
def _open_regular(relative):
    """Read a regular file via dirfd/no-follow, rejecting path traversal and symlinks."""
    parts = _parts(relative)
    descriptors = []
    try:
        root = ASSET_ROOT.absolute()
        for parent in (root, *root.parents):
            if parent.is_symlink():
                raise AssetError("symlink in asset root")
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        descriptors.append(directory)
        for part in parts[:-1]:
            directory = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=directory)
            descriptors.append(directory)
        descriptor = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                             dir_fd=directory)
        with os.fdopen(descriptor, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise AssetError("asset is not a regular file")
            yield stream
    except OSError as error:
        raise AssetError(f"private asset unavailable: {relative}: {error.strerror}") from error
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise AssetError("duplicate manifest key")
        value[key] = item
    return value


def _manifest():
    with _open_regular("manifest.json") as stream:
        raw = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise AssetError("asset manifest too large")
    try:
        document = json.loads(raw, object_pairs_hook=_unique_object)
    except (ValueError, UnicodeError) as error:
        raise AssetError("invalid asset manifest JSON") from error
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise AssetError("unsupported asset manifest")
    assets = document.get("assets")
    if not isinstance(assets, list) or not 1 <= len(assets) <= 128:
        raise AssetError("invalid asset list")
    by_url = {}
    paths = {}
    for item in assets:
        if not isinstance(item, dict):
            raise AssetError("invalid asset entry")
        url = item.get("url")
        if not isinstance(url, str) or not url.startswith("https://") or url in by_url:
            raise AssetError("invalid or duplicate asset URL")
        path = item.get("path")
        _parts(path)
        digest = item.get("sha256")
        size = item.get("size_bytes")
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise AssetError("invalid asset SHA256")
        if type(size) is not int or not 0 < size <= MAX_ASSET_BYTES:
            raise AssetError("invalid asset size")
        if path in paths and paths[path] != (digest, size):
            raise AssetError("conflicting asset path")
        paths[path] = digest, size
        by_url[url] = item
    return by_url


def _verify(item):
    with _open_regular(item["path"]) as stream:
        before = os.fstat(stream.fileno())
        if before.st_size != item["size_bytes"]:
            raise AssetError("private asset size mismatch")
        digest = hashlib.sha256()
        total = 0
        while total <= item["size_bytes"]:
            block = stream.read(min(1024 * 1024, item["size_bytes"] + 1 - total))
            if not block:
                break
            total += len(block)
            digest.update(block)
        after = os.fstat(stream.fileno())
        if (total != item["size_bytes"] or digest.hexdigest() != item["sha256"]
                or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns)):
            raise AssetError("private asset SHA256 mismatch or changed during read")
    return ASSET_ROOT / item["path"]


def resolve_asset(url: str) -> Path:
    """Return a validated private file Path for its exact original URL.

    Args:
        url: Original HTTPS URL declared in the manifest; no arbitrary downloads or basename guesses.
    Returns:
        Workload-local asset Path retaining its file extension.
    Raises:
        AssetError: Unknown URL, missing manifest/file, or failed path/size/SHA validation.
    """
    assets = _manifest()
    if url not in assets:
        raise AssetError("asset URL not declared in private manifest")
    return _verify(assets[url])


def preflight() -> dict:
    """Validate all cached assets before scoring; return count/bytes or raise AssetError without rewards."""
    assets = _manifest()
    for item in assets.values():
        _verify(item)
    return {"assets": len(assets), "bytes": sum(item["size_bytes"] for item in assets.values())}


def main() -> int:
    """Keep --check silent; --resolve URL prints a path; errors use stderr and exit 2."""
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--resolve")
    arguments = parser.parse_args()
    try:
        if arguments.check:
            preflight()
        else:
            print(resolve_asset(arguments.resolve))
    except AssetError as error:
        print(f"Verifier asset preflight failed: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
