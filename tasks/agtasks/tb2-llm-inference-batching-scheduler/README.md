# Terminal-Bench 2 llm-inference-batching-scheduler

本 workload 从 pinned `terminal-bench-2` commit `69671fbaac6d67a7ef0dfec016cc38a64ef7a77c` 确定性 staged.
Upstream `instruction.md`,`task.toml`,`environment/`,`solution/` 和 `tests/` 保持原始语义;
`task.yaml`,`Dockerfile.effbench` 和 workload-local MCP 是 Effbench adapter.
`tests/test.upstream.sh` 保留official bootstrap;`tests/test.sh`只移除runtime dependency downloads并执行相同assertions.

## Import Status

Status: `ready`.

- None.

`blocked` workload 必须先解决 `import-manifest.json` 中的 blockers,并用 upstream oracle
重新验证,不得通过修改 assertions 或降低 reward boundary 解除阻塞.

## Quick Start

```bash
uv run --project runner effbench run \
  workloads/terminal-bench-2/llm-inference-batching-scheduler/task.yaml \
  --agent agents/pi-native/agent-deepseek.yaml \
  --build
```

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `environment/Dockerfile.effbench`:保留 upstream build 并注入 pinned Pi native MCP runtime.
- `mcp/`:workload-local `read`,`bash`,`edit`,`write` MCP source.
- `tests/test.sh`:未削弱的 Harbor-compatible Verifier.
- `import-manifest.json`:source digest,generated file hashes,status 和 blockers.
