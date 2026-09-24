# Development Tasks

Executable Runner fixtures, separate from the formal 60-task suite:

| Task | Purpose |
| --- | --- |
| read-hello | Single-node MCP/verifier smoke |
| read-hello-two-node | Multi-node routing smoke |
| read-hello-two-node-subagents | Exactly-two-child custom-mechanism fixture, not a common four-architecture task |
| tb2-fix-git | Imported Terminal-Bench Git recovery development task |

## Quick Start

```bash
umask 0002
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml --build
```

Each task's `tests/` is a private Harbor verifier; root `tests/` holds software tests. Development tasks
own inputs/environments/scoring, while tools belong to `agents/<architecture>/mcp/`. The old Python
read-only fixture was replaced by architecture Pi tools; there is no extra cwd confinement or read-only
inventory. Task containers define access boundaries. Relative paths resolve from each node workspace.
See [Tasks](../README.md), architecture MCP unit tests, and Runner gateway integration tests.
