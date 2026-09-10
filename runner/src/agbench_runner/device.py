"""Apply device env consistently within one CLI call; keep credentials in the separate host environment."""

from contextlib import contextmanager
import os
from pathlib import Path
import shlex
from typing import Iterator

DEFAULT_DEVICE_ENV = 'services/llama-cpp/device.env'
DEVICE_KEYS = {
    'LLAMA_MODEL_ROOT', 'LLAMA_CTX_SIZE', 'LLAMA_PARALLEL', 'LLAMA_CACHE_TYPE_K',
    'LLAMA_CACHE_TYPE_V', 'LLAMA_BATCH_SIZE', 'LLAMA_UBATCH_SIZE', 'LLAMA_GPU_LAYERS',
    'LLAMA_FLASH_ATTN', 'LLAMA_FIT', 'LLAMA_PORT', 'CUDA_DOCKER_ARCH', 'LLAMA_RENDER_DEVICE',
    'LOCAL_LLM_BASE_URL',
}


def load_device(root: Path, filename: str | None = None) -> dict[str, str]:
    """Read a device file relative to the project root, rejecting missing explicit paths.

    Args:
        root: Project root directory.
        filename: Optional file path; defaults to the standard device.env.
    Returns:
        Parsed device values with relative model paths resolved against the project
        root, or an empty mapping if the default file is absent.
    Raises:
        OSError: An explicitly requested file cannot be read.
        ValueError: A key, duplicate value, or syntax is invalid.
    """
    path = root / (filename or DEFAULT_DEVICE_ENV)
    if filename is None and not path.exists():
        return {}
    values = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        key, separator, raw = stripped.partition('=')
        key = key.strip()
        if not separator or key not in DEVICE_KEYS or key in values:
            raise ValueError(f'{path}:{number}: unsupported or duplicate device setting: {key}; model fields belong in model profile')
        parts = shlex.split(raw, comments=True, posix=True)
        if len(parts) > 1 or '$' in raw or '`' in raw:
            raise ValueError(f'{path}:{number}: device values must be literal; quote spaces')
        values[key] = parts[0] if parts else ''
    if values.get('LLAMA_MODEL_ROOT'):
        values['LLAMA_MODEL_ROOT'] = str((root / values['LLAMA_MODEL_ROOT']).resolve())
    port = values.get('LLAMA_PORT', '8080')
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise ValueError('LLAMA_PORT must be between 1 and 65535')
    values.setdefault('LOCAL_LLM_BASE_URL', f'http://127.0.0.1:{port}/v1')
    return values


@contextmanager
def device_environment(root: Path, filename: str | None = None) -> Iterator[dict[str, str]]:
    """Apply device settings for a CLI call and restore prior values afterward.

    File values take precedence over host variables with the same names.

    Args:
        root: Project root directory.
        filename: Optional device file path.
    Yields:
        The device values parsed for this call.
    Raises:
        OSError, ValueError: As documented by load_device.
    """
    values = load_device(root, filename)
    original = {key: os.environ.get(key) for key in DEVICE_KEYS}
    try:
        for key in DEVICE_KEYS:
            os.environ.pop(key, None)
        os.environ.update(values)
        yield values
    finally:
        for key, value in original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
