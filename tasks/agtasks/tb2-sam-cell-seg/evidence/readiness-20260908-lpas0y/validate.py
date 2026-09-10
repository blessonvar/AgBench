"""在独立 MSI staging 中验证 SAM snapshot,不自动部署或修改 task semantics."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import time


ROOT = Path(__file__).resolve().parent
TASK = ROOT / "stage/task"
TAG = "effbench/tb2-sam-cell-seg:readiness-20260908-lpas0y"
ACTIVE = "effbench/tb2-sam-cell-seg:dev"


def save(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def run(label: str, command: list[str], timeout: int = 120) -> dict:
    start = time.monotonic()
    with (ROOT / f"{label}.stdout.log").open("w") as stdout, (ROOT / f"{label}.stderr.log").open("w") as stderr:
        try:
            result = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=timeout)
            code = result.returncode
        except subprocess.TimeoutExpired:
            code = 124
    record = {"command": command, "exit_code": code, "wall_seconds": round(time.monotonic() - start, 3)}
    save(ROOT / f"{label}.json", record)
    print(json.dumps({"phase": label, **record}), flush=True)
    if code:
        raise RuntimeError(f"{label} failed: {code}")
    return record


def digest_tree(root: Path) -> tuple[str, dict[str, str]]:
    digest = hashlib.sha256()
    files = {}
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        data = path.read_bytes()
        files[relative] = hashlib.sha256(data).hexdigest()
        digest.update(relative.encode() + b"\0" + data + b"\0")
    return digest.hexdigest(), files


def main() -> None:
    source_hash, files = digest_tree(TASK)
    environment_hash, _ = digest_tree(TASK / "environment")
    save(ROOT / "source-hashes.json", {"tree_sha256": source_hash, "environment_sha256": environment_hash, "files": files})
    run("services-before", ["docker", "ps", "-a", "--no-trunc", "--format", "{{json .}}"])
    run("active-image-before", ["docker", "image", "inspect", ACTIVE])
    run("build", ["docker", "build", "--cpu-period", "100000", "--cpu-quota", "400000", "--memory", "8g", "--memory-swap", "8g", "--force-rm", "--label", f"effbench.environment_sha256={environment_hash}", "--label", f"effbench.task_snapshot_sha256={source_hash}", "-t", TAG, "-f", str(TASK / "environment/Dockerfile.effbench"), str(TASK / "environment")], 1800)
    run("candidate-image", ["docker", "image", "inspect", TAG])
    image = json.loads((ROOT / "candidate-image.stdout.log").read_text())[0]
    image_id = image["Id"]
    assert image["Config"]["Labels"]["effbench.environment_sha256"] == environment_hash
    rounds = []
    for number in range(1, 4):
        prefix = f"round-{number}"
        container = f"effbench-sam-ready-lpas0y-{number}"
        created = False
        record = {"round": number, "container": container, "image_id": image_id}
        try:
            run(f"{prefix}-start", ["docker", "run", "-d", "--name", container, "--cpus", "4", "--memory", "8g", "--memory-swap", "8g", "--network", "bridge", "-e", "OMP_NUM_THREADS=4", "-e", "MKL_NUM_THREADS=4", "-e", "OPENBLAS_NUM_THREADS=4", "-e", "NUMEXPR_NUM_THREADS=4", image_id])
            created = True
            run(f"{prefix}-inspect-before", ["docker", "inspect", container])
            run(f"{prefix}-private-absent", ["docker", "exec", container, "bash", "-ec", "test ! -e /tests; test ! -e /app/correct_output.csv; test ! -e /app/test_metadata.csv; test ! -e /app/test_img.png; test ! -e /app/convert_masks.py; sha256sum /app/demo_rgb.png /app/demo_metadata.csv /app/mobile_sam.pt; command -v python; command -v pip"])
            run(f"{prefix}-copy-reference", ["docker", "cp", str(TASK / "solution"), f"{container}:/solution"])
            run(f"{prefix}-copy-instruction", ["docker", "cp", str(TASK / "instruction.md"), f"{container}:/app/instruction.md"])
            run(f"{prefix}-reference-hash", ["docker", "exec", container, "sha256sum", "/solution/solve.sh", "/app/instruction.md"])
            reference_start = time.monotonic()
            reference = run(f"{prefix}-reference", ["docker", "exec", "-w", "/app", container, "bash", "/solution/solve.sh"], 1800)
            remaining = max(1, int(1800 - (time.monotonic() - reference_start)))
            demo = run(f"{prefix}-demo", ["docker", "exec", "-w", "/app", container, "python", "/app/convert_masks.py", "--weights_path", "/app/mobile_sam.pt", "--output_path", "/app/demo_output.csv", "--rgb_path", "/app/demo_rgb.png", "--csv_path", "/app/demo_metadata.csv"], remaining)
            run(f"{prefix}-private-still-absent", ["docker", "exec", container, "bash", "-ec", "test ! -e /tests; test ! -e /app/correct_output.csv; test ! -e /app/test_metadata.csv; test ! -e /app/test_img.png; sha256sum /solution/solve.sh /app/convert_masks.py /app/demo_output.csv /app/mobile_sam.pt; mkdir -p /logs/verifier"])
            run(f"{prefix}-copy-tests", ["docker", "cp", str(TASK / "tests"), f"{container}:/tests"])
            run(f"{prefix}-hidden-hashes", ["docker", "exec", container, "bash", "-ec", "sha256sum /tests/test.sh /tests/test_outputs.py /tests/correct_output.csv /tests/test_metadata.csv /tests/test_img.png"])
            verifier = run(f"{prefix}-verifier", ["docker", "exec", "-w", "/app", container, "bash", "/tests/test.sh"], 900)
            run(f"{prefix}-reward", ["docker", "exec", container, "cat", "/logs/verifier/reward.txt"])
            reward = (ROOT / f"{prefix}-reward.stdout.log").read_text().strip()
            assert reward == "1", f"{prefix} reward={reward}"
            run(f"{prefix}-resources", ["docker", "exec", container, "bash", "-ec", "cat /sys/fs/cgroup/memory.peak; cat /sys/fs/cgroup/memory.events; cat /sys/fs/cgroup/cpu.stat"])
            run(f"{prefix}-inspect-after", ["docker", "inspect", container])
            output = ROOT / prefix
            output.mkdir()
            run(f"{prefix}-export-verifier", ["docker", "cp", f"{container}:/logs/verifier", str(output / "verifier")])
            run(f"{prefix}-export-reference", ["docker", "cp", f"{container}:/app/convert_masks.py", str(output / "convert_masks.py")])
            run(f"{prefix}-export-demo", ["docker", "cp", f"{container}:/app/demo_output.csv", str(output / "demo_output.csv")])
            run(f"{prefix}-export-output", ["docker", "cp", f"{container}:/app/test_output.csv", str(output / "test_output.csv")])
            record.update(reward=int(reward), reference_seconds=reference["wall_seconds"], demo_seconds=demo["wall_seconds"], verifier_seconds=verifier["wall_seconds"], private_tests_absent_during_reference=True)
        finally:
            if created:
                run(f"{prefix}-cleanup", ["docker", "rm", "-f", container])
        rounds.append(record)
        save(ROOT / "rounds.json", rounds)
    run("services-after", ["docker", "ps", "-a", "--no-trunc", "--format", "{{json .}}"])
    run("active-image-after-validation", ["docker", "image", "inspect", ACTIVE])
    save(ROOT / "validation.json", {"status": "passed", "task_id": "sam-cell-seg", "instruction_revision": "sam-named-flags-v1", "source_tree_sha256": source_hash, "environment_sha256": environment_hash, "image_id": image_id, "candidate_tag": TAG, "resource_limits": {"cpus": 4, "memory_bytes": 8589934592, "swap_bytes": 0, "gpu": False, "network": "bridge", "reference_timeout_seconds": 1800, "verifier_timeout_seconds": 900}, "rounds": rounds, "oracle_validation_passes": len(rounds), "deployment": "not_yet_promoted", "agent_e2e": False})


if __name__ == "__main__":
    main()
