#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["huggingface-hub>=1,<2", "pyyaml>=6,<7"]
# ///
"""Download and verify a pinned local GGUF from the project model profile without starting a service."""

import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import sys
import tomllib

import yaml


ROOT = Path(__file__).resolve().parents[1]


def model_root(device_env: Path) -> Path:
    """Read the model root from the device file without shell environment lookup or expression execution."""
    # Reuse the pure Python configuration parser without installing the Runner package.
    sys.path.insert(0, str(ROOT / 'runner/src'))
    from agbench_runner.device import load_device
    values = load_device(ROOT, str(device_env))
    value = values.get('LLAMA_MODEL_ROOT')
    if not value:
        raise ValueError('device env must define LLAMA_MODEL_ROOT')
    return Path(value).resolve()


def download_plan(profile_path: Path, destination: Path) -> list[tuple[dict, Path]]:
    """Validate sources, checksums, and serving path coverage before downloads or file writes."""
    profile = yaml.safe_load(profile_path.read_text())
    if profile['schema_version'] != 1:
        raise ValueError('unsupported profile schema')
    local = profile['local']
    entries = local['download']
    if not isinstance(entries, list) or not entries:
        raise ValueError('local.download must be a nonempty list')
    result = []
    paths = set()
    for entry in entries:
        for key in ['repo_id', 'revision', 'filename', 'path', 'sha256']:
            if not isinstance(entry[key], str) or not entry[key]:
                raise ValueError(f'invalid download.{key}')
        if not re.fullmatch(r'[0-9a-f]{40}', entry['revision']):
            raise ValueError('download revision must be a full Git commit')
        if not re.fullmatch(r'[0-9a-f]{64}', entry['sha256']):
            raise ValueError('invalid SHA-256')
        for key in ['filename', 'path']:
            path = PurePosixPath(entry[key])
            if path.is_absolute() or '..' in path.parts or str(path) == '.':
                raise ValueError(f'invalid download.{key}')
        target = (destination / entry['path']).resolve()
        target.relative_to(destination.resolve())
        _download_directory(entry, target).relative_to(destination.resolve())
        if target in paths:
            raise ValueError('duplicate download destination')
        paths.add(target)
        result.append((entry, target))
    serving = local['serving']
    for field in ['model_file', 'draft_file']:
        relative = serving.get(field)
        if relative and (destination / relative).resolve() not in paths:
            raise ValueError(f'local.download does not cover serving.{field}')
    return result


def sha256(path: Path) -> str:
    """Hash large model files with bounded memory using streaming reads."""
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _download_directory(entry: dict, target: Path) -> Path:
    """Compute HF local_dir while preserving the repository filename hierarchy, without moving files."""
    filename = PurePosixPath(entry['filename'])
    if filename.is_absolute() or '..' in filename.parts or not filename.parts:
        raise ValueError('invalid download.filename')
    if target.parts[-len(filename.parts):] != filename.parts:
        raise ValueError('download.path must end with the complete repository filename path')
    return target.parents[len(filename.parts) - 1]


def fetch(entry: dict, target: Path) -> str:
    """Download directly to the destination and verify SHA-256; verify existing files before reuse.

    Args:
        entry: Validated download entry containing repo_id, revision, filename, and sha256.
        target: Final model path, which must end with the complete repository filename path.
    Returns:
        Either verified existing or downloaded and verified.
    Raises:
        ValueError: Incompatible paths, an unexpected HF destination, or a checksum mismatch.
        OSError: Local files cannot be read or written; HF download errors propagate to the caller.
    """
    if target.exists():
        if sha256(target) != entry['sha256']:
            raise ValueError(f'existing model checksum mismatch: {target}; move it aside before retrying')
        return 'verified existing'
    local_dir = _download_directory(entry, target)
    from huggingface_hub import hf_hub_download

    downloaded = Path(hf_hub_download(
        repo_id=entry['repo_id'], filename=entry['filename'], revision=entry['revision'],
        local_dir=str(local_dir),
    )).resolve()
    if downloaded != target.resolve():
        raise ValueError(f'unexpected download path: {downloaded}; expected {target}')
    if sha256(downloaded) != entry['sha256']:
        raise ValueError(f'download checksum mismatch: {target}; move it aside before retrying')
    return 'downloaded and verified'


def main(argv: list[str] | None = None) -> int:
    """Parse standalone script arguments and return 0; the entry point reports configuration/download/verification failures with a nonzero exit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device-env', default='services/llama-cpp/device.env')
    parser.add_argument('--dry-run', action='store_true', help='Print download plan without downloading or writing model files.')
    args = parser.parse_args(argv)
    project = tomllib.loads((ROOT / 'agbench.toml').read_text())
    profile = ROOT / project['model_profile']
    destination = model_root(ROOT / args.device_env)
    plan = download_plan(profile, destination)
    for entry, target in plan:
        print(f'{entry["repo_id"]}@{entry["revision"]}/{entry["filename"]} -> {target}', flush=True)
        if not args.dry_run:
            print(fetch(entry, target), flush=True)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f'download failed: {error}', file=sys.stderr)
        raise SystemExit(1)
