# Read Hello

Read `hello.md` in node `workspace` and return its original content. The private verifier compares
final text, ignoring trailing line endings; it does not prove a particular tool call sequence. Runner
routing, isolation, and timing require separate tests. Private tests are injected into workspace only
after Agent completion.

## Quick Start

Run from the repository root after setting `umask 0002` and configuring models/credentials. The first
example runs an attempt; the temporary-file example exercises only the verifier.

```bash
uv run --project runner agbench run \
  tasks/tests/read-hello/task.yaml \
  --agent agents/sc/agent.yaml \
  --build
```

```bash
tmp_dir="$(mktemp -d)"
printf 'hello tunmo\n' > "$tmp_dir/response.txt"
AGBENCH_FINAL_RESPONSE_PATH="$tmp_dir/response.txt" \
AGBENCH_VERIFIER_LOG_DIR="$tmp_dir/logs" \
tasks/tests/read-hello/tests/test.sh
```

## Public Entry Points And Boundaries

`task.yaml` declares nodes, workspaces, and the verifier target. `instruction.md` defines the Agent
request. `environment/` contains independent task Dockerfiles; `.dockerignore` excludes private tests
and local caches where present. `tests/test.sh` is the Harbor entry point. No other task's images or
files are required. The selected architecture supplies MCP tools; the Runner supplies isolation.
