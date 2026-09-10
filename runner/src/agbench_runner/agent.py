"""Read Agent declarations and construct controlled Pi RPC commands."""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import re
import os
from typing import Any

import yaml

from .models import ModelProfileError, resolve_agent_models


AGENT_ID_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_-]*$"
)
ENVIRONMENT_NAME_PATTERN = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*$"
)
RUNNER_ENVIRONMENT_PREFIX = "AGBENCH_"
TOOL_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
MCP_MOUNT_PATH = "/opt/agbench/mcp"


def _expand_configuration(value: Any) -> Any:
    """Expand explicit ${NAME} or ${NAME:-default} without commands or recursive expansion."""
    if not isinstance(value, str):
        return value
    def replace(match: re.Match[str]) -> str:
        name, default = match.group(1), match.group(2)
        resolved = os.environ.get(name)
        if resolved:
            return resolved
        if default is not None:
            return default
        raise AgentConfigError(f"required configuration variable is missing: {name}")
    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}", replace, value)


class AgentConfigError(ValueError):
    """Indicate that an Agent declaration violates the AgBench boundary."""


@dataclass(frozen=True, slots=True)
class AgentRuntime:
    """Define a containerized Agent runtime."""

    image: str
    working_directory: str
    command: tuple[str, ...]
    extensions: tuple[str, ...]
    environment: tuple[tuple[str, str], ...] = ()
    inherit_environment: tuple[str, ...] = ()
    network: str = "host"


@dataclass(frozen=True, slots=True)
class AgentMcp:
    """Define an architecture-owned MCP bundle image, entry point, and exact tool inventory."""

    image: str
    bundle_path: str
    command: tuple[str, ...]
    tools: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AgentConfig:
    """Represent a validated Agent declaration with resolved paths."""

    id: str
    root: Path
    runtime: AgentRuntime
    mcp: AgentMcp
    model: str | None = None


def _require_mapping(
    value: object,
    field: str,
) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AgentConfigError(
            f"{field} must be a mapping",
        )

    if not all(isinstance(key, str) for key in value):
        raise AgentConfigError(
            f"{field} keys must be strings",
        )

    return value


def _require_keys(
    value: dict[str, Any],
    field: str,
    expected: set[str],
    optional: set[str] | None = None,
) -> None:
    optional = optional or set()
    actual = set(value)
    missing = expected - actual
    unknown = actual - expected - optional

    if missing:
        names = ", ".join(sorted(missing))
        raise AgentConfigError(
            f"{field} is missing fields: {names}",
        )

    if unknown:
        names = ", ".join(sorted(unknown))
        raise AgentConfigError(
            f"{field} has unknown fields: {names}",
        )


def _require_string(
    value: object,
    field: str,
) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AgentConfigError(
            f"{field} must be a non-empty string",
        )

    return value


def _parse_command(
    value: object, field: str = "runtime.command",
) -> tuple[str, ...]:

    if (
        not isinstance(value, list)
        or not value
        or not all(
            isinstance(item, str) and item
            for item in value
        )
    ):
        raise AgentConfigError(
            f"{field} must be a non-empty list of strings",
        )

    return tuple(value)


def _parse_extensions(
    value: object,
    working_directory: str,
) -> tuple[str, ...]:
    field = "runtime.extensions"

    if not isinstance(value, list):
        raise AgentConfigError(
            f"{field} must be a list of relative paths",
        )

    extensions: list[str] = []
    root = PurePosixPath(working_directory)

    for index, item in enumerate(value):
        relative = PurePosixPath(
            _require_string(item, f"{field}[{index}]")
        )
        if relative.is_absolute() or ".." in relative.parts:
            raise AgentConfigError(
                f"{field}[{index}] must be a relative "
                "container path"
            )
        extensions.append(str(root / relative))

    if len(set(extensions)) != len(extensions):
        raise AgentConfigError(
            f"{field} must not contain duplicates",
        )

    return tuple(extensions)


def _parse_environment_names(value: object) -> tuple[str, ...]:
    field = "runtime.inherit_environment"

    if not isinstance(value, list):
        raise AgentConfigError(
            f"{field} must be a list of variable names",
        )

    names: list[str] = []
    for index, item in enumerate(value):
        name = _require_string(item, f"{field}[{index}]")
        if not ENVIRONMENT_NAME_PATTERN.fullmatch(name):
            raise AgentConfigError(
                f"{field} has invalid variable name: {name}"
            )
        if name.startswith(RUNNER_ENVIRONMENT_PREFIX):
            raise AgentConfigError(
                f"{field} must not contain Runner-reserved "
                f"variable: {name}"
            )
        names.append(name)

    if len(set(names)) != len(names):
        raise AgentConfigError(
            f"{field} must not contain duplicates",
        )

    return tuple(names)


def _parse_working_directory(
    value: object, field: str = "runtime.working_directory",
) -> str:
    path = PurePosixPath(_require_string(value, field))

    if not path.is_absolute() or ".." in path.parts:
        raise AgentConfigError(
            f"{field} must be an absolute container path",
        )

    return str(path)


def _parse_environment(
    value: object,
) -> tuple[tuple[str, str], ...]:
    field = "runtime.environment"
    mapping = _require_mapping(value, field)

    environment: list[tuple[str, str]] = []
    for name, raw_value in mapping.items():
        if not ENVIRONMENT_NAME_PATTERN.fullmatch(name):
            raise AgentConfigError(
                f"{field} has invalid variable name: {name}"
            )
        if name.startswith(RUNNER_ENVIRONMENT_PREFIX):
            raise AgentConfigError(
                f"{field} must not define Runner-reserved variable: {name}"
            )
        environment.append(
            (name, _require_string(raw_value, f"{field}.{name}"))
        )

    return tuple(sorted(environment))


def _parse_mcp(value: object) -> AgentMcp:
    mapping = _require_mapping(value, "mcp")
    _require_keys(mapping, "mcp", {"image", "bundle_path", "command", "tools"})
    command = _parse_command(mapping["command"], "mcp.command")
    executable = PurePosixPath(command[0])
    if executable.is_absolute() or ".." in executable.parts or str(executable) == ".":
        raise AgentConfigError("mcp.command[0] must be a relative bundle path")
    tools = mapping["tools"]
    if (
        not isinstance(tools, list)
        or not tools
        or not all(isinstance(tool, str) and TOOL_NAME_PATTERN.fullmatch(tool) for tool in tools)
    ):
        raise AgentConfigError("mcp.tools must be a non-empty list of portable tool names")
    if len(set(tools)) != len(tools):
        raise AgentConfigError("mcp.tools must not contain duplicates")
    return AgentMcp(
        image=_require_string(mapping["image"], "mcp.image"),
        bundle_path=_parse_working_directory(mapping["bundle_path"], "mcp.bundle_path"),
        command=command,
        tools=tuple(tools),
    )


def load_agent_config(
    config_path: str | Path,
) -> AgentConfig:
    """Read and validate an Agent declaration.

    Args:
        config_path: Path to the Agent `agent.yaml`.

    Returns:
        An `AgentConfig` with resolved container paths and validated fields.

    Raises:
        AgentConfigError: The file is missing, YAML is invalid, or the declaration
            violates the schema version 3 boundary.
    """

    resolved_config_path = Path(config_path).resolve()

    if not resolved_config_path.is_file():
        raise AgentConfigError(
            "Agent configuration does not exist: "
            f"{resolved_config_path}",
        )

    try:
        document = yaml.safe_load(
            resolved_config_path.read_text(
                encoding="utf-8",
            )
        )
    except (OSError, yaml.YAMLError) as error:
        raise AgentConfigError(
            "cannot read Agent configuration: "
            f"{resolved_config_path}",
        ) from error

    mapping = dict(_require_mapping(document, "agent"))
    try:
        mapping = resolve_agent_models(mapping, resolved_config_path)
    except ModelProfileError as error:
        raise AgentConfigError(str(error)) from error
    if "model" in mapping:
        mapping["model"] = _expand_configuration(mapping["model"])
    runtime = mapping.get("runtime")
    if isinstance(runtime, dict) and isinstance(runtime.get("environment"), dict):
        mapping["runtime"] = {**runtime, "environment": {
            key: _expand_configuration(value)
            for key, value in runtime["environment"].items()
        }}
    _require_keys(
        mapping,
        "agent",
        {"schema_version", "id", "runtime", "mcp"},
        {"model"},
    )

    if mapping["schema_version"] != 3:
        raise AgentConfigError(
            "agent.schema_version must be 3",
        )

    agent_id = _require_string(
        mapping["id"],
        "agent.id",
    )

    if not AGENT_ID_PATTERN.fullmatch(agent_id):
        raise AgentConfigError(
            f"agent.id is invalid: {agent_id}",
        )

    runtime_mapping = _require_mapping(
        mapping["runtime"],
        "runtime",
    )
    _require_keys(
        runtime_mapping,
        "runtime",
        {
            "image",
            "working_directory",
            "command",
            "extensions",
        },
        {
            "environment",
            "inherit_environment",
            "network",
        },
    )

    agent_root = resolved_config_path.parent
    working_directory = _parse_working_directory(
        runtime_mapping["working_directory"]
    )

    return AgentConfig(
        id=agent_id,
        root=agent_root,
        runtime=AgentRuntime(
            image=_require_string(
                runtime_mapping["image"],
                "runtime.image",
            ),
            working_directory=working_directory,
            command=_parse_command(runtime_mapping["command"]),
            extensions=_parse_extensions(
                runtime_mapping["extensions"],
                working_directory,
            ),
            environment=_parse_environment(
                runtime_mapping.get("environment", {})
            ),
            inherit_environment=_parse_environment_names(
                runtime_mapping.get("inherit_environment", [])
            ),
            network=_require_string(
                runtime_mapping.get("network", "host"),
                "runtime.network",
            ),
        ),
        mcp=_parse_mcp(mapping["mcp"]),
        model=(
            _require_string(mapping["model"], "agent.model")
            if "model" in mapping
            else None
        ),
    )


def build_pi_rpc_command(
    agent: AgentConfig,
    benchmark_extension: str | Path,
    *,
    model: str | None = None,
) -> tuple[str, ...]:
    """Construct Pi RPC argv with uniform benchmark restrictions.

    Args:
        agent: Validated Agent configuration.
        benchmark_extension: Runner-controlled MCP extension file.
        model: Optional Pi model selector override.

    Returns:
        Command argv suitable for `PiRpcProcess`.

    Raises:
        AgentConfigError: The benchmark extension path or model is invalid.
    """

    extension_path = PurePosixPath(
        str(benchmark_extension)
    )
    if not extension_path.is_absolute():
        raise AgentConfigError(
            "benchmark extension must be an absolute "
            "container path",
        )

    selected_model = model if model is not None else agent.model
    if selected_model is not None and (
        not isinstance(selected_model, str)
        or not selected_model.strip()
    ):
        raise AgentConfigError(
            "model must be a non-empty string",
        )

    command = [
        *agent.runtime.command,
        "--mode",
        "rpc",
        "--no-session",
        "--no-extensions",
        "--no-skills",
        "--no-prompt-templates",
        "--no-builtin-tools",
        "--extension",
        str(extension_path),
    ]

    for extension in agent.runtime.extensions:
        command.extend(
            ["--extension", str(extension)]
        )

    if selected_model is not None:
        command.extend(["--model", selected_model])

    return tuple(command)
