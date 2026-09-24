# Read Hello Two Node

Read `hello-1.md` from `node_1` and `hello-2.md` from `node_2`, returning their contents in that order.
The same read tool uses required node routing. The verifier checks only the final response, not routing,
trace ancestry, or container isolation, and is injected into node_1 after execution.

## Quick Start

Run from the repository root after setting `umask 0002` and configuring models/credentials. The first
example runs an attempt; the temporary-file example exercises only the verifier.

```bash
uv run --project runner agbench run \
  tasks/tests/read-hello-two-node/task.yaml \
  --agent agents/sc/agent.yaml \
  --build
```

```bash
tmp_dir="$(mktemp -d)"
printf 'h1\nh2\n' > "$tmp_dir/response.txt"
AGBENCH_FINAL_RESPONSE_PATH="$tmp_dir/response.txt" \
AGBENCH_VERIFIER_LOG_DIR="$tmp_dir/logs" \
tasks/tests/read-hello-two-node/tests/test.sh
```

## Public Entry Points And Boundaries

`task.yaml` declares nodes, workspaces, and the verifier target. `instruction.md` defines the Agent
request. `environment/` contains independent task Dockerfiles; `.dockerignore` excludes private tests
and local caches where present. `tests/test.sh` is the Harbor entry point. No other task's images or
files are required. The selected architecture supplies MCP tools; the Runner supplies isolation.
