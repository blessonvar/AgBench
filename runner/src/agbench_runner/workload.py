"""Read and validate AgBench workload declarations."""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import re
from typing import Any

import yaml


TASK_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
NODE_ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


class WorkloadError(ValueError):
    """Indicate that a workload declaration violates the AgBench boundary."""


@dataclass(frozen=True, slots=True)
class BuildConfig:
    """Define Docker build inputs for an environment image."""

    context: Path
    dockerfile: Path


@dataclass(frozen=True, slots=True)
class EnvironmentNode:
    """Define an isolated task environment node."""

    id: str
    description: str
    build: BuildConfig
    image: str
    network: str
    workspace: str


@dataclass(frozen=True, slots=True)
class VerifierConfig:
    """Define the target environment node for the shared Verifier."""

    node: str


@dataclass(frozen=True, slots=True)
class Workload:
    """Represent a validated workload declaration with resolved paths."""

    id: str
    root: Path
    instruction_path: Path
    environments: tuple[EnvironmentNode, ...]
    verifier: VerifierConfig


def _require_mapping(
    value: object,
    field: str,
) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkloadError(f"{field} must be a mapping")

    if not all(isinstance(key, str) for key in value):
        raise WorkloadError(
            f"{field} keys must be strings",
        )

    return value


def _require_keys(
    value: dict[str, Any],
    field: str,
    expected: set[str],
) -> None:
    actual = set(value)
    missing = expected - actual
    unknown = actual - expected

    if missing:
        names = ", ".join(sorted(missing))
        raise WorkloadError(
            f"{field} is missing fields: {names}",
        )

    if unknown:
        names = ", ".join(sorted(unknown))
        raise WorkloadError(
            f"{field} has unknown fields: {names}",
        )


def _require_string(
    value: object,
    field: str,
) -> str:
    if not isinstance(value, str) or not value.strip():
        raise WorkloadError(
            f"{field} must be a non-empty string",
        )

    return value


def _resolve_inside(
    root: Path,
    value: object,
    field: str,
) -> Path:
    relative = Path(_require_string(value, field))

    if relative.is_absolute():
        raise WorkloadError(
            f"{field} must be relative",
        )

    resolved = (root / relative).resolve()

    if not resolved.is_relative_to(root):
        raise WorkloadError(
            f"{field} escapes the workload directory",
        )

    return resolved


def _parse_build(
    value: object,
    workload_root: Path,
    field: str,
) -> BuildConfig:
    mapping = _require_mapping(value, field)
    _require_keys(
        mapping,
        field,
        {"context", "dockerfile"},
    )

    context = _resolve_inside(
        workload_root,
        mapping["context"],
        f"{field}.context",
    )

    if not context.is_dir():
        raise WorkloadError(
            f"{field}.context does not exist: {context}",
        )

    dockerfile = _resolve_inside(
        context,
        mapping["dockerfile"],
        f"{field}.dockerfile",
    )

    if not dockerfile.is_file():
        raise WorkloadError(
            f"{field}.dockerfile does not exist: {dockerfile}",
        )

    return BuildConfig(
        context=context,
        dockerfile=dockerfile,
    )


def _parse_workspace(value: object, field: str) -> str:
    path = PurePosixPath(_require_string(value, field))
    if not path.is_absolute() or ".." in path.parts:
        raise WorkloadError(f"{field} must be an absolute container path")
    return str(path)


def _parse_environment(
    node_id: str,
    value: object,
    workload_root: Path,
) -> EnvironmentNode:
    field = f"environments.{node_id}"

    if not NODE_ID_PATTERN.fullmatch(node_id):
        raise WorkloadError(
            f"{field} has an invalid node ID",
        )

    mapping = _require_mapping(value, field)
    _require_keys(
        mapping,
        field,
        {
            "description",
            "build",
            "image",
            "network",
            "workspace",
        },
    )

    return EnvironmentNode(
        id=node_id,
        description=_require_string(
            mapping["description"],
            f"{field}.description",
        ),
        build=_parse_build(
            mapping["build"],
            workload_root,
            f"{field}.build",
        ),
        image=_require_string(
            mapping["image"],
            f"{field}.image",
        ),
        network=_require_string(
            mapping["network"],
            f"{field}.network",
        ),
        workspace=_parse_workspace(
            mapping["workspace"],
            f"{field}.workspace",
        ),
    )


def _parse_verifier(
    value: object,
    environment_ids: set[str],
) -> VerifierConfig:
    field = "verifier"
    mapping = _require_mapping(value, field)
    _require_keys(mapping, field, {"node"})
    node = _require_string(
        mapping["node"],
        "verifier.node",
    )

    if node not in environment_ids:
        raise WorkloadError(
            "verifier.node must reference a declared "
            f"environment node: {node}",
        )

    return VerifierConfig(node=node)


def load_workload(
    task_path: str | Path,
) -> Workload:
    """Read and validate an AgBench workload.

    Args:
        task_path: Path to the workload `task.yaml`.

    Returns:
        A `Workload` with resolved paths and validated fields.

    Raises:
        WorkloadError: The file is missing, YAML is invalid, or the declaration
            violates the schema version 2 boundary.
    """

    resolved_task_path = Path(task_path).resolve()

    if not resolved_task_path.is_file():
        raise WorkloadError(
            f"workload file does not exist: {resolved_task_path}",
        )

    try:
        document = yaml.safe_load(
            resolved_task_path.read_text(
                encoding="utf-8",
            )
        )
    except (OSError, yaml.YAMLError) as error:
        raise WorkloadError(
            f"cannot read workload: {resolved_task_path}",
        ) from error

    mapping = _require_mapping(document, "workload")
    _require_keys(
        mapping,
        "workload",
        {
            "schema_version",
            "id",
            "instruction",
            "environments",
            "verifier",
        },
    )

    if mapping["schema_version"] != 2:
        raise WorkloadError(
            "workload.schema_version must be 2",
        )

    workload_id = _require_string(
        mapping["id"],
        "workload.id",
    )

    if not TASK_ID_PATTERN.fullmatch(workload_id):
        raise WorkloadError(
            "workload.id is invalid",
        )

    workload_root = resolved_task_path.parent
    instruction_path = _resolve_inside(
        workload_root,
        mapping["instruction"],
        "workload.instruction",
    )

    if not instruction_path.is_file():
        raise WorkloadError(
            "workload.instruction does not exist: "
            f"{instruction_path}",
        )

    environment_mapping = _require_mapping(
        mapping["environments"],
        "workload.environments",
    )

    if not environment_mapping:
        raise WorkloadError(
            "workload.environments must not be empty",
        )

    environments = tuple(
        _parse_environment(
            node_id,
            value,
            workload_root,
        )
        for node_id, value in environment_mapping.items()
    )

    tests_path = workload_root / "tests"
    test_entry_point = tests_path / "test.sh"

    if not tests_path.is_dir():
        raise WorkloadError(
            "workload tests directory does not exist: "
            f"{tests_path}",
        )

    if not test_entry_point.is_file():
        raise WorkloadError(
            "workload Verifier entry point does not exist: "
            f"{test_entry_point}",
        )

    return Workload(
        id=workload_id,
        root=workload_root,
        instruction_path=instruction_path,
        environments=environments,
        verifier=_parse_verifier(
            mapping["verifier"],
            {node.id for node in environments},
        ),
    )
