# Terminal-Bench 2 pytorch-model-cli

本 workload 从 pinned `terminal-bench-2` commit `69671fbaac6d67a7ef0dfec016cc38a64ef7a77c` 确定性 staged.
Upstream `instruction.md`,`task.toml`,`environment/`,`solution/` 和 `tests/` 保持原始语义;
`task.yaml`,`Dockerfile.effbench` 和 workload-local MCP 是 Effbench adapter.
`tests/test.upstream.sh` 保留 official bootstrap;`tests/upstream_test_outputs.py` 保留原 assertions.
`private-mnist-test-v1` 将 Verifier dataset 切换为晚注入的私有 test split,强制 `download=False`.
Image 内原 `/app/data` 和 Agent 输入不变,Verifier 不再依赖 Agent 可修改的 public cache.
所有 expected predictions,threshold 和图像/transform/DataLoader semantics 保持不变.

## Import Status

Status: `ready`.

- 新 private-cache revision 通过 17 个 Unit Tests 和真实 IDX preflight.
- MSI 三个 fresh containers 的原 reference→断网 Verifier 均为 reward=1,每次 6/6 Tests.
- 独立 incorrect-output 为 reward=0;missing/corrupt cache 为 exit=2 且无 reward.
- [Validation Evidence](evidence/verifier-cache-20260909/task-result.json) 固定验证 source/image hashes;
  image 未变,原始日志留 MSI,六个临时 validation containers 已清理.

`blocked` workload 必须先解决 `import-manifest.json` 中的 blockers,并用 upstream oracle
重新验证,不得通过修改 assertions 或降低 reward boundary 解除阻塞.

## Quick Start

```bash
uv run --project runner effbench run \
  workloads/terminal-bench-2/pytorch-model-cli/task.yaml \
  --agent agents/pi-native/agent-deepseek.yaml \
  --build
```

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `environment/Dockerfile.effbench`:保留 upstream build 并注入 pinned Pi native MCP runtime.
- `mcp/`:workload-local `read`,`bash`,`edit`,`write` MCP source.
- `tests/test.sh`:未削弱的 Harbor-compatible Verifier.
- `tests/assets/manifest.json`:私有 test images/labels 的固定 source,size 和 SHA256.
- `tests/mnist_assets.py`:评分前的 fail-closed asset preflight,失败不写 reward.
- `import-manifest.json`:source digest,generated file hashes,status 和 blockers.

## Verifier Cache

只保存官方 MNIST test split 的两份 IDX,不保存 train split,不把 private files 放进 image.
`PrivateMNIST` 只缩窄 cache existence check,继承原 torchvision loader/transform/样本顺序.
测试时先验证 hash,size 和 IDX header,再运行 pytest;坏 cache 属于 infrastructure failure,
不会因尝试下载失败而被记为 task reward=0.原 reference 中的 pip/apt 是另一阶段,未修改.
来源及独立检查命令见 [Private Assets](tests/assets/README.md).
