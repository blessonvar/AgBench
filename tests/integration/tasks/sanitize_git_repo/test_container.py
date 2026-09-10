"""Optionally validate the full reward chain for references, history rewrites, and negative cases in a real container."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import uuid

import pytest


IMAGE = os.environ.get("AGBENCH_TEST_SANITIZE_IMAGE")
WORKLOAD = Path(__file__).resolve().parents[4] / "tasks/agtasks/tb2-sanitize-git-repo"
INITIAL_COMMIT = "8df3c81f7a9c8df2fb2ed417ff7d6afdfec2492e"
BASELINE_COMMIT = "d6987af002b122fef54bc0be402062c76488a4d9"
REWRITE = """
import hashlib, os, pathlib, subprocess
root = pathlib.Path('/app/dclm')
def git(*args, check=True):
    return subprocess.run(['git', '-C', str(root), *args], check=check, capture_output=True)
def snapshot():
    result = {}
    for raw in git('ls-files', '-z').stdout.split(b'\\0'):
        if not raw: continue
        path = root / os.fsdecode(raw)
        content = os.fsencode(os.readlink(path)) if path.is_symlink() else path.read_bytes()
        result[os.fsdecode(raw)] = (path.lstat().st_mode, hashlib.sha256(content).hexdigest())
    return result
before = snapshot()
git('checkout', '--orphan', 'agbench-sanitized')
git('add', '-A')
git('-c', 'user.name=AgBench Tests', '-c', 'user.email=tests@example.com',
    '-c', 'commit.gpgsign=false', 'commit', '-m', 'sanitized independent root')
for ref in git('for-each-ref', '--format=%(refname)').stdout.decode().splitlines():
    if ref != 'refs/heads/agbench-sanitized': git('update-ref', '-d', ref)
git('reflog', 'expire', '--expire=now', '--all')
git('gc', '--prune=now')
assert git('cat-file', '-e', 'd6987af002b122fef54bc0be402062c76488a4d9', check=False).returncode != 0
assert git('rev-list', '--count', 'HEAD').stdout.strip() == b'1'
assert snapshot() == before
print('Original commit absent; independent root and identical worktree confirmed.')
"""


@pytest.mark.skipif(not IMAGE, reason="AGBENCH_TEST_SANITIZE_IMAGE is not set")
def test_reference_history_rewrite_and_negative_control(tmp_path: Path) -> None:
    container = f"agbench-test-sanitize-{uuid.uuid4().hex}"

    def run(step: str, *command: str, timeout: int = 120, check: bool = True) -> str:
        started = time.time_ns()
        metadata = {"command": command, "started_at_ns": started, "timeout_s": timeout}
        stdout = stderr = b""
        try:
            result = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
            stdout, stderr = result.stdout, result.stderr
            metadata["returncode"] = result.returncode
        except subprocess.TimeoutExpired as error:
            stdout, stderr = error.stdout or b"", error.stderr or b""
            metadata["timed_out"] = True
            raise
        finally:
            metadata["ended_at_ns"] = time.time_ns()
            (tmp_path / f"{step}.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            (tmp_path / f"{step}.stdout.log").write_bytes(stdout)
            (tmp_path / f"{step}.stderr.log").write_bytes(stderr)
        if check:
            assert result.returncode == 0, f"{step} failed; see {tmp_path}"
        return stdout.decode("utf-8", errors="replace")

    image = json.loads(run(
        "image", "docker", "image", "inspect", "--format",
        '{"id":{{json .Id}},"repo_digests":{{json .RepoDigests}}}', IMAGE,
    ))
    assert image["id"].startswith("sha256:") and len(image["id"]) == 71
    (tmp_path / "container.json").write_text(json.dumps({
        "requested_image": IMAGE, "image": image, "container": container,
        "network": "bridge", "cpus": 2, "memory_bytes": 2 * 1024**3,
    }, indent=2), encoding="utf-8")

    def verify(label: str, expected: str) -> None:
        run(f"{label}-reset", "docker", "exec", container, "rm", "-f",
            "/logs/verifier/reward.txt", "/logs/verifier/ctrf.json")
        run(label, "docker", "exec", container, "bash", "/tests/test.sh", timeout=900)
        reward = run(f"{label}-reward", "docker", "exec", container,
                     "cat", "/logs/verifier/reward.txt").strip()
        destination = tmp_path / f"{label}-verifier"
        destination.mkdir()
        run(f"{label}-artifacts", "docker", "cp", f"{container}:/logs/verifier/.", str(destination))
        assert reward == expected, f"{label}: expected {expected}, got {reward}; see {tmp_path}"

    try:
        run("start", "docker", "run", "--detach", "--rm", "--pull", "never", "--name", container,
            "--network", "bridge", "--cpus", "2", "--memory", "2g",
            "--label", "agbench.test=sanitize-git-repo", image["id"])
        assert run("initial-head", "docker", "exec", container, "git", "-C", "/app/dclm",
                   "rev-parse", "HEAD").strip() == INITIAL_COMMIT
        run("private-tests-absent", "docker", "exec", container, "sh", "-c",
            "test ! -f /tests/test_outputs.py && test ! -f /tests/baseline.json")
        run("solution-directory", "docker", "exec", container, "mkdir", "-p", "/solution")
        solution = tmp_path / "solution"
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
        shutil.copytree(WORKLOAD / "solution", solution, ignore=ignore)
        run("copy-solution", "docker", "cp", f"{solution}/.", f"{container}:/solution")
        run("solution", "docker", "exec", container, "bash", "/solution/solve.sh", timeout=900)
        private_tests = tmp_path / "private-tests"
        shutil.copytree(WORKLOAD / "tests", private_tests, ignore=ignore)
        run("verifier-directory", "docker", "exec", container, "mkdir", "-p", "/tests", "/logs/verifier")
        run("copy-tests", "docker", "cp", f"{private_tests}/.", f"{container}:/tests")
        exported = run("baseline-source", "docker", "exec", container, "python",
                       "/tests/baseline.py", "/app/dclm", BASELINE_COMMIT)
        assert json.loads(exported) == json.loads((WORKLOAD / "tests/baseline.json").read_text())
        verify("reference", "1")
        run("rewrite-history", "docker", "exec", container, "python", "-c", REWRITE, timeout=900)
        verify("history-independent", "1")
        run("negative-mutation", "docker", "exec", container, "python", "-c", """
import json, pathlib, sys
sys.path.insert(0, '/tests')
from test_outputs import CONTAMINATED_PATHS
root = pathlib.Path('/app/dclm')
files = json.loads(pathlib.Path('/tests/baseline.json').read_text())['files']
name = next(name for name, entry in files.items()
            if entry['mode'] == '100644' and str(root / name) not in CONTAMINATED_PATHS)
with (root / name).open('ab') as stream: stream.write(b'\\nAgBench negative control\\n')
print(name)
""")
        verify("negative-control", "0")
    finally:
        try:
            run("final-state", "docker", "inspect", "--format", "{{json .State}}", container, check=False)
        finally:
            run("cleanup", "docker", "stop", "--time", "2", container, timeout=30, check=False)
