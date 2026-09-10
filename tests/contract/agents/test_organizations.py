"""Validate declarations of the four formal organizations against the actual Runner loading boundary."""

from pathlib import Path

import pytest

from agbench_runner.agent import load_agent_config


ROOT = Path(__file__).resolve().parents[3]
LOCAL = "local/Qwen3.8-27B-UD-Q6_K_L"
CLOUD = "deepseek/deepseek-v4-flash"
ORGANIZATIONS = [
    ("sl/agent.yaml", LOCAL, None, None),
    ("sc/agent.yaml", CLOUD, None, None),
    ("cl/agent.yaml", CLOUD, LOCAL, "cloud-planner-local-executor"),
    ("lc/agent.yaml", LOCAL, CLOUD, "local-executor-cloud-specialist"),
]


@pytest.mark.parametrize("declaration,parent,child,policy", ORGANIZATIONS)
def test_organization_contract(declaration, parent, child, policy):
    agent = load_agent_config(ROOT / "agents" / declaration)
    env = dict(agent.runtime.environment)
    assert agent.mcp.image == f"agbench/{agent.root.name}-mcp:dev"
    assert agent.mcp.command == ("bin/serve",)
    expected_tools = {"read", "bash", "edit", "write", "ls", "find", "grep"}
    if agent.root.name == "lc":
        expected_tools.add("publish_help_artifacts")
    assert set(agent.mcp.tools) == expected_tools
    assert (agent.root / "mcp/server.mjs").is_file()
    assert (agent.root / "mcp/Dockerfile").is_file()
    assert agent.model == parent
    assert env.get("PI_SUBAGENT_MODEL") == child
    assert "PI_SUBAGENT_POLICY" not in env
    assert agent.runtime.command[-2:] == ("--thinking", "medium" if parent == LOCAL else "high")
    assert env.get("PI_SUBAGENT_THINKING") == (None if child is None else "medium" if child == LOCAL else "high")
    assert "PI_AGENT_MAX_TOKENS" not in env
    assert "PI_AGENT_MAX_CLOUD_TOKENS" not in env
    uses_cloud = CLOUD in (parent, child)
    assert ("DEEPSEEK_API_KEY" in agent.runtime.inherit_environment) == uses_cloud
    assert not any(key.startswith("PI_LOCAL_TEAM_MAX_") for key in env)
    extensions = [Path(value).relative_to(agent.runtime.working_directory) for value in agent.runtime.extensions]
    # Dockerfile COPY agents preserves repository paths; declaration directories are independent of runtime packages.
    runtime_root = ROOT / Path(agent.runtime.working_directory).relative_to("/opt/agbench")
    assert (runtime_root / "runtime/pi/package.json").is_file()
    assert (runtime_root / "runtime/pi/Dockerfile").is_file()
    assert all((runtime_root / value).is_file() for value in extensions)
    expected = ([Path("runtime/pi/extensions/local.ts")] if LOCAL in (parent, child) else [])
    if policy:
        expected.append(Path("agents") / agent.root.name / "extension.ts")
    assert extensions == expected
    if policy:
        assert env["PI_AGENT_TIMEOUT_SECONDS"] == "7200"
        assert Path("agents") / agent.root.name / "extension.ts" in extensions
        assert Path("runtime/pi/extensions/organization-budget.ts") not in extensions
        for prompt in ("parent.md", "child.md"):
            assert (agent.root / "prompts" / prompt).is_file()
        if policy == "local-executor-cloud-specialist":
            assert not any("CONSULTATIONS" in key for key in env)
            assert (agent.root / "specialist.ts").is_file()
            assert (agent.root / "prompts/specialist.md").is_file()
        else:
            assert "PI_TEAM_CONCURRENCY" not in env
            assert "PI_TEAM_MAX_CHILDREN" not in env
            assert (agent.root / "executor.ts").is_file()
    else:
        assert "PI_AGENT_TIMEOUT_SECONDS" not in env
        assert Path("runtime/pi/extensions/organization-budget.ts") not in extensions
        assert not any("subagent" in str(value) for value in extensions)


def test_organization_ids_are_distinct():
    agents = [load_agent_config(ROOT / "agents" / row[0]) for row in ORGANIZATIONS]
    assert len({agent.id for agent in agents}) == 4


def test_formal_architecture_directories():
    assert {p.parent.name for p in (ROOT / "agents").glob("*/agent.yaml") if p.parent.name in {"sl", "sc", "cl", "lc", "ll"}} == {"sl", "sc", "cl", "lc"}
    assert not (ROOT / "agents/pi-subagent/agent-local-local.yaml").exists()
