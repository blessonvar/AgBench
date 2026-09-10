# Terminal-Bench 2 sanitize-git-repo

本 workload 来自 pinned `terminal-bench-2` commit `69671fbaac6d67a7ef0dfec016cc38a64ef7a77c`.
Upstream instruction,initial repository 和 reference solution 不变;`task.yaml`,
`Dockerfile.effbench` 和 workload-local MCP 是 Effbench adapter.Verifier 使用下述
`host-baseline-v1` revision,原 assertions 另存为 `tests/upstream_test_outputs.py` 供审计.

## Execution Environment

Workspace 使用 `network: bridge`.允许 runtime 下载和安装依赖,下载时间属于 task execution.
新配置应单独保存结果,不得覆盖或回填历史 attempt reward.

## Verifier Revision

`host-baseline-v1` 从原 Verifier 指定的 commit
`d6987af002b122fef54bc0be402062c76488a4d9` 固定导出 538 个 tracked files 的 path,Git mode 和
SHA256,保存在 Host 的 `tests/baseline.json`.它不进入 image build context;Runner 仅在 Agent
结束后复制 `tests/` 到同一个 workload container,然后执行 Verifier,无需修改 Runner.

Secret removal 和 exact replacement assertions 不变.无关文件与独立 baseline 比较,即使 Agent
重写 history 并 GC 掉旧 commit 也能验证;不要求保留旧 commit,也不新增全历史 secret scan.
无关文件的改删,类型变化和新增 tracked 文件仍会失败;普通 untracked 新文件仍不参与比较.

比较使用实际文件 bytes 和 executable mode,不再允许 Git filters,`core.fileMode` 或 index flags
掩盖 worktree 变化.这项明确的收紧与 history-independent baseline 一起记录为新 Verifier revision.
Fixture 格式,重建入口和验证方法见 [Verifier Tests](tests/README.md).

## Validation

2026-09-08 在 MSI 同步修复并完成一次原 reference: `3 passed`,reward=`1`.
Flash pilot 也得到 reward=`1`,但 trace 确认下载了 public upstream tests,expected fixtures 和
solution,不得作为未接触 ground truth 的 capability evidence.该 pilot 保留了 history;
旧 commit 被 GC 后仍能验证的 evidence 来自独立 [regression](tests/README.md#validation).
MSI reference/pilot 日志分别在 `results/tbfix-0908/reference-git/` 和
`results/tbfix-0908/runs/tf08-git-a1/`.不改写原 reward 或历史实验结果.

## Import Status

Status: `ready`.

- None.

`blocked` workload 必须先解决 `import-manifest.json` 中的 blockers,并用 upstream oracle
重新验证,不得通过修改 assertions 或降低 reward boundary 解除阻塞.

## Quick Start

```bash
uv run --project runner effbench run \
  workloads/terminal-bench-2/sanitize-git-repo/task.yaml \
  --agent agents/pi-native/agent-deepseek.yaml \
  --build
```

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `environment/Dockerfile.effbench`:保留 upstream build 并注入 pinned Pi native MCP runtime.
- `mcp/`:workload-local `read`,`bash`,`edit`,`write` MCP source.
- `tests/test.sh`:Harbor-compatible Verifier,使用 `host-baseline-v1`.
- `import-manifest.json`:source digest,generated file hashes,status 和 blockers.
