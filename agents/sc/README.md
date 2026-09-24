# Single-Cloud

A native Pi baseline assigns the entire task to one `cloud` model. `agent.yaml` is the Runner
entry point; it selects this architecture's MCP image and references the shared model profile.
No collaboration extension or child Agent is used.

## Quick Start

```bash
umask 0002
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml --build
```

Prepare the model service or provider credentials as described in the root README. The task tools
are owned by [MCP](mcp/README.md). Model settings come from [Model Profiles](../../models/README.md),
not this declaration. The Runner owns isolation, deadlines, measurement, and private verification.
