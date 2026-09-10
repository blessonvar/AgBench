"""Resolve project model profiles into role-specific provider and serving settings."""

import copy
import json
from pathlib import Path, PurePosixPath
import tomllib
from typing import Any

import yaml


class ModelProfileError(ValueError):
    """Indicate a missing model profile or fields that violate the runtime contract."""


def load_profile(root: Path) -> dict[str, Any]:
    """Read the project model_profile and validate its local/cloud configuration.

    Args:
        root: Directory containing agbench.toml, used to resolve the profile path.
    Returns:
        A profile mapping without credentials.
    Raises:
        ModelProfileError: Configuration is missing, or the schema or model
            capabilities are invalid.
    """
    try:
        project = tomllib.loads((root / 'agbench.toml').read_text())
        path = root / project['model_profile']
        profile = yaml.safe_load(path.read_text())
        if profile['schema_version'] != 1:
            raise ValueError('unsupported model profile schema')
        local, cloud = profile['local'], profile['cloud']
        for key in ['alias', 'thinking']:
            if not isinstance(local[key], str) or not local[key].strip():
                raise ValueError(f'invalid local.{key}')
        for key in ['context_window', 'max_tokens']:
            if type(local[key]) is not int or local[key] <= 0:
                raise ValueError(f'invalid local.{key}')
        if local['max_tokens'] > local['context_window']:
            raise ValueError('max_tokens exceeds context_window')
        if type(local['reasoning']) is not bool or not isinstance(local.get('compatibility', {}), dict):
            raise ValueError('invalid local capabilities')
        if not isinstance(cloud['model'], str) or '/' not in cloud['model']:
            raise ValueError('cloud.model must be provider/model')
        levels = {'off', 'minimal', 'low', 'medium', 'high', 'xhigh'}
        if local['thinking'] not in levels or cloud['thinking'] not in levels:
            raise ValueError('invalid thinking level')
        if not local['reasoning'] and local['thinking'] != 'off':
            raise ValueError('non-reasoning local model requires thinking=off')
        names = cloud.get('credential_environment', [])
        if not isinstance(names, list) or any(not isinstance(n, str) or not n.isidentifier() for n in names):
            raise ValueError('invalid credential environment names')
        serving_environment(profile)
        return profile
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError) as error:
        raise ModelProfileError(f'cannot load model profile: {error}') from error


def serving_environment(profile: dict[str, Any]) -> dict[str, str]:
    """Convert a model profile into serving parameters without device settings or credentials.

    Args:
        profile: Profile containing local serving configuration.
    Returns:
        Model environment variables suitable for Docker Compose.
    Raises:
        ValueError: File paths escape their boundary or serving parameters are invalid.
    """
    local = profile['local']
    serving = local['serving']
    for key in ['model_file', 'draft_file']:
        value = serving.get(key, '')
        if key == 'model_file' and not value:
            raise ValueError('model_file is required')
        if not isinstance(value, str) or '\n' in value or '\r' in value:
            raise ValueError(f'invalid {key}')
        path = PurePosixPath(value)
        if path.is_absolute() or '..' in path.parts:
            raise ValueError(f'{key} must stay inside model root')
    maximum = serving.get('draft_max', 2)
    if type(maximum) is not int or maximum <= 0:
        raise ValueError('invalid draft_max')
    kwargs = serving.get('chat_template_kwargs', {})
    if not isinstance(kwargs, dict):
        raise ValueError('chat_template_kwargs must be a mapping')
    return {
        'LLAMA_MODEL_FILE': serving['model_file'],
        'LLAMA_MODEL_ALIAS': local['alias'],
        'LLAMA_DRAFT_FILE': serving.get('draft_file', ''),
        'LLAMA_DRAFT_MAX': str(maximum),
        'LLAMA_CHAT_TEMPLATE_KWARGS': json.dumps(kwargs, separators=(',', ':')) if kwargs else '',
    }


def resolve_agent_models(document: dict[str, Any], config_path: Path) -> dict[str, Any]:
    """Resolve Agent local/cloud roles while preserving explicit provider/model declarations.

    Args:
        document: Parsed Agent mapping.
        config_path: Agent YAML path used to search upward for agbench.toml.
    Returns:
        An independent mapping with resolved selectors, thinking, adapter, and
        credential names.
    Raises:
        ModelProfileError: An alias lacks a usable project/profile or conflicts with
            manually declared model configuration.
    """
    parent = document.get('model')
    runtime = document.get('runtime', {})
    if not isinstance(runtime, dict):
        return document
    env = runtime.get('environment', {})
    if not isinstance(env, dict):
        return document
    child = env.get('PI_SUBAGENT_MODEL')
    roles = {value for value in [parent, child] if isinstance(value, str) and value in {'local', 'cloud'}}
    if not roles:
        return document
    root = next((p for p in config_path.parents if (p / 'agbench.toml').is_file()), None)
    if root is None:
        raise ModelProfileError('role-based Agent declaration must belong to an AgBench project')
    profile = load_profile(root)
    result = copy.deepcopy(document)
    rt = result['runtime']
    values = rt.setdefault('environment', {})
    if any(key.startswith('PI_LOCAL_') for key in values) or 'PI_SUBAGENT_THINKING' in values:
        raise ModelProfileError('model metadata belongs in model profile, not Agent environment')
    selectors = {'local': 'local/' + profile['local']['alias'], 'cloud': profile['cloud']['model']}
    if isinstance(parent, str) and parent in roles:
        if '--thinking' in rt['command']:
            raise ModelProfileError('thinking belongs in model profile')
        result['model'] = selectors[parent]
        rt['command'] += ['--thinking', profile[parent]['thinking']]
    if isinstance(child, str) and child in roles:
        values['PI_SUBAGENT_MODEL'] = selectors[child]
        values['PI_SUBAGENT_THINKING'] = profile[child]['thinking']
    if 'local' in roles:
        local = profile['local']
        values.update({
            'PI_LOCAL_MODEL_ID': local['alias'],
            'PI_LOCAL_CONTEXT_WINDOW': str(local['context_window']),
            'PI_LOCAL_MAX_TOKENS': str(local['max_tokens']),
            'PI_LOCAL_REASONING': str(local['reasoning']).lower(),
            'PI_LOCAL_COMPAT': json.dumps(local.get('compatibility', {}), separators=(',', ':')),
            'PI_LOCAL_BASE_URL': '${LOCAL_LLM_BASE_URL:-http://127.0.0.1:8080/v1}',
        })
        if 'runtime/pi/extensions/local.ts' not in rt['extensions']:
            rt['extensions'].insert(0, 'runtime/pi/extensions/local.ts')
    if 'cloud' in roles:
        rt['inherit_environment'] = sorted(set(rt.get('inherit_environment', [])) |
                                           set(profile['cloud'].get('credential_environment', [])))
    return result
