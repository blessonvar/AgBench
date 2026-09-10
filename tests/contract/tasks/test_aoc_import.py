"""Validate exact deployment differences between AOC source bytes and architecture-owned MCP."""
import hashlib
import json
import re
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "tasks/agtasks"
MCP_BUILD = """FROM node:24-bookworm-slim AS effbench_mcp_builder
WORKDIR /opt/effbench/workload-mcp
COPY .effbench-mcp/package.json .effbench-mcp/pnpm-lock.yaml .effbench-mcp/pnpm-workspace.yaml ./
RUN corepack enable && pnpm install --frozen-lockfile
COPY .effbench-mcp/tsconfig.json ./
COPY .effbench-mcp/src ./src
RUN pnpm build && pnpm prune --prod

"""


def test_aoc_tasks_preserve_source_except_declared_packaging():
    receipt = json.loads((BASE / "aoc-import.json").read_text())
    assert receipt["schema_version"] == 2
    assert receipt["source_host"] == "aoc"
    assert receipt["deployment_revision"] == "architecture-mcp-v1"
    records = receipt["tasks"]
    assert len(records) == 60
    blobs = receipt["removed_source_blobs"]
    assert set(blobs) == {digest for record in records for digest in record["removed_files"].values()}
    for digest, original in blobs.items():
        assert hashlib.sha256(original.encode()).hexdigest() == digest
    assert {record["id"] for record in records} == {p.parent.name for p in BASE.glob("*/task.yaml")}
    for record in records:
        task = BASE / record["id"]
        assert record["source_status"] == "ready"
        assert json.loads((task / "import-manifest.json").read_text())["status"] == "ready"
        files = {str(p.relative_to(task)): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in task.rglob("*") if p.is_file() and p.name != "metadata.yaml"
                 and not any(part in {"__pycache__", ".pytest_cache", "node_modules", "dist"} for part in p.parts)}
        assert files == record["files"], record["id"]
        expected = dict(record["source_files"])
        removed = {path: digest for path, digest in expected.items()
                   if path.startswith(("mcp/", "environment/.effbench-mcp/"))}
        assert removed == record["removed_files"]
        assert removed
        for path, digest in removed.items():
            assert expected.pop(path) == digest
            assert not (task / path).exists()
        assert set(record["packaging_changes"]) == {"task.yaml", "environment/Dockerfile.agbench"}
        source_docker = record["packaging_changes"]["environment/Dockerfile.agbench"]["source_text"]
        workspace = re.findall(r"^ENV EFFBENCH_WORKSPACE_ROOT=(/.+)$", source_docker, re.MULTILINE)
        assert len(workspace) == 1
        for destination, change in record["packaging_changes"].items():
            original = change["source_text"]
            assert hashlib.sha256(original.encode()).hexdigest() == change["source_sha256"]
            assert expected.pop(change["source_path"]) == change["source_sha256"]
            if destination == "task.yaml":
                declaration = yaml.safe_load(original)
                assert declaration["schema_version"] == 1
                declaration["schema_version"] = 2
                assert declaration.pop("tools") == ["read", "bash", "edit", "write"]
                for node in declaration["environments"].values():
                    node["image"] = node["image"].replace("effbench/", "agbench/", 1)
                    assert node["build"]["dockerfile"] == "Dockerfile.effbench"
                    node["build"]["dockerfile"] = "Dockerfile.agbench"
                    assert node.pop("mcp") == {"command": ["node", "/opt/effbench/workload-mcp/dist/src/main.js"]}
                    node["workspace"] = workspace[0]
                assert yaml.safe_load((task / destination).read_text()) == declaration
            else:
                assert original.count(MCP_BUILD) == 1
                adapted = original.replace(MCP_BUILD, "")
                replacements = {
                    "COPY --from=effbench_mcp_builder /usr/local/bin/node /usr/local/bin/node\n":
                        "COPY --from=node:24-bookworm-slim /usr/local/bin/node /usr/local/bin/node\n",
                    "COPY --from=effbench_mcp_builder /opt/effbench/workload-mcp /opt/effbench/workload-mcp\n": "",
                    f"ENV EFFBENCH_WORKSPACE_ROOT={workspace[0]}\n": "",
                }
                for before, after in replacements.items():
                    assert adapted.count(before) == 1
                    adapted = adapted.replace(before, after)
                assert (task / destination).read_text() == adapted
            expected[destination] = change["sha256"]
        assert files == expected


def test_task_deployment_does_not_own_agent_tools():
    tasks = list(BASE.glob("*/task.yaml")) + list((ROOT / "tasks/tests").glob("*/task.yaml"))
    assert len(tasks) == 64
    for path in tasks:
        declaration = yaml.safe_load(path.read_text())
        assert declaration["schema_version"] == 2
        assert "tools" not in declaration
        assert not (path.parent / "mcp").exists()
        assert not (path.parent / "environment/.effbench-mcp").exists()
        for node in declaration["environments"].values():
            assert "mcp" not in node
            assert node["workspace"].startswith("/")
            build = node["build"]
            dockerfile = (path.parent / build["context"] / build["dockerfile"]).read_text()
            assert "workload-mcp" not in dockerfile
            assert "mcp-build" not in dockerfile
