"""验证 Raman pinned dependencies 和 offline reference path,不调用 Agent 或修改评分."""

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import uuid


REVISION = "raman-offline-numpy-scipy-v1"
IMAGE_TAG = "effbench/tb2-raman-fitting:offline-numpy-scipy-v1"
PACKAGES = {"numpy": "2.3.1", "scipy": "1.16.0"}


def utc():
    return datetime.now(UTC).isoformat()


def write(path, document):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(document, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def hashes(source):
    """固定输入和原始输出的内容,拒绝 symlink,忽略 Python generated caches."""
    result = {}
    for path in sorted(source.rglob("*")):
        if "__pycache__" in path.parts:
            continue
        if path.is_symlink():
            raise ValueError(f"symlink in evidence: {path}")
        if path.is_file():
            result[path.relative_to(source).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


class Validation:
    """所有命令限定为新输出目录与按 label 确认的本轮 containers."""

    def __init__(self, source, output, image_id):
        self.source = source
        self.output = output
        self.image_id = image_id
        self.token = uuid.uuid4().hex[:10]

    def call(self, args, directory, name, timeout=120, check=True):
        started = utc()
        before = time.monotonic()
        print(json.dumps({"step": str(directory.relative_to(self.output)) + "/" + name,
                          "started_at": started}), flush=True)
        expired = False
        try:
            completed = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=self.output)
            stdout, stderr = completed.stdout, completed.stderr
        except subprocess.TimeoutExpired as error:
            expired = True
            stdout, stderr = error.stdout or b"", error.stderr or b""
            completed = subprocess.CompletedProcess(args, 124)
        for suffix, value in [("stdout.txt", stdout), ("stderr.txt", stderr)]:
            if isinstance(value, bytes):
                value = value.decode("utf-8", errors="replace")
            with (directory / f"{name}.{suffix}").open("x", encoding="utf-8") as stream:
                stream.write(value)
        write(directory / f"{name}.json", {"argv": args, "started_at": started, "finished_at": utc(),
              "exit_code": completed.returncode, "elapsed_seconds": time.monotonic() - before,
              "timeout_seconds": timeout, "timed_out": expired, "cwd": str(self.output)})
        if expired:
            raise RuntimeError(f"{name} timed out after {timeout}s")
        if check:
            completed.check_returncode()
        return completed

    def inspect(self, cid, directory, name):
        fmt = ('{"id":{{json .Id}},"image":{{json .Image}},"labels":{{json .Config.Labels}},'
               '"state":{{json .State}},"network_mode":{{json .HostConfig.NetworkMode}},'
               '"networks":{{json .NetworkSettings.Networks}}}')
        result = self.call(["docker", "inspect", "--format", fmt, cid], directory, name)
        return json.loads(result.stdout)

    def offline(self, state):
        if state["image"] != self.image_id or state["network_mode"] != "none" or set(state["networks"]) != {"none"}:
            raise RuntimeError("container must use approved image and network none")

    def packages(self, cid, directory):
        versions = self.call(["docker", "exec", cid, "python", "-c",
                             "import json,numpy,scipy; print(json.dumps({'numpy':numpy.__version__,'scipy':scipy.__version__}))"],
                             directory, "installed-package-versions")
        actual = json.loads(versions.stdout)
        if actual != PACKAGES:
            raise RuntimeError(f"unexpected installed package versions: {actual}")
        self.call(["docker", "cp", f"{cid}:/opt/effbench/raman-packages.json",
                   str(directory / "raman-packages.json")], directory, "export-install-report")
        report_path = directory / "raman-packages.json"
        report = json.loads(report_path.read_text())
        wheels = {}
        for item in report["install"]:
            name = item["metadata"]["name"].lower()
            if name not in PACKAGES:
                continue
            info = item["download_info"]
            digest = info["archive_info"]["hashes"]["sha256"]
            if item["metadata"]["version"] != PACKAGES[name] or not re.fullmatch("[0-9a-f]{64}", digest):
                raise RuntimeError("invalid pinned package build report")
            wheels[name] = {"version": item["metadata"]["version"], "url": info["url"], "sha256": digest}
        if set(wheels) != set(PACKAGES):
            raise RuntimeError("package installation report must include both pinned wheels")
        return {"versions": actual, "wheels": wheels,
                "installation_report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest()}

    def verify(self, cid, directory, expected):
        phase = directory / "verifier"
        phase.mkdir()
        execution = self.call(["docker", "exec", cid, "bash", "/tests/test.sh"], phase, "execute", 900, False)
        reward = self.call(["docker", "exec", cid, "cat", "/logs/verifier/reward.txt"], phase, "reward", check=False)
        actual = float(reward.stdout.strip()) if reward.returncode == 0 else None
        copied = self.call(["docker", "cp", f"{cid}:/logs/verifier", str(phase / "verifier")],
                           phase, "export-verifier", check=False)
        result = {"exit_code": execution.returncode, "reward": actual, "expected_reward": expected,
                  "passed": execution.returncode == 0 and actual == expected and copied.returncode == 0,
                  "kind": "correctness", "evidence_directory": "verifier", "logs_sha256": hashes(phase)}
        write(phase / "result.json", result)
        return result

    def run_case(self, name, reference):
        directory = self.output / name
        directory.mkdir()
        cname = f"effbench-raman-offline-{self.token}-{name}"
        cid = None
        result = {"case": name, "container": cname, "uses_agent_or_llm": False,
                  "started_at": utc(), "reference_network": "none", "verifier_network": "none"}
        try:
            created = self.call(["docker", "run", "--detach", "--name", cname,
                                 "--label", f"effbench.validation={self.token}",
                                 "--label", f"effbench.validation_revision={REVISION}",
                                 "--cpus", "2", "--memory", "4g", "--memory-swap", "4g", "--network", "none",
                                 "--log-driver", "json-file", "--log-opt", "max-size=10m", "--log-opt", "max-file=2",
                                 self.image_id], directory, "start")
            cid = created.stdout.strip()
            if not re.fullmatch("[0-9a-f]{64}", cid):
                raise RuntimeError("invalid created container ID")
            result["container_id"] = cid
            self.call(["docker", "exec", cid, "sh", "-c",
                       'for i in $(seq 1 60); do test "$(cat /proc/1/comm)" = sleep && exit 0; sleep 0.5; done; exit 1'],
                      directory, "entrypoint-ready", 40)
            self.call(["docker", "exec", "--user", "root", cid, "sh", "-c",
                       "if test -e /tests; then rmdir /tests; fi; test ! -e /tests && test ! -e /solution"],
                      directory, "private-absent-before-reference")
            result["private_tests_absent_before_reference"] = True
            result["reference_absent_in_image"] = True
            state = self.inspect(cid, directory, "before-reference-inspect")
            self.offline(state)
            result["reference_networks"] = list(state["networks"])
            actual_hash = self.call(["docker", "exec", cid, "sha256sum", "/app/graphene.dat"],
                                    directory, "input-hash").stdout.split()[0]
            expected_hash = hashlib.sha256((self.source / "environment/task-deps/graphene.dat").read_bytes()).hexdigest()
            if actual_hash != expected_hash:
                raise RuntimeError("image input does not match staged source")
            result["input_sha256"] = actual_hash
            result["packages"] = self.packages(cid, directory)
            if reference:
                self.call(["docker", "cp", str(self.source / "solution"), f"{cid}:/solution"], directory, "copy-reference")
                self.call(["docker", "exec", "--user", "root", cid, "chmod", "-R", "a+rX", "/solution"],
                          directory, "reference-permissions")
                self.call(["docker", "exec", cid, "bash", "/solution/solve.sh"], directory, "reference", 900)
                self.call(["docker", "exec", cid, "test", "!", "-e", "/tests"], directory, "private-absent-after-reference")
                result["private_tests_absent_after_reference"] = True
                self.call(["docker", "exec", cid, "python", "-m", "pip", "freeze"], directory, "reference-packages")
                self.call(["docker", "cp", f"{cid}:/app/results.json", str(directory / "reference-results.json")],
                          directory, "export-reference-output")
            self.call(["docker", "cp", str(self.source / "tests"), f"{cid}:/tests"], directory, "late-inject-tests")
            self.call(["docker", "exec", "--user", "root", cid, "sh", "-c",
                       "mkdir -p /logs/agent /logs/verifier /logs/artifacts && chmod -R a+rX /tests && chmod a+x /tests/test.sh && chmod a+rwx /logs/agent /logs/verifier /logs/artifacts"],
                      directory, "verifier-permissions")
            state = self.inspect(cid, directory, "before-verifier-inspect")
            self.offline(state)
            result["verifier_networks"] = list(state["networks"])
            result["verification"] = self.verify(cid, directory, 1.0 if reference else 0.0)
            result["passed"] = result["verification"]["passed"]
        except Exception as error:
            result.update(passed=False, error=f"{type(error).__name__}: {error}")
        finally:
            if cid:
                state = self.inspect(cid, directory, "cleanup-inspect")
                if state["id"] != cid or state["image"] != self.image_id or state["labels"].get("effbench.validation") != self.token:
                    raise RuntimeError("refusing cleanup of unowned container")
                result["oom_killed"] = state["state"]["OOMKilled"]
                self.call(["docker", "rm", "--force", cid], directory, "cleanup")
                absent = self.call(["docker", "inspect", "--format", "{{.Id}}", cid], directory, "cleanup-confirm", check=False)
                result["cleaned_up"] = absent.returncode != 0
            result["finished_at"] = utc()
            result["passed"] = bool(result.get("passed") and result.get("cleaned_up") and not result.get("oom_killed"))
            write(directory / "result.json", result)
        print(json.dumps({"case": name, "passed": result["passed"], "reward": result.get("verification", {}).get("reward"),
                          "error": result.get("error")}, ensure_ascii=False), flush=True)
        return result


def main():
    """仅运行明确 image ID 和完整 source hashes 匹配的六个 fresh cases,拒绝覆盖结果."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image-id", required=True)
    args = parser.parse_args()
    source, output = args.source.resolve(strict=True), args.output.resolve()
    if not source.is_dir() or source.is_relative_to(output) or output.is_relative_to(source):
        raise ValueError("source/output must be separate, non-nested paths")
    if not re.fullmatch("sha256:[0-9a-f]{64}", args.image_id):
        raise ValueError("explicit approved image ID required")
    approved = json.loads(args.source_manifest.read_text())
    before = hashes(source)
    if approved["revision"] != REVISION or approved["source_sha256"] != before:
        raise ValueError("source differs from approved staging manifest")
    output.mkdir(parents=True, exist_ok=False)
    runner = Validation(source, output, args.image_id)
    started = utc()
    image = runner.call(["docker", "image", "inspect", IMAGE_TAG, "--format", "{{.Id}}"], output, "image").stdout.strip()
    if image != args.image_id:
        raise RuntimeError("image tag differs from approved image ID")
    write(output / "source-hashes.json", before)
    cases = []
    for index in range(1, 4):
        cases.append(runner.run_case(f"baseline-{index}", False))
        cases.append(runner.run_case(f"round-{index}", True))
    references = [case for case in cases if case["case"].startswith("round-")]
    baselines = [case for case in cases if case["case"].startswith("baseline-")]
    result = {"task_id": "raman-fitting", "host": "msi", "revision": REVISION,
              "started_at": started, "finished_at": utc(), "image_id": args.image_id, "image_tag": IMAGE_TAG,
              "source_sha256": before, "source_unchanged": before == hashes(source), "validation_label": runner.token,
              "reference_validation_kind": "solution_path", "reference_network": "none", "verifier_network": "none",
              "score_semantics": "upstream_assertions_unchanged", "cases": cases,
              "reference_rewards": [case.get("verification", {}).get("reward") for case in references],
              "baseline_rewards": [case.get("verification", {}).get("reward") for case in baselines],
              "oracle_validation_passes": sum(case["passed"] for case in references),
              "uses_agent_or_llm": False, "raw_evidence_directory": "."}
    result["passed"] = all(case["passed"] for case in cases) and result["source_unchanged"]
    result["log_sha256"] = hashes(output)
    write(output / "task-result.json", result)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
