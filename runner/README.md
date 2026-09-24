# AgBench Runner

The Runner loads task and Agent declarations, prepares isolated Docker environments, starts Pi workers,
collects events, invokes private verifiers, exports artifacts, and cleans up attempt resources.
It does not implement Agent policies or MCP tools, alter ground truth, or substitute its own scoring.

## Quick Start

Run from the repository root. Use `umask 0002` in this shell and automated launch scripts before
creating caches or starting experiments; see [File Permissions](../README.md#file-permissions).

```bash
umask 0002
uv sync --project runner --group dev
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml --build
```

`--build` builds task environments only; prepare Agent/MCP images separately. Single-attempt prompt
timeout defaults to 3600 seconds; `--timeout` overrides it. `--no-timeout` removes only the prompt
deadline, not verifier or external controls. Local roles require a configured, healthy local service.

```bash
uv run --project runner agbench agent-service start --agent agents/sl/agent.yaml
uv run --project runner agbench run tasks/tests/read-hello/task.yaml \
  --agent agents/sl/agent.yaml --agent-mode service
uv run --project runner agbench agent-service stop --agent agents/sl/agent.yaml
```

## Concurrent Experiment

A fixed-seed, without-replacement panel permutation feeds independent service workers. Each task runs
once; a free slot takes the next queue entry immediately. Pair organizations using the same queue/hash.

```bash
umask 0002
uv run --project runner agbench experiment run \
  --experiment-id msi-sl-c1-v1 --agent agents/sl/agent.yaml \
  --selection benchmarks/panel-60.yaml --output-directory results/msi-sl-c1-v1 \
  --concurrency 1 --seed 42 --timeout 7200 --verifier-timeout 900 --interval-ms 100
```

Prepare matching Agent/inference services and all task images first. The command does not build them;
it preflights all declared images before creating artifacts and timing execution. Resource collection
covers queue execution. Outputs include queue, schedule, runs, resources, experiment configuration,
and a pre-execution `CONFIGURATION.md`. That document excludes secrets and does not replace actual
image IDs or serving-parameter snapshots. Short `<experiment-id>-<queue-index>` attempt IDs avoid
Linux Unix socket path limits; task identity stays in queue and schedule records.

## Attempt Lifecycle

Load declarations -> create output -> optionally build tasks -> prepare MCP bundle -> start task
containers -> start Host gateway -> write runtime configuration -> start Agent worker -> send prompt
-> collect through `agent_settled` -> extract final response -> stop worker/gateway -> observe task
state -> inject verifier -> run `/tests/test.sh` -> collect logs/artifacts -> stop containers -> save status.
Failures preserve existing events and failure metadata, then clean up attempt-owned resources.

## Key Invariants

Attempts have unique IDs. Default outputs are `.agbench/runs/<attempt_id>/`; experiment runs use their
selected output directory. Task containers carry `agbench.attempt_id`, `agbench.task_id`,
`agbench.node_id`, and `agbench.role=workload` labels.

Pi readiness and all MCP initialization/discovery share a 120-second startup deadline measured before
worker spawn. A read-only `pi-startup.json` transfers the monotonic deadline; nested startup steps do
not reset it. Host and container must share Linux CLOCK_MONOTONIC, not independent time namespaces.
Cleanup can extend beyond timeout. Prompt and verifier deadlines are separate. Rebuild Agent images
and recreate services when changing wrapper/extension contracts, not just Host code.

The architecture defines exact tool names; each task declares environments/workspaces. Every node
exposes compatible tools. Required `node` selects routing. Container names and commands remain in
Host gateway routes, never Agent-visible configuration. Agent containers have no Docker socket.
Revoke the gateway capability before injecting private tests.

Each service attempt owns a Pi process/RPC stream; only image, dependencies, credentials, and cgroup
are shared. Sessions/context never cross tasks. Fingerprints include declaration and resolved Agent/MCP
image IDs. Record raw root/child events in arrival order with parent tool-call links, not aggregates alone.

After Agent termination, clear reserved `/tests`, `/logs/agent`, and `/logs/verifier`, then inject
private tests and the final response. Root adjusts only required read/execute/log-write permissions;
the verifier executes as the task default user. Correctness failure and execution failure stay distinct.

## MCP Deployment

Agent schema v3 defines image, source bundle path, relative executable, and exact tools. Task schema
v2 defines an absolute workspace, without a task-owned MCP package. Extraction is cached by immutable
image ID and source path, using a process lock and atomic publication. Experiments warm the cache
before measurement at `<output>/cache/mcp`; standalone attempts use the runs parent's cache.

The bundle is mounted read-only at `/opt/agbench/mcp`, outside the writable layer. Servers inherit the
task user/workspace and receive only workspace/offline configuration, never model credentials.
The current implementation relies on `umask 0002` for the public bundle root. Existing `700` roots
need targeted repair; do not recursively relax experiment output or credential permissions.
`mcp-deployment.json` and `runner.mcp_bundle_ready` retain deployment identity without gateway secrets.

## Attempt Artifacts

See [Artifacts](../docs/ARTIFACTS.md). Expected files include `attempt.json`, `events.jsonl`,
`metrics.json`, `final-response.txt`, runtime configuration, and verifier reward/stdout/stderr.
The verifier may place exports in `/logs/artifacts`; the Runner writes `artifacts/` and a manifest
with phase, sizes, SHA-256, and collection status. Limits are 256 MiB, 1024 archive entries, and 30 seconds.
Links and path escapes are rejected. Collection is attempted after verifier failure/timeout without
replacing the original result. This is not a pre-verification filesystem snapshot; distinguish
`unavailable/limited/timeout` from complete exports.

## Measurement

```bash
uv run --project runner agbench resources collect --experiment-id qwen-concurrency-01 --interval-ms 100
uv run --project runner python -m agbench_runner.metrics .agbench/runs/<attempt_id>
```

The standalone collector runs in the foreground and finalizes on Ctrl-C/SIGTERM. `experiment run`
manages collection automatically; `run` alone does not. Metrics are automatically derived per attempt;
the module command recomputes and prints them. See [Measurement](MEASUREMENT.md) and
[Resources](src/agbench_runner/resources/README.md). Persistent children retain identity across stages;
active time excludes inter-stage waits, and compaction usage contributes separately to totals.

## Public Entry Points

| Module / symbol | Responsibility |
| --- | --- |
| `agbench_runner.cli:main` | CLI and project discovery |
| `agent`, `workload` | Declaration loading and validation |
| `agent_container`, `agent_service` | Containers, fingerprints, worker lifecycle |
| `attempt`, `experiment` | Attempt orchestration and concurrent queues |
| `docker` | Builds, lifecycle, commands, and transfers |
| `events`, `metrics` | Raw observation envelopes and derived metrics |
| `mcp_bundle.prepare_mcp_bundle` | Validated immutable MCP cache |
| `mcp_gateway`, `runtime_config` | Host routing/capabilities and Agent-visible configuration |
| `pi_rpc` | Root RPC and framed subagent transport |
| `verifier`, `artifacts.collect_verifier_artifacts` | Private scoring and bounded export |
| `models.load_profile/resolve_agent_models/serving_environment` | Profile validation and resolution |
| `serving.manage_serving` | Compose config/up/down |
| `device.load_device/device_environment` | Device parsing and scoped environment |
| `panel.build_panel` | Full-panel preflight and deduplicated builds |

The Runner uses the standard library plus declared YAML/GPU dependencies and Docker CLI, not the
Docker Python SDK. Pi integration is JSONL; the container wrapper forwards FD 3 through framed stderr.
Project discovery searches upward for `agbench.toml`, or uses `--project-root`. Explicit paths resolve
from cwd. All subcommands accept `--device-env`; no public report command is provided. Configuration
and commands are documented in [Configuration](../docs/CONFIGURATION.md).

## Tests

```bash
uv run --project runner pytest tests/unit/agbench/runner tests/integration/runner/pi_rpc
AGBENCH_TEST_VERIFIER_IMAGE=agbench/read-hello:dev \
  uv run --project runner pytest tests/integration/runner/verifier/test_shared_verifier.py
```

Docker gateway tests and fixture-build instructions live in
[Gateway Integration](../tests/integration/runner/mcp_gateway/README.md). Provider calls are not required
for unit tests. Validation coverage and limitations are listed in [Validation](../docs/VALIDATION.md).
