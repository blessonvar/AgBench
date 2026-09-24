# Read Hello Two Node Subagents

A custom mechanism fixture requiring one parallel subagent call with exactly two isolated node-reader
children, each reading its assigned node. The parent must not read directly. The verifier checks
ordered output only; verify the actual parallel delegation separately in events.jsonl. This legacy
protocol is not implemented by all four formal architectures. Supply a custom declaration explicitly.
Parent and children share runtime node configuration without Pi built-in tools.

## Quick Start

Run from the repository root after setting `umask 0002` and configuring models/credentials. The first
example runs an attempt; the temporary-file example exercises only the verifier.

```bash
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello-two-node-subagents/task.yaml \
  --agent /path/to/custom-architecture/agent.yaml --build
```

```bash
tmp_dir="$(mktemp -d)"
printf 'h1\nh2\n' > "$tmp_dir/response.txt"
AGBENCH_FINAL_RESPONSE_PATH="$tmp_dir/response.txt" \
AGBENCH_VERIFIER_LOG_DIR="$tmp_dir/logs" \
tasks/tests/read-hello-two-node-subagents/tests/test.sh
```

## Public Entry Points And Boundaries

`task.yaml` declares nodes, workspaces, and the verifier target. `instruction.md` defines the Agent
request. `environment/` contains independent task Dockerfiles; `.dockerignore` excludes private tests
and local caches where present. `tests/test.sh` is the Harbor entry point. No other task's images or
files are required. The selected architecture supplies MCP tools; the Runner supplies isolation.
