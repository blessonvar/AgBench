"""Validate the real ASR CLI when enabled, without building images or invoking an LLM or task Verifier."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import uuid

import pytest

IMAGE = os.environ.get("EFFBENCH_TEST_GAIA_ASR_IMAGE")
pytestmark = pytest.mark.skipif(not IMAGE, reason="set EFFBENCH_TEST_GAIA_ASR_IMAGE for real offline ASR")
AUDIO = "/app/files/1f975693-876d-457b-a649-393859e79bf3.mp3"


def command(args, output, timeout=600):
    started = time.monotonic()
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        for name, value in (("stdout", exc.stdout), ("stderr", exc.stderr)):
            if isinstance(value, bytes):
                value = value.decode(errors="replace")
            (output / f"{name}.log").write_text(value or "")
        (output / "command.json").write_text(json.dumps({"args": args, "status": "timeout", "timeout_s": timeout,
                                                        "wall_s": time.monotonic() - started}, indent=2))
        raise
    (output / "stdout.log").write_text(result.stdout)
    (output / "stderr.log").write_text(result.stderr)
    (output / "command.json").write_text(json.dumps({"args": args, "exit_code": result.returncode,
                                                    "wall_s": time.monotonic() - started}, indent=2))
    return result


def test_three_fresh_offline_cli_runs(tmp_path):
    assert shutil.which("docker"), "Docker CLI is required for the explicitly enabled test"
    root = Path(os.environ["EFFBENCH_TEST_GAIA_ASR_EVIDENCE_DIR"]) if os.environ.get("EFFBENCH_TEST_GAIA_ASR_EVIDENCE_DIR") else tmp_path / "evidence"
    root.mkdir(parents=True, exist_ok=False)
    image = json.loads(subprocess.check_output(["docker", "image", "inspect", IMAGE], text=True))[0]
    image_id = image["Id"]
    summary = {"kind": "asr_tool_smoke_only", "oracle_validation": "not_performed", "image": IMAGE,
               "image_id": image_id, "rounds": [], "all_passed": False}
    (root / "image.json").write_text(json.dumps({"id": image_id, "repo_digests": image.get("RepoDigests"),
                                               "size_bytes": image["Size"], "architecture": image["Architecture"]}, indent=2))
    try:
        for number in range(1, 4):
            output = root / str(number)
            output.mkdir()
            identifier = uuid.uuid4().hex
            name = f"effbench-asr-validation-{identifier[:12]}"
            row = {"round": number, "container": name, "passed": False, "cleanup": "not_started"}
            summary["rounds"].append(row)
            try:
                subprocess.run(["docker", "run", "--detach", "--rm", "--pull", "never", "--name", name,
                                "--label", f"effbench.validation_id={identifier}", "--network", "none", "--cpus", "2",
                                "--memory", "2g", "--memory-swap", "2g", image_id], capture_output=True, text=True, check=True, timeout=120)
                container = json.loads(subprocess.check_output(["docker", "inspect", name], text=True))[0]
                config = {k: container["HostConfig"][k] for k in ("NetworkMode", "NanoCpus", "Memory", "MemorySwap")}
                (output / "container.json").write_text(json.dumps(config, indent=2))
                assert config["NetworkMode"] == "none" and config["NanoCpus"] == 2_000_000_000
                assert config["Memory"] == 2 * 1024 ** 3
                assert config["MemorySwap"] == config["Memory"]
                if number == 1:
                    for filename in ("build-check.json", "model-download.json", "installed-packages.txt"):
                        value = subprocess.check_output(["docker", "exec", name, "cat", f"/opt/effbench/asr/{filename}"], text=True)
                        (root / filename).write_text(value)
                before = subprocess.check_output(["docker", "exec", name, "sh", "-c",
                    "test ! -e /app/answer.txt && test ! -e /app/transcript.json && cat /sys/fs/cgroup/memory.events"], text=True)
                (output / "memory-before.txt").write_text(before)
                result = command(["docker", "exec", name, "effbench-asr", AUDIO], output)
                after = subprocess.check_output(["docker", "exec", name, "cat", "/sys/fs/cgroup/memory.events"], text=True)
                (output / "memory-after.txt").write_text(after)
                assert result.returncode == 0, result.stderr
                payload = json.loads(result.stdout)
                (output / "transcription.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2))
                assert payload["text"].strip() and payload["segments"]
                assert payload["model"]["model_options"]["cpu_threads"] == 2
                assert payload["model"]["model_options"]["num_workers"] == 1
                assert payload["model"]["model_options"]["device"] == "cpu"
                assert payload["model"]["model_options"]["local_files_only"] is True
                assert payload["model"]["environment"]["HF_HUB_OFFLINE"] == "1"
                assert payload["max_rss_kib"] > 0 and payload["elapsed_s"] > 0
                assert payload["input"]["sha256"] == "200f767e732b49efef5c05d128903ee4d2c34e66fdce7f5593ac123b2e637673"
                subprocess.run(["docker", "exec", name, "test", "!", "-e", "/app/answer.txt"], check=True)
                row.update(passed=True, elapsed_s=payload["elapsed_s"], max_rss_kib=payload["max_rss_kib"],
                           transcript_sha256=hashlib.sha256(payload["text"].encode()).hexdigest())
            finally:
                inspection = subprocess.run(["docker", "inspect", name], capture_output=True, text=True, timeout=30)
                if inspection.returncode == 0:
                    owned = json.loads(inspection.stdout)[0]
                    assert owned["Config"]["Labels"].get("effbench.validation_id") == identifier, "refuse to stop an unrelated container"
                    stopped = subprocess.run(["docker", "stop", "--time", "10", owned["Id"]], capture_output=True, text=True, timeout=30)
                    row["cleanup"] = "stopped" if stopped.returncode == 0 else "stop_failed"
                    (output / "cleanup.json").write_text(json.dumps({"exit_code": stopped.returncode, "stderr": stopped.stderr}))
                else:
                    row["cleanup"] = "not_present"
                    (output / "cleanup.json").write_text(json.dumps({"status": "not_present", "stderr": inspection.stderr}))
            assert row["cleanup"] == "stopped"
        summary["all_passed"] = True
    finally:
        (root / "summary.json").write_text(json.dumps(summary, indent=2))
