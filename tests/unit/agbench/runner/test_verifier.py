"""Validate the shared-container Verifier lifecycle and reward protocol."""

import json
from pathlib import Path

import pytest

from agbench_runner.docker import (
    ContainerCommandResult,
    ContainerCommandTimeout,
    RunningContainer,
)
from agbench_runner.events import EventWriter
from agbench_runner.verifier import (
    CONTAINER_PERMISSION_COMMAND,
    CONTAINER_PREPARE_COMMAND,
    CONTAINER_VERIFIER_COMMAND,
    VerifierError,
    run_verifier,
)
from agbench_runner.workload import (
    BuildConfig,
    EnvironmentNode,
    VerifierConfig,
    Workload,
)


@pytest.fixture(autouse=True)
def _mock_artifact_collection(monkeypatch):
    monkeypatch.setattr("agbench_runner.verifier.collect_verifier_artifacts",
                        lambda *args: {"status": "complete"})


def _workload(root: Path) -> Workload:
    tests_path = root / "tests"
    tests_path.mkdir(parents=True)
    (tests_path / "test.sh").write_text(
        "#!/bin/sh\n",
        encoding="utf-8",
    )

    return Workload(
        id="test-workload",
        root=root,
        instruction_path=root / "instruction.md",
        environments=(
            EnvironmentNode(
                id="workspace",
                description="Test workspace.",
                build=BuildConfig(
                    context=root,
                    dockerfile=root / "Dockerfile",
                ),
                image="agbench/test:dev",
                network="none",
                workspace="/workspace",
            ),
        ),
        verifier=VerifierConfig(node="workspace"),
    )


def _container(node_id: str = "workspace") -> RunningContainer:
    return RunningContainer(
        node_id=node_id,
        name=f"agbench-attempt-{node_id}",
        container_id=f"container-{node_id}",
    )


def _events(path: Path) -> list[dict[str, object]]:
    return [
        json.loads(line)["event"]
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines()
    ]


def _install_successful_boundary(
    monkeypatch: pytest.MonkeyPatch,
    *,
    reward: str = "1\n",
    exit_code: int = 0,
) -> list[tuple[str, object]]:
    calls: list[tuple[str, object]] = []

    def execute(
        container: RunningContainer,
        command: tuple[str, ...],
        **kwargs: object,
    ) -> ContainerCommandResult:
        calls.append(("execute", command))

        if command == CONTAINER_PREPARE_COMMAND:
            return ContainerCommandResult(0, "", "")

        if command == CONTAINER_PERMISSION_COMMAND:
            assert kwargs["user"] == "root"
            return ContainerCommandResult(0, "", "")

        assert command == CONTAINER_VERIFIER_COMMAND
        assert kwargs["timeout"] == 60.0
        return ContainerCommandResult(
            exit_code,
            "verifier stdout\n",
            "verifier stderr\n",
        )

    def upload_directory(
        container: RunningContainer,
        source: Path,
        destination: str,
    ) -> None:
        calls.append(("upload-directory", destination))

    def upload_one_file(
        container: RunningContainer,
        source: Path,
        destination: str,
    ) -> None:
        calls.append(("upload-file", destination))
        assert source.read_text(encoding="utf-8") == "answer"

    def download_directory(
        container: RunningContainer,
        source: str,
        destination: Path,
    ) -> None:
        calls.append(("download-directory", source))

        if reward:
            (destination / "reward.txt").write_text(
                reward,
                encoding="utf-8",
            )

    monkeypatch.setattr(
        "agbench_runner.verifier.execute_container_command",
        execute,
    )
    monkeypatch.setattr(
        "agbench_runner.verifier.upload_directory_contents",
        upload_directory,
    )
    monkeypatch.setattr(
        "agbench_runner.verifier.upload_file",
        upload_one_file,
    )
    monkeypatch.setattr(
        "agbench_runner.verifier.download_directory_contents",
        download_directory,
    )
    return calls


def test_injects_private_payload_and_reads_reward(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _install_successful_boundary(monkeypatch)
    attempt_path = tmp_path / "attempt"
    attempt_path.mkdir()
    events_path = attempt_path / "events.jsonl"

    with EventWriter(
        attempt_id="attempt-01",
        output_path=events_path,
    ) as writer:
        result = run_verifier(
            workload=_workload(tmp_path / "workload"),
            containers=(_container(),),
            attempt_directory=attempt_path,
            final_text="answer",
            event_writer=writer,
        )

    assert result.reward == 1.0
    assert result.exit_code == 0
    assert result.final_response_path.read_text(
        encoding="utf-8"
    ) == "answer"
    assert result.stdout_path.read_text(
        encoding="utf-8"
    ) == "verifier stdout\n"
    assert result.stderr_path.read_text(
        encoding="utf-8"
    ) == "verifier stderr\n"
    assert calls == [
        ("execute", CONTAINER_PREPARE_COMMAND),
        ("upload-directory", "/tests"),
        (
            "upload-file",
            "/logs/agent/final-response.txt",
        ),
        ("execute", CONTAINER_PERMISSION_COMMAND),
        ("execute", CONTAINER_VERIFIER_COMMAND),
        ("download-directory", "/logs/verifier"),
    ]
    assert [
        event["type"]
        for event in _events(events_path)
    ] == [
        "runner.verifier_start",
        "runner.artifacts_collected",
        "runner.verifier_end",
    ]


def test_artifact_collection_failure_preserves_reward(tmp_path, monkeypatch):
    _install_successful_boundary(monkeypatch, reward="0\n")
    def fail(*args):
        raise OSError("artifact disk full")
    monkeypatch.setattr("agbench_runner.verifier.collect_verifier_artifacts", fail)
    attempt = tmp_path / "attempt"
    attempt.mkdir()
    with EventWriter(attempt_id="artifacts-error", output_path=attempt / "events.jsonl") as writer:
        result = run_verifier(_workload(tmp_path / "workload"), (_container(),), attempt, "answer", writer)
    assert result.reward == 0
    assert any(e["type"] == "runner.artifacts_collection_failed" for e in _events(attempt / "events.jsonl"))


@pytest.mark.parametrize("timed_out", [False, True])
def test_artifact_event_sink_failure_never_masks_primary_outcome(tmp_path, monkeypatch, timed_out):
    from agbench_runner import verifier as module
    _install_successful_boundary(monkeypatch)
    original_execute = module.execute_container_command
    def execute(container, command, **kwargs):
        if timed_out and command == CONTAINER_VERIFIER_COMMAND:
            raise ContainerCommandTimeout("primary timeout", stdout="partial", stderr="")
        return original_execute(container, command, **kwargs)
    monkeypatch.setattr(module, "execute_container_command", execute)
    attempt = tmp_path / "attempt"
    attempt.mkdir()
    with EventWriter(attempt_id="sink-error", output_path=attempt / "events.jsonl") as writer:
        original_record = writer.record
        def record(source, event):
            if event["type"].startswith("runner.artifacts_"):
                raise OSError("diagnostic event sink failed")
            return original_record(source, event)
        monkeypatch.setattr(writer, "record", record)
        if timed_out:
            with pytest.raises(VerifierError, match="Verifier execution timed out"):
                run_verifier(_workload(tmp_path / "workload"), (_container(),), attempt, "answer", writer)
        else:
            result = run_verifier(_workload(tmp_path / "workload"), (_container(),), attempt, "answer", writer)
            assert result.reward == 1


def test_accepts_zero_reward_with_nonzero_exit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_successful_boundary(
        monkeypatch,
        reward="0\n",
        exit_code=1,
    )
    attempt_path = tmp_path / "attempt"
    attempt_path.mkdir()

    with EventWriter(
        attempt_id="attempt-02",
        output_path=attempt_path / "events.jsonl",
    ) as writer:
        result = run_verifier(
            workload=_workload(tmp_path / "workload"),
            containers=(_container(),),
            attempt_directory=attempt_path,
            final_text="answer",
            event_writer=writer,
        )

    assert result.reward == 0.0
    assert result.exit_code == 1


@pytest.mark.parametrize(
    ("reward", "message"),
    [
        ("", "did not produce reward"),
        ("nan\n", "finite number between 0 and 1"),
    ],
)
def test_rejects_invalid_reward_protocol(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reward: str,
    message: str,
) -> None:
    _install_successful_boundary(
        monkeypatch,
        reward=reward,
    )
    attempt_path = tmp_path / "attempt"
    attempt_path.mkdir()
    events_path = attempt_path / "events.jsonl"

    with EventWriter(
        attempt_id="attempt-invalid",
        output_path=events_path,
    ) as writer:
        with pytest.raises(VerifierError, match=message):
            run_verifier(
                workload=_workload(
                    tmp_path / "workload"
                ),
                containers=(_container(),),
                attempt_directory=attempt_path,
                final_text="answer",
                event_writer=writer,
            )

    assert any(
        event.get("stage") == "verifier_protocol"
        for event in _events(events_path)
    )


def test_records_container_command_timeout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempt_path = tmp_path / "attempt"
    attempt_path.mkdir()
    events_path = attempt_path / "events.jsonl"
    execution_count = 0

    def execute(
        container: RunningContainer,
        command: tuple[str, ...],
        **kwargs: object,
    ) -> ContainerCommandResult:
        nonlocal execution_count
        execution_count += 1

        if execution_count <= 2:
            return ContainerCommandResult(0, "", "")

        raise ContainerCommandTimeout(
            "timeout",
            stdout="partial out",
            stderr="partial err",
        )

    monkeypatch.setattr(
        "agbench_runner.verifier.execute_container_command",
        execute,
    )
    monkeypatch.setattr(
        "agbench_runner.verifier.upload_directory_contents",
        lambda *args: None,
    )
    monkeypatch.setattr(
        "agbench_runner.verifier.upload_file",
        lambda *args: None,
    )

    with EventWriter(
        attempt_id="attempt-timeout",
        output_path=events_path,
    ) as writer:
        with pytest.raises(
            VerifierError,
            match="execution timed out",
        ):
            run_verifier(
                workload=_workload(
                    tmp_path / "workload"
                ),
                containers=(_container(),),
                attempt_directory=attempt_path,
                final_text="answer",
                event_writer=writer,
                timeout=0.05,
            )

    assert (
        attempt_path / "verifier/stdout.log"
    ).read_text(encoding="utf-8") == "partial out"
    assert (
        attempt_path / "verifier/stderr.log"
    ).read_text(encoding="utf-8") == "partial err"
    assert any(
        event.get("stage") == "verifier_timeout"
        for event in _events(events_path)
    )
    assert any(event["type"] == "runner.artifacts_collected" for event in _events(events_path))


def test_rejects_missing_target_container(
    tmp_path: Path,
) -> None:
    attempt_path = tmp_path / "attempt"
    attempt_path.mkdir()

    with EventWriter(
        attempt_id="attempt-missing-node",
        output_path=attempt_path / "events.jsonl",
    ) as writer:
        with pytest.raises(
            VerifierError,
            match="exactly one running container",
        ):
            run_verifier(
                workload=_workload(
                    tmp_path / "workload"
                ),
                containers=(_container("other"),),
                attempt_directory=attempt_path,
                final_text="answer",
                event_writer=writer,
            )
