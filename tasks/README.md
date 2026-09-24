# Tasks

| Directory | Purpose |
| --- | --- |
| [agtasks/](agtasks/README.md) | Formal 60-task suite, flat stable IDs |
| [tests/](tests/README.md) | Smoke/mechanism tasks, excluded from the formal panel |

## Quick Start

```bash
umask 0002
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml --build
uv run --project runner agbench panel build --dry-run
```

[panel-60.yaml](../benchmarks/panel-60.yaml) selects formal tasks. [Catalog](CATALOG.md) records sources
and historical readiness. Task `tests/` directories contain private verifiers; root `tests/` contains
project software tests.

## Public Entry Points

Each task contains `task.yaml`, `instruction.md`, `environment/`, and `tests/test.sh`. Formal tasks
also carry category/source `metadata.yaml` and detailed `import-manifest.json` provenance. The Runner
loads schema v2 through `agbench_runner.workload.load_workload`.

Tasks own inputs, environments, workspaces, and verifiers. Architectures supply MCP tools; the Runner
owns connection, isolation, and lifecycle. Agents see instructions and environment resources, not
private tests/ground truth. After execution, the Runner injects tests into the declared verifier node,
executes `/tests/test.sh`, and reads `/logs/verifier/reward.txt`. Images must exclude tests/solutions/GT.

## Environment Contract

```yaml
schema_version: 2
id: read-hello
instruction: instruction.md
environments:
  workspace:
    description: Contains task inputs.
    workspace: /workspace
    image: agbench/read-hello:dev
    network: none
    build:
      context: .
      dockerfile: environment/workspace/Dockerfile
verifier:
  node: workspace
```

Workspace is an existing absolute container directory and relative-path cwd, not a path sandbox.
Task declarations have no generic tools or node MCP command. The Runner mounts the architecture bundle
read-only; task images retain only task dependencies. The [import boundary](CATALOG.md#agbench-import-boundary)
records deployment differences without rewriting imported instructions, scoring, or evidence.
