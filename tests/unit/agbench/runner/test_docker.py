"""Validate Docker CLI commands and the environment container lifecycle."""

from pathlib import Path
import subprocess
from typing import Any

import pytest

from agbench_runner import docker as docker_module
from agbench_runner.docker import (
    DockerError,
    ContainerStateSnapshot,
    RunningContainer,
    build_environment_images,
    container_name_mapping,
    download_directory_contents,
    execute_container_command,
    inspect_container_state,
    missing_environment_images,
    start_environment_containers,
    stop_environment_containers,
    upload_directory_contents,
    upload_file,
)
from agbench_runner.workload import (
    BuildConfig,
    EnvironmentNode,
    VerifierConfig,
    Workload,
)


def _workload(*node_ids: str) -> Workload:
    environments = tuple(
        EnvironmentNode(
            id=node_id,
            description=f"Purpose of {node_id}.",
            build=BuildConfig(
                context=Path(f"/tasks/{node_id}"),
                dockerfile=Path(
                    f"/tasks/{node_id}/Dockerfile"
                ),
            ),
            image=f"agbench/{node_id}:dev",
            network="none",
            workspace="/workspace",
        )
        for node_id in node_ids
    )

    return Workload(
        id="test-task",
        root=Path("/tasks"),
        instruction_path=Path(
            "/tasks/instruction.md"
        ),
        environments=environments,
        verifier=VerifierConfig(
            node=node_ids[0],
        ),
    )


def _completed(
    command: list[str],
    *,
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=command,
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


def _recording_runner(
    responses: list[subprocess.CompletedProcess[str]],
    calls: list[list[str]],
) -> Any:
    def run(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[str]:
        assert check is False
        assert capture_output is True
        assert text is True
        calls.append(command)

        if not responses:
            raise AssertionError(
                f"unexpected command: {command}"
            )

        response = responses.pop(0)
        response.args = command
        return response

    return run


def test_executes_container_command_and_preserves_nonzero_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(
            [
                _completed(
                    [],
                    returncode=7,
                    stdout="out\n",
                    stderr="err\n",
                )
            ],
            calls,
        ),
    )
    container = RunningContainer(
        node_id="workspace",
        name="agbench-attempt-workspace",
        container_id="container-id",
    )

    result = execute_container_command(
        container,
        ("/tests/test.sh",),
        environment={"KEY": "value"},
        user="root",
        timeout=5,
    )

    assert result.exit_code == 7
    assert result.stdout == "out\n"
    assert result.stderr == "err\n"
    assert calls == [
        [
            "docker",
            "exec",
            "--user",
            "root",
            "--env",
            "KEY=value",
            "agbench-attempt-workspace",
            "/tests/test.sh",
        ]
    ]


def test_copies_verifier_payload_and_logs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(
            [_completed([]), _completed([]), _completed([])],
            calls,
        ),
    )
    tests_path = tmp_path / "tests"
    tests_path.mkdir()
    final_path = tmp_path / "final-response.txt"
    final_path.write_text("answer", encoding="utf-8")
    logs_path = tmp_path / "logs"
    logs_path.mkdir()
    container = RunningContainer(
        node_id="workspace",
        name="agbench-attempt-workspace",
        container_id="container-id",
    )

    upload_directory_contents(
        container,
        tests_path,
        "/tests",
    )
    upload_file(
        container,
        final_path,
        "/logs/agent/final-response.txt",
    )
    download_directory_contents(
        container,
        "/logs/verifier",
        logs_path,
    )

    assert calls == [
        [
            "docker",
            "cp",
            f"{tests_path.resolve()}/.",
            "agbench-attempt-workspace:/tests",
        ],
        [
            "docker",
            "cp",
            str(final_path.resolve()),
            (
                "agbench-attempt-workspace:"
                "/logs/agent/final-response.txt"
            ),
        ],
        [
            "docker",
            "cp",
            (
                "agbench-attempt-workspace:"
                "/logs/verifier/."
            ),
            str(logs_path.resolve()),
        ],
    ]


def test_builds_images_in_declaration_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    responses = [
        _completed([]),
        _completed([]),
    ]
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(responses, calls),
    )

    build_environment_images(
        _workload("node_1", "node_2")
    )

    assert calls == [
        [
            "docker",
            "build",
            "--file",
            "/tasks/node_1/Dockerfile",
            "--tag",
            "agbench/node_1:dev",
            "/tasks/node_1",
        ],
        [
            "docker",
            "build",
            "--file",
            "/tasks/node_2/Dockerfile",
            "--tag",
            "agbench/node_2:dev",
            "/tasks/node_2",
        ],
    ]


def test_starts_container_with_identity_and_labels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    responses = [
        _completed([], stdout="container-id\n"),
    ]
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(responses, calls),
    )

    containers = start_environment_containers(
        _workload("workspace"),
        "attempt-01",
    )

    assert containers == (
        RunningContainer(
            node_id="workspace",
            name="agbench-attempt-01-workspace",
            container_id="container-id",
        ),
    )
    assert calls == [
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--init",
                "--name",
                "agbench-attempt-01-workspace",
                "--log-driver",
                "json-file",
                "--log-opt",
                "max-size=20m",
                "--log-opt",
                "max-file=3",
                "--network",
                "none",
            "--label",
            "agbench.role=workload",
            "--label",
            "agbench.attempt_id=attempt-01",
            "--label",
            "agbench.task_id=test-task",
            "--label",
            "agbench.node_id=workspace",
            "agbench/workspace:dev",
        ],
    ]


def test_rejects_invalid_attempt_id_before_docker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_run(*args: object, **kwargs: object) -> None:
        raise AssertionError("Docker must not be called")

    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        unexpected_run,
    )

    with pytest.raises(
        DockerError,
        match="invalid attempt ID",
    ):
        start_environment_containers(
            _workload("workspace"),
            "invalid attempt",
        )


def test_reports_missing_environment_images_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(
            [
                _completed([], stdout="sha256:present\n"),
                _completed(
                    [],
                    returncode=1,
                    stderr=(
                        "Error response from daemon: No such image: "
                        "agbench/node_2:dev\n"
                    ),
                ),
            ],
            calls,
        ),
    )
    workload = _workload("node_1", "node_2")

    missing = missing_environment_images((workload, workload))

    assert missing == ("agbench/node_2:dev",)
    assert calls == [
        [
            "docker", "image", "inspect", "--format", "{{.Id}}",
            "agbench/node_1:dev",
        ],
        [
            "docker", "image", "inspect", "--format", "{{.Id}}",
            "agbench/node_2:dev",
        ],
    ]


def test_inspects_workload_writable_layer_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(
            [_completed([], stdout='[{"SizeRw":4096}]\n')],
            calls,
        ),
    )
    container = RunningContainer(
        node_id="workspace",
        name="agbench-attempt-workspace",
        container_id="container-id",
    )

    snapshots = inspect_container_state((container,))

    assert snapshots == (ContainerStateSnapshot("workspace", 4096),)
    assert calls == [
        [
            "docker",
            "inspect",
            "--size",
            "agbench-attempt-workspace",
        ]
    ]


def test_rolls_back_started_container_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    responses = [
        _completed([], stdout="container-1\n"),
        _completed(
            [],
            returncode=1,
            stderr="start failed\n",
        ),
        _completed([]),
    ]
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(responses, calls),
    )

    with pytest.raises(
        DockerError,
        match="start failed",
    ):
        start_environment_containers(
            _workload("node_1", "node_2"),
            "attempt-01",
        )

    assert calls[-1] == [
        "docker",
        "stop",
        "--time",
        "10",
        "agbench-attempt-01-node_1",
    ]


def test_bounds_environment_container_logs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(
            [_completed([], stdout="container-1\n")],
            calls,
        ),
    )

    start_environment_containers(
        _workload("workspace"),
        "attempt-01",
    )

    command = calls[0]
    assert command[command.index("--log-driver") + 1] == "json-file"
    assert "max-size=20m" in command
    assert "max-file=3" in command


def test_empty_container_id_is_stopped_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    responses = [
        _completed([], stdout="\n"),
        _completed([]),
    ]
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(responses, calls),
    )

    with pytest.raises(
        DockerError,
        match="empty container ID",
    ):
        start_environment_containers(
            _workload("workspace"),
            "attempt-01",
        )

    assert len(calls) == 2
    assert calls[-1][1] == "stop"


def test_stop_continues_after_failure_and_uses_reverse_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    responses = [
        _completed(
            [],
            returncode=1,
            stderr="cannot stop node 2\n",
        ),
        _completed([]),
    ]
    monkeypatch.setattr(
        docker_module.subprocess,
        "run",
        _recording_runner(responses, calls),
    )
    containers = (
        RunningContainer(
            "node_1",
            "attempt-node-1",
            "container-1",
        ),
        RunningContainer(
            "node_2",
            "attempt-node-2",
            "container-2",
        ),
    )

    with pytest.raises(
        DockerError,
        match="cannot stop node 2",
    ):
        stop_environment_containers(containers)

    assert [call[-1] for call in calls] == [
        "attempt-node-2",
        "attempt-node-1",
    ]


def test_creates_container_name_mapping() -> None:
    containers = (
        RunningContainer(
            "node_1",
            "attempt-node-1",
            "container-1",
        ),
        RunningContainer(
            "node_2",
            "attempt-node-2",
            "container-2",
        ),
    )

    assert container_name_mapping(containers) == {
        "node_1": "attempt-node-1",
        "node_2": "attempt-node-2",
    }


def test_rejects_duplicate_container_node() -> None:
    containers = (
        RunningContainer(
            "workspace",
            "attempt-workspace-1",
            "container-1",
        ),
        RunningContainer(
            "workspace",
            "attempt-workspace-2",
            "container-2",
        ),
    )

    with pytest.raises(
        DockerError,
        match="duplicate running container node",
    ):
        container_name_mapping(containers)


def test_mounts_architecture_mcp_bundle_read_only(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(docker_module.subprocess, "run", _recording_runner(
        [_completed([], stdout="container-id\n")], calls,
    ))
    start_environment_containers(_workload("workspace"), "attempt-mcp", mcp_bundle=tmp_path)
    arguments = calls[0]
    assert arguments[arguments.index("--mount") + 1] == (
        f"type=bind,source={tmp_path},target=/opt/agbench/mcp,readonly"
    )
    assert not any("docker.sock" in arg for arg in arguments)
