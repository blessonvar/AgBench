"""Validate AgBench workload loading, validation boundaries, and path invariants."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from agbench_runner.workload import (
    WorkloadError,
    load_workload,
)


def _environment(
    node_id: str,
    description: str,
) -> dict[str, Any]:
    return {
        "description": description,
        "build": {
            "context": f"environment/{node_id}",
            "dockerfile": "Dockerfile",
        },
        "image": f"agbench/{node_id}:dev",
        "network": "none",
        "workspace": "/app",
    }


def _workload_document(
    environments: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    return {
        "schema_version": 2,
        "id": "test-workload",
        "instruction": "instruction.md",
        "environments": environments,
        "verifier": {
            "node": next(iter(environments)),
        },
    }


def _write_workload(
    tmp_path: Path,
    document: dict[str, Any],
) -> Path:
    instruction_path = tmp_path / "instruction.md"
    instruction_path.write_text(
        "Complete the task.\n",
        encoding="utf-8",
    )
    tests_path = tmp_path / "tests"
    tests_path.mkdir()
    (tests_path / "test.sh").write_text(
        "#!/bin/sh\n",
        encoding="utf-8",
    )

    environments = document.get("environments")

    if isinstance(environments, dict):
        for node_id in environments:
            context = (
                tmp_path
                / "environment"
                / str(node_id)
            )
            context.mkdir(parents=True)
            (context / "Dockerfile").write_text(
                "FROM scratch\n",
                encoding="utf-8",
            )

    task_path = tmp_path / "task.yaml"
    task_path.write_text(
        yaml.safe_dump(
            document,
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    return task_path


def test_loads_single_node_workload(
    tmp_path: Path,
) -> None:
    task_path = _write_workload(
        tmp_path,
        _workload_document(
            {
                "workspace": _environment(
                    "workspace",
                    "Contains hello.md.",
                ),
            }
        ),
    )

    workload = load_workload(task_path)

    assert workload.id == "test-workload"
    assert workload.root == tmp_path.resolve()
    assert workload.instruction_path == (
        tmp_path / "instruction.md"
    ).resolve()

    assert len(workload.environments) == 1

    node = workload.environments[0]

    assert node.id == "workspace"
    assert node.description == "Contains hello.md."
    assert node.image == "agbench/workspace:dev"
    assert node.network == "none"
    assert node.build.context == (
        tmp_path / "environment/workspace"
    ).resolve()
    assert node.build.dockerfile == (
        tmp_path
        / "environment/workspace/Dockerfile"
    ).resolve()
    assert node.workspace == "/app"

    assert workload.verifier.node == "workspace"


def test_preserves_multi_node_declaration_order(
    tmp_path: Path,
) -> None:
    task_path = _write_workload(
        tmp_path,
        _workload_document(
            {
                "node_1": _environment(
                    "node_1",
                    "Contains hello-1.md.",
                ),
                "node_2": _environment(
                    "node_2",
                    "Contains hello-2.md.",
                ),
            }
        ),
    )

    workload = load_workload(task_path)

    assert [
        node.id
        for node in workload.environments
    ] == ["node_1", "node_2"]

    assert [
        node.description
        for node in workload.environments
    ] == [
        "Contains hello-1.md.",
        "Contains hello-2.md.",
    ]


def test_rejects_missing_node_description(
    tmp_path: Path,
) -> None:
    node = _environment(
        "workspace",
        "Contains hello.md.",
    )
    del node["description"]

    task_path = _write_workload(
        tmp_path,
        _workload_document(
            {"workspace": node}
        ),
    )

    with pytest.raises(
        WorkloadError,
        match="missing fields: description",
    ):
        load_workload(task_path)


def test_rejects_invalid_node_id(
    tmp_path: Path,
) -> None:
    task_path = _write_workload(
        tmp_path,
        _workload_document(
            {
                "1-node": _environment(
                    "1-node",
                    "Invalid node.",
                ),
            }
        ),
    )

    with pytest.raises(
        WorkloadError,
        match="invalid node ID",
    ):
        load_workload(task_path)


@pytest.mark.parametrize("workspace", ["relative", "/app/../outside", ""])
def test_rejects_invalid_workspace(tmp_path, workspace):
    node = _environment("workspace", "Contains hello.md.")
    node["workspace"] = workspace
    document = _workload_document({"workspace": node})
    with pytest.raises(WorkloadError):
        load_workload(_write_workload(tmp_path, document))


@pytest.mark.parametrize("field", ["tools", "mcp"])
def test_rejects_task_owned_mcp(tmp_path, field):
    node = _environment("workspace", "Contains hello.md.")
    document = _workload_document({"workspace": node})
    if field == "tools":
        document["tools"] = ["read"]
    else:
        node["mcp"] = {"command": ["server"]}
    with pytest.raises(WorkloadError, match=f"unknown fields: {field}"):
        load_workload(_write_workload(tmp_path, document))


def test_rejects_previous_task_schema(tmp_path):
    document = _workload_document({"workspace": _environment("workspace", "Fixture.")})
    document["schema_version"] = 1
    with pytest.raises(WorkloadError, match="schema_version must be 2"):
        load_workload(_write_workload(tmp_path, document))


def test_rejects_instruction_path_escape(
    tmp_path: Path,
) -> None:
    document = _workload_document(
        {
            "workspace": _environment(
                "workspace",
                "Contains hello.md.",
            ),
        }
    )
    document["instruction"] = "../instruction.md"

    task_path = _write_workload(
        tmp_path,
        document,
    )

    with pytest.raises(
        WorkloadError,
        match="escapes the workload directory",
    ):
        load_workload(task_path)


def test_rejects_unknown_field(
    tmp_path: Path,
) -> None:
    document = _workload_document(
        {
            "workspace": _environment(
                "workspace",
                "Contains hello.md.",
            ),
        }
    )
    document["unexpected"] = True

    task_path = _write_workload(
        tmp_path,
        document,
    )

    with pytest.raises(
        WorkloadError,
        match="unknown fields: unexpected",
    ):
        load_workload(task_path)


def test_rejects_unknown_verifier_node(
    tmp_path: Path,
) -> None:
    document = _workload_document(
        {
            "workspace": _environment(
                "workspace",
                "Contains hello.md.",
            ),
        }
    )
    document["verifier"] = {"node": "other"}
    task_path = _write_workload(
        tmp_path,
        document,
    )

    with pytest.raises(
        WorkloadError,
        match="must reference a declared environment node",
    ):
        load_workload(task_path)


def test_rejects_missing_verifier_entry_point(
    tmp_path: Path,
) -> None:
    task_path = _write_workload(
        tmp_path,
        _workload_document(
            {
                "workspace": _environment(
                    "workspace",
                    "Contains hello.md.",
                ),
            }
        ),
    )
    (tmp_path / "tests/test.sh").unlink()

    with pytest.raises(
        WorkloadError,
        match="Verifier entry point does not exist",
    ):
        load_workload(task_path)
