"""Manage explicitly requested llama.cpp service actions using shared model profiles and device env."""

import os
from pathlib import Path
import subprocess

from .models import load_profile, serving_environment


from .device import DEVICE_KEYS, load_device


def manage_serving(root: Path, action: str, backend: str, device_env: str) -> int:
    """Run Compose config/up/down using the current profile without installing host drivers.

    Args:
        root: AgBench project root.
        action: config validates and displays configuration; up builds and starts;
            down stops and removes the service.
        backend: cuda or vulkan.
        device_env: Absolute device env file path or a path relative to root.
    Returns:
        Docker Compose exit code.
    Raises:
        ValueError: The action, backend, or device configuration is invalid.
        OSError: Files cannot be read or Docker cannot execute.
        ModelProfileError: The model profile is invalid.
    """
    if action not in {'config', 'up', 'down'} or backend not in {'cuda', 'vulkan'}:
        raise ValueError('invalid serving action/backend')
    path = (root / device_env).resolve()
    values = load_device(root, device_env)
    environment = dict(os.environ)
    # Use the selected file for device parameters so stale host values cannot silently override it.
    for key in DEVICE_KEYS:
        environment.pop(key, None)
    environment.update(values)
    environment.update(serving_environment(load_profile(root)))
    command = ['docker', 'compose', '--env-file', str(path), '-f',
               str(root / 'services/llama-cpp' / f'compose.{backend}.yaml'), action]
    if action == 'up':
        command += ['--detach', '--build']
    return subprocess.run(command, cwd=root, env=environment, check=False).returncode
