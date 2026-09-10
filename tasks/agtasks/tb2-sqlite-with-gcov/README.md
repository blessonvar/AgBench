# Terminal-Bench 2 sqlite-with-gcov

本 workload 从 pinned `terminal-bench-2` commit `69671fbaac6d67a7ef0dfec016cc38a64ef7a77c` 确定性 staged.
Upstream `instruction.md`,`task.toml`,`environment/`,`solution/` 和 `tests/` 保持原始语义;
`task.yaml`,`Dockerfile.effbench` 和 workload-local MCP 是 Effbench adapter.
`tests/test.upstream.sh` 保留official bootstrap;`tests/test.sh`只移除runtime dependency downloads并执行相同assertions.

## Execution Environment

Workspace 使用 `network: bridge`.允许 runtime 下载和安装依赖,下载时间属于 task execution.
新配置应单独保存结果;历史 upstream oracle 通过不等于此环境已完成 reference validation.

Agent/reference 可通过 apt 安装 compiler 和 gcov toolchain,SQLite source 仍使用 `/app/vendor`.
原 Verifier 仅检查 coverage 文件存在,联网不修复该评分缺口;审计真实编译时还应保留 build log.

## Validation

2026-09-08 在 MSI 完成一次原 reference 和一次 DeepSeek V4 Flash pilot,均 `3 passed`,reward=`1`.
Reference 和 Agent traces 均确认真实 gcov 编译和非空 coverage,不是仅创建空文件.
Image 为 `sha256:6c1cdfda0cf0a6bc9cd99921e4b0caa0616bbd33ba40f247713294ce7aee9b01`.
MSI evidence: `results/tbfix-0908/reference-sqlite/` 和 `results/tbfix-0908/runs/tf08-sql-a1/`.

## Import Status

Status: `ready`.

- None.

`blocked` workload 必须先解决 `import-manifest.json` 中的 blockers,并用 upstream oracle
重新验证,不得通过修改 assertions 或降低 reward boundary 解除阻塞.

## Quick Start

```bash
uv run --project runner effbench run \
  workloads/terminal-bench-2/sqlite-with-gcov/task.yaml \
  --agent agents/pi-native/agent-deepseek.yaml \
  --build
```

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `environment/Dockerfile.effbench`:保留 upstream build 并注入 pinned Pi native MCP runtime.
- `mcp/`:workload-local `read`,`bash`,`edit`,`write` MCP source.
- `tests/test.sh`:未削弱的 Harbor-compatible Verifier.
- `import-manifest.json`:source digest,generated file hashes,status 和 blockers.
