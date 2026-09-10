"""只部署已完成三轮验证的 SAM candidate,保留原 task 和 image 备份."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parent
TARGET = Path("/home/yzh/code/effbench/workloads/terminal-bench-2/sam-cell-seg")
SOURCE = ROOT / "deployment-task"
ACTIVE = "effbench/tb2-sam-cell-seg:dev"
BACKUP_TAG = "effbench/tb2-sam-cell-seg:before-readiness-20260908-lpas0y"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image_id(tag: str) -> str:
    return subprocess.check_output(["docker", "image", "inspect", tag, "--format", "{{.Id}}"], text=True).strip()


def main() -> None:
    validation = json.loads((ROOT / "validation.json").read_text())
    assert validation["status"] == "passed" and validation["oracle_validation_passes"] == 3
    assert len(validation["rounds"]) == 3
    assert all(row["reward"] == 1 and row["private_tests_absent_during_reference"] for row in validation["rounds"])
    manifest = json.loads((SOURCE / "import-manifest.json").read_text())
    assert manifest["status"] == "ready" and manifest["oracle_validation_passes"] == 3
    for name, digest in manifest["generated_files"].items():
        assert sha(SOURCE / name) == digest, name
    expected = json.loads((ROOT / "source-hashes.json").read_text())["files"]
    for name, digest in expected.items():
        if name in {"README.md", "import-manifest.json"} or "__pycache__" in Path(name).parts:
            continue
        assert sha(SOURCE / name) == digest, name
    allowed_updates = {"README.md", "import-manifest.json", "instruction.md", "instruction.upstream.md"}
    for path in SOURCE.rglob("*"):
        if not path.is_file():
            continue
        name = path.relative_to(SOURCE).as_posix()
        current = TARGET / name
        if current.exists() and name not in allowed_updates and not name.startswith("evidence/"):
            assert sha(current) == sha(path), f"unexpected remote difference: {name}"
    assert sha(TARGET / "instruction.md") in {sha(SOURCE / "instruction.md"), sha(SOURCE / "instruction.upstream.md")}
    if (TARGET / "instruction.upstream.md").exists():
        assert sha(TARGET / "instruction.upstream.md") == sha(SOURCE / "instruction.upstream.md")
    before = json.loads((ROOT / "active-image-before.stdout.log").read_text())[0]["Id"]
    assert image_id(ACTIVE) == before
    assert image_id(validation["candidate_tag"]) == validation["image_id"]
    assert subprocess.run(["docker", "image", "inspect", BACKUP_TAG], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0
    backup = ROOT / "deployment-backup-task"
    assert not backup.exists()
    shutil.copytree(TARGET, backup)
    subprocess.run(["docker", "tag", before, BACKUP_TAG], check=True)
    assert image_id(BACKUP_TAG) == before
    subprocess.run(["docker", "tag", validation["image_id"], ACTIVE], check=True)
    changed = []
    paths = sorted(path for path in SOURCE.rglob("*") if path.is_file())
    paths.sort(key=lambda path: path.relative_to(SOURCE).as_posix() == "import-manifest.json")
    for path in paths:
        name = path.relative_to(SOURCE).as_posix()
        target = TARGET / name
        if not target.exists() or sha(target) != sha(path):
            changed.append(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        assert sha(target) == sha(path), name
    assert image_id(ACTIVE) == validation["image_id"]
    record = {"status": "deployed", "timestamp_utc": datetime.now(timezone.utc).isoformat(), "before_image_id": before, "after_image_id": image_id(ACTIVE), "active_tag": ACTIVE, "backup_tag": BACKUP_TAG, "backup_task_path": str(backup), "changed_files": changed, "oracle_validation_passes": 3, "final_task_file_hashes": {path.relative_to(SOURCE).as_posix(): sha(path) for path in paths if "evidence" not in path.relative_to(SOURCE).parts}, "official_services_mutated": False, "experiments_resumed": False}
    (ROOT / "deployment.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(record, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
