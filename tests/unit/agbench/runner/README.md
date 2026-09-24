# AgBench Runner Tests

Unit tests validate observable runtime behavior using minimal `tmp_path` fixtures, without Docker,
providers, Pi, or formal tasks unless explicitly required by a panel test. Real process/container
boundaries belong in integration tests; catalog conformance belongs in contract tests.

| File | Boundary |
| --- | --- |
| `test_agent.py` | Schema v3, MCP exact tools, runtime/env allowlist, command construction, templates |
| `test_agent_container.py` | Create/attach/mount, deadlines, log rotation, cleanup |
| `test_agent_service.py` | Identity, declaration/image fingerprints, lifecycle, worker deadlines |
| `test_mcp_gateway.py` | Host routes, task cwd, container identity, capabilities |
| `test_attempt.py` | Stage order, state/metrics, startup deadlines, failures, runtime-file cleanup, prewarmed image mismatch |
| `test_cli.py` | Commands, timeout modes, project discovery, shared device env, panel independence |
| `test_workload.py` | Schema v2, paths, workspaces, nodes, old-schema rejection |
| `test_runtime_config.py` | Authority-free exact tools/nodes/gateway config and atomic output |
| `test_docker.py` | Builds/lifecycle, read-only MCP mounts, state, partial-start rollback |
| `test_mcp_bundle.py` | Immutable cache, locking, atomic publication, entry validation, cleanup failures |
| `test_verifier.py` | Late injection, default user, reward protocol, timeouts, diagnostic independence |
| `test_artifacts.py` | Bounded streaming, hashes, traversal/link rejection, partial output |
| `test_events.py` | Timestamps, identity, sequence, raw preservation, exclusive output |
| `test_metrics.py` | Timing, usage/cost, payloads, overlap, persistent stages, compaction, Unicode framing |
| `test_experiment.py` | Panel preflight, scheduling, deadlines, configuration, shared warm MCP bundle |
| `test_models.py` | Profile resolution, capability checks, organization override rejection |
| `test_serving.py` | Separate device/model Compose injection without Docker |
| `test_device.py` | Env syntax/precedence, endpoints, explicit model root, cwd independence, restoration |
| `test_panel.py` | Real-panel dry run, deduplication/conflicts, stop-on-failure |
| `resources/` | Raw counters, sampling, and record contracts |

## Run

```bash
uv run --project runner pytest tests/unit/agbench/runner
```

Append a test filename to run one boundary. Actual Pi transport, shared verifier, and gateway tests
live under `tests/integration/runner/`. Passing this suite alone does not certify all device, UID,
or model-provider configurations.
