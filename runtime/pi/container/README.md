# Agent Container Runtime

Runner-controlled process wrappers, separate from the evaluated Agent extension.

- `pi-wrapper.mjs`: isolated worker stdio and FD 3, with framed stderr/subagent events for the Runner.
- `pi-service.mjs`: idle long-lived service PID 1; no attempt state, Pi session, or MCP request handling.

Each service-mode attempt uses an independent `docker exec --interactive` worker and FD table.

## Quick Start

```bash
umask 0002
uv run --project runner agbench agent-service start --agent agents/sl/agent.yaml
uv run --project runner agbench agent-service status --agent agents/sl/agent.yaml
```

Use the Runner rather than invoking wrappers manually. The Agent image has neither Docker CLI nor
Docker socket access. The service does not share Pi context. Each worker owns FD 3. The Runner provides
a read-only `pi-startup.json` through `AGBENCH_PI_STARTUP_DEADLINE_FILE`; the wrapper passes its
monotonic deadline as `AGBENCH_PI_STARTUP_DEADLINE_NS`. The extension consumes/removes that variable so
children do not inherit the root startup budget. Service reuse requires a matching declaration and
resolved image fingerprint.
