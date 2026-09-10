"""Validate the shared Verifier boundary in a real Docker container."""

import os
from pathlib import Path
import subprocess
import uuid

import pytest

from agbench_runner.docker import RunningContainer
from agbench_runner.events import EventWriter
from agbench_runner.verifier import run_verifier
from agbench_runner.workload import (
    BuildConfig,
    EnvironmentNode,
    VerifierConfig,
    Workload,
)


IMAGE = os.environ.get(
    "AGBENCH_TEST_VERIFIER_IMAGE"
)


@pytest.mark.skipif(
    not IMAGE,
    reason="AGBENCH_TEST_VERIFIER_IMAGE is not set",
)
def test_runs_private_tests_in_existing_container(
    tmp_path: Path,
) -> None:
    workload_root = tmp_path / "workload"
    tests_path = workload_root / "tests"
    tests_path.mkdir(parents=True)
    test_script = tests_path / "test.sh"
    test_script.write_text(
        "#!/bin/sh\n"
        "set -u\n"
        "test \"$(cat /logs/agent/final-response.txt)\" "
        "= expected\n"
        "mkdir -p /logs/artifacts\n"
        "printf 'delivered' > /logs/artifacts/output.txt\n"
        "printf '1\\n' > /logs/verifier/reward.txt\n",
        encoding="utf-8",
    )
    container_name = (
        "agbench-verifier-test-"
        f"{uuid.uuid4().hex[:12]}"
    )
    started = subprocess.run(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--name",
            container_name,
            str(IMAGE),
            "sleep",
            "infinity",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    container = RunningContainer(
        node_id="workspace",
        name=container_name,
        container_id=started.stdout.strip(),
    )
    workload = Workload(
        id="shared-verifier-test",
        root=workload_root,
        instruction_path=workload_root / "instruction.md",
        environments=(
            EnvironmentNode(
                id="workspace",
                description="Verifier fixture.",
                build=BuildConfig(
                    context=workload_root,
                    dockerfile=workload_root / "Dockerfile",
                ),
                image=str(IMAGE),
                network="none",
                workspace="/workspace",
            ),
        ),
        verifier=VerifierConfig(node="workspace"),
    )
    attempt_path = tmp_path / "attempt"
    attempt_path.mkdir()

    try:
        with EventWriter(
            attempt_id="shared-verifier-test",
            output_path=attempt_path / "events.jsonl",
        ) as writer:
            result = run_verifier(
                workload=workload,
                containers=(container,),
                attempt_directory=attempt_path,
                final_text="expected",
                event_writer=writer,
            )

        assert result.reward == 1.0
        assert result.exit_code == 0
        assert (attempt_path / "artifacts/output.txt").read_text() == "delivered"
        assert (attempt_path / "artifacts-manifest.json").exists()
    finally:
        subprocess.run(
            ["docker", "stop", container_name],
            check=False,
            capture_output=True,
            text=True,
        )
