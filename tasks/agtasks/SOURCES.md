# GAIA Workloads

本 directory 保存从 Harbor GAIA adapter 导入的 30 个 validation tasks.选择包含 12 个
local-file QA,10 个 information retrieval 和 8 个 calculation/tool-use tasks,并按
Level 1/2/3 = 15/12/3 分层.

## Execution Boundary

- Local-file 和 calculation tasks 使用 `network: none`.
- Information retrieval tasks 使用 Docker `bridge` network,因此 result 必须关联 attempt
  timestamp,且不具有 frozen-source reproducibility.
- Agent 将 short answer 写入 `/app/answer.txt`;Verifier 执行 normalized exact match.
- `tests/expected_answer.txt` 只在 Agent 完成后由 Runner 注入.

## Quick Start

```bash
uv run --project runner agbench run \
  tasks/agtasks/gaia-1f975693-876d-457b-a649-393859e79bf3/task.yaml \
  --agent agents/sl/agent.yaml \
  --build
```

Exact selection 和当前 validation state 见 [`../CATALOG.md`](../CATALOG.md).


# TUA-Bench Workloads

本 directory 保存从 pinned TUA-Bench commit
`3497fd320abcafaf4797424192c891a593fd7964` 导入的 18 个 tasks.选择覆盖 8 个
Office & Productivity,4 个 Multimedia & Design,4 个 Scientific & Engineering 和 2 个
System & Software Operations tasks.

## Execution Boundary

- Upstream instruction,environment 和 execution-based Verifier assertions 保持不变.
- Workload 使用 Docker `bridge` network,支持 upstream image assets 和部分 reference assets.
- External LLM judge tasks 未进入 selection.
- `000-count-nuclei` 和 `050-mri-png-slices` 已包含 upstream `setup-env` 生成的 required assets.

## Quick Start

```bash
uv run --project runner agbench run \
  tasks/agtasks/tua-017-clean-movie-titles/task.yaml \
  --agent agents/sl/agent.yaml \
  --build
```

Exact selection 和当前 validation state 见 [`../CATALOG.md`](../CATALOG.md).
Upstream TUA-Bench code 和 task package 的 CC BY-NC 4.0 terms 保存在
[`LICENSE.upstream`](LICENSE.tua-bench);third-party assets 仍需遵循各自 terms.


# Terminal-Bench 2 Workloads

本 directory 保存移植到 AgBench execution contract 的 Terminal-Bench 2 tasks.每个 workload 保留 pinned upstream instruction,environment state 和 Verifier semantics,同时自行包含 `task.yaml` 和 MCP server,不依赖 shared workload tool implementation.

## Import Invariants

- README 必须记录 upstream repository,commit 和 task ID.
- Agent-visible instruction 和 task files 必须保留 benchmark canary.
- `tests/` 和 `solution/` 不得进入 Agent image.
- 若调整 Verifier runtime,必须保持原 assertions,不得降低 reward threshold.
- `sanitize-git-repo` 使用显式记录的 `host-baseline-v1` assertion revision,独立保存 Git baseline,
  原 assertions 另存供审计;详见其 [README](tb2-sanitize-git-repo/README.md).
- Task runtime 默认 `network: none`;`sam-cell-seg`,`sqlite-with-gcov` 和
  `sanitize-git-repo` 使用 `bridge`,允许 runtime 访问外部依赖.

## Available Workloads

以下 12 个 tasks 来自 Terminal-Bench 2 pinned commit
`69671fbaac6d67a7ef0dfec016cc38a64ef7a77c`.选择和分类依据 reference solution 的 3 次
container-level resource measurements,而不是 task name 或主观判断.Raw evidence,selection policy
和 importer 位于 `research/terminal_bench_2_selection/`.

### CPU-heavy

| Workload | Task |
| --- | --- |
| `llm-inference-batching-scheduler` | 为两组 LLM requests 生成满足 shape 约束和性能阈值的 optimized batching plans. |
| `pytorch-model-recovery` | 从 state dictionary 恢复 PyTorch architecture,仅调整 output layer 并导出改进后的 TorchScript model. |
| `password-recovery` | 从 `/app` 中已删除的文件恢复符合给定格式的 password. |

### I/O-heavy

| Workload | Task |
| --- | --- |
| `sam-cell-seg` | 使用 MobileSAM 将 histopathology cell rectangles 转换为无重叠的 contiguous polygon masks. |
| `custom-memory-heap-crash` | 定位并修复只在 optimized release build 中出现的 C++ crash,同时保证无 memory leak. |
| `winning-avg-corewars` | 编写 CoreWars warrior,使其对 5 个 classic opponents 达到规定 win-rate thresholds. |

### memory-heavy

| Workload | Task |
| --- | --- |
| `qemu-startup` | 在后台启动 Alpine ISO,并通过 `127.0.0.1:6665` 暴露可登录的 telnet console. |
| `sqlite-with-gcov` | 从预置 source archive 构建启用 gcov instrumentation 的 SQLite,并加入 `PATH`. |
| `distribution-search` | 构造 vocabulary size 为 150,000 且 forward/backward KL divergence 均为 10 的 probability distribution. |

### mixed/long-horizon

| Workload | Task |
| --- | --- |
| `pytorch-model-cli` | 构建读取 MNIST weights 和 image 的 standalone CLI,只输出预测 digit. |
| `raman-fitting` | 拟合 graphene Raman spectrum 的 G 和 2D peaks,并输出 peak parameters. |
| `sanitize-git-repo` | 查找并替换 Git repository 中的 API keys,且不改动未受污染的文件. |

### Terms

| Term | Meaning |
| --- | --- |
| `batching plan` | 把多条 LLM inference requests 分组执行的计划,目标是在满足 tensor shape 限制的同时减少 padding 和计算成本. |
| `state dictionary` | PyTorch 保存 model parameters 的 key-value mapping;它包含 weights,但通常不包含完整 model architecture. |
| `TorchScript` | 可脱离原始 Python model code 加载和执行的 PyTorch model format. |
| `histopathology cell rectangles` | 病理组织图像中用矩形框粗略标注的 cells;任务需要将这些框细化为贴合 cell boundary 的 polygon masks. |
| `MobileSAM` | Segment Anything Model 的轻量化版本,用于根据 image prompts 生成 segmentation masks. |
| `CoreWars warrior` | 使用 Redcode 编写、在虚拟 memory arena 中与其他程序对战的程序;胜负取决于能否让对手停止执行. |
| `gcov instrumentation` | 编译时加入的 code coverage tracking 信息,用于统计程序执行过哪些 source lines 和 branches. |
| `KL divergence` | 衡量两个 probability distributions 差异的指标;该任务要求同时满足两个方向的目标值. |
| `Raman G and 2D peaks` | Graphene Raman spectrum 中用于表征 material properties 的两个主要 spectral peaks. |

每个 workload 的 `import-manifest.json` 记录 source digest,generated file hashes,status 和
blockers.`fix-git/` 是额外移植的 local Git recovery workload,不属于上述 12 个
profile-selected tasks.

## Quick Start

```bash
uv run --project runner agbench run \
  tasks/agtasks/tb2-password-recovery/task.yaml \
  --agent agents/pi-native/agent-deepseek.yaml \
  --build
```

Image build 可以下载 pinned MCP 和 Verifier dependencies.正式 attempt 的 network 以 `task.yaml`
为准;Agent 通过 workload-local `read`,`bash`,`edit`,`write` MCP 操作节点.
联网安装会引入 package mirror 状态和下载时间,新配置结果应与历史离线结果分开保存.

当前修订状态见 [Catalog](../CATALOG.md),AOC source snapshot 与打包差异见 [Import](aoc-import.json).
