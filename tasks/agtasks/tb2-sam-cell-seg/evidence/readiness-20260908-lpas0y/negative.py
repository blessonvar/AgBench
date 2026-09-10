"""在独立无 solution container 中确认原 SAM Verifier 拒绝缺失产物."""

import json

from validate import ROOT, TASK, run, save


validation = json.loads((ROOT / "validation.json").read_text())
container = "effbench-sam-ready-lpas0y-negative"
created = False
try:
    run("negative-start", ["docker", "run", "-d", "--name", container, "--cpus", "4", "--memory", "8g", "--memory-swap", "8g", "--network", "bridge", validation["image_id"]])
    created = True
    run("negative-inspect", ["docker", "inspect", container])
    run("negative-no-solution", ["docker", "exec", container, "bash", "-ec", "test ! -e /solution; test ! -e /app/convert_masks.py; test ! -e /app/test_output.csv; test ! -e /tests; mkdir -p /logs/verifier"])
    run("negative-copy-tests", ["docker", "cp", str(TASK / "tests"), f"{container}:/tests"])
    verifier = run("negative-verifier", ["docker", "exec", "-w", "/app", container, "bash", "/tests/test.sh"], 900)
    run("negative-reward", ["docker", "exec", container, "cat", "/logs/verifier/reward.txt"])
    reward = (ROOT / "negative-reward.stdout.log").read_text().strip()
    assert reward == "0", reward
    run("negative-export", ["docker", "cp", f"{container}:/logs/verifier", str(ROOT / "negative-verifier")])
    summary = json.loads((ROOT / "negative-verifier/ctrf.json").read_text())["results"]["summary"]
    assert summary["failed"] > 0 and summary["passed"] == 0
    save(ROOT / "negative.json", {"status": "expected_rejection", "kind": "missing_solution", "image_id": validation["image_id"], "container": container, "reward": 0, "tests": summary, "verifier_seconds": verifier["wall_seconds"], "fresh_container": True, "reference_executed": False, "scoring_changed": False})
finally:
    if created:
        run("negative-cleanup", ["docker", "rm", "-f", container])
