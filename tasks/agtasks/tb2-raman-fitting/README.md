# Terminal-Bench 2 raman-fitting

本 workload 从 pinned `terminal-bench-2` commit `69671fbaac6d67a7ef0dfec016cc38a64ef7a77c` 确定性 staged.
Upstream `instruction.md`,`task.toml`,`environment/`,`solution/` 和 `tests/` 保持原始语义;
`task.yaml`,`Dockerfile.effbench` 和 workload-local MCP 是 Effbench adapter.
`tests/test.upstream.sh` 保留official bootstrap;`tests/test.sh`只移除runtime dependency downloads并执行相同assertions.

## Execution Environment

Workspace 使用 `network: none`.系统 Python 预装 `numpy==2.3.1` 和 `scipy==1.16.0`,
不额外安装 Matplotlib 等可选依赖.安装包来源和 hashes 保存在 image 内 `/opt/effbench/raman-packages.json`.
使用独立 image `effbench/tb2-raman-fitting:offline-numpy-scipy-v1`,必须先 rebuild,不能复用旧 `:dev` image.
`raman-offline-numpy-scipy-v1` 仅变更依赖安装阶段和网络;题面,input,reference 与评分不变.
原 reference 的 `pip install` 保留,预装版本已满足其要求;运行时不能访问公开答案.

旧联网 revision 的三轮 reference evidence 保留在
[`evidence/raman-runtime-network-v1/`](evidence/raman-runtime-network-v1/README.md).
其 Agent E2E 曾下载公开 reference/tests,不能当作独立求解成功;新 revision 不继承旧通过记录.

## Import Status

Status: `ready`.Oracle validation: `3/3`,kind: `solution_path`.
新 image 已在 MSI 完成三轮 fresh offline reference→Verifier,每轮原 3 个 assertions 全部通过;
三个独立 unsolved baselines 均得分 0.完整 source,安装报告和日志保存在
[`evidence/raman-offline-numpy-scipy-v1/`](evidence/raman-offline-numpy-scipy-v1/README.md).
`ready` 不保证 Agent 解对.重新 import 仍从 `staged/0` 开始,旧 evidence 不作为新执行记录.

`blocked` workload 必须先解决 `import-manifest.json` 中的 blockers,并用 upstream oracle
重新验证,不得通过修改 assertions 或降低 reward boundary 解除阻塞.

## Quick Start

```bash
uv run --project runner effbench run \
  workloads/terminal-bench-2/raman-fitting/task.yaml \
  --agent agents/pi-native/agent-deepseek.yaml \
  --build
```

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `environment/Dockerfile.effbench`:保留 upstream build 并注入 pinned Pi native MCP runtime.
- `mcp/`:workload-local `read`,`bash`,`edit`,`write` MCP source.
- `tests/test.sh`:未削弱的 Harbor-compatible Verifier.
- `import-manifest.json`:source digest,generated file hashes,status 和 blockers.
