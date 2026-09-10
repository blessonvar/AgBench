# Validation

## English Runtime Text, 2026-09-09

项目源码中的 comments,docstrings,tool descriptions,配置说明和 Agent prompts 已统一为英文.
CL/LC 六份 runtime prompts 包括在此范围内,README 等文档保持中文.导入的 benchmark 原始内容未修改.
Python 的 executable AST 在排除 docstrings 和五段生成报告文字后保持一致;Unicode Tests 保留原始运行值.

| Boundary | Evidence |
| --- | --- |
| Python Runner,Contracts,Tasks and Pi RPC | `pytest tests/unit/agbench/runner tests/contract tests/unit/tasks tests/integration/runner/pi_rpc`:451 passed,4 skipped |
| Architecture and transport | 75 Unit Tests passed;真实 Pi CL integration 在 Host 和更新后的 Agent image 内分别 4 passed |
| MCP adapter and TypeScript | 22 Tests passed;`pnpm -r check` 和 CL entry/executor 导入链 `tsc --noEmit` 通过 |
| Language scan | 项目源码和六份 runtime prompts 无中文残留;排除文档,依赖,生成缓存及导入的 benchmark 原始内容 |
| Images | `pnpm --dir runtime/pi image:build` 成功重建 Agent 和 SL/SC/CL/LC 四个 MCP images |

Image 内的六份 prompt 已读取并确认使用英文.CL integration 使用 scripted provider,未调用真实模型.
未重启已有实验或 inference services.可选 Python dependencies 的四个跳过项与前次验证相同.

## Persistent CL Executor, 2026-09-09

CL 改为 Cloud Planner + 单个持续 Local Executor.Cloud 开放只读环境工具与 `execute_local`,
Local 在同一 Pi process/context 内分阶段执行,用 `report_stage` 交接文件引用.
旧批量 Worker 和一次 repair 限制已移除;保留整个 attempt 的 7200 秒 deadline,无累计 token 阈值.

| Boundary | Evidence |
| --- | --- |
| Python Runner,Contracts,Tasks | `pytest tests/unit/agbench/runner tests/contract tests/unit/tasks`:439 passed,4 skipped |
| Architecture and transport Unit Tests | `node --experimental-strip-types --test --test-timeout=30000 tests/unit/agbench/agents/*/*.test.mts tests/unit/agbench/runtime/pi/*.test.mts`:75 passed |
| Real Pi session integration | `tests/integration/agents/cl/session.test.mts`:Host 4 passed;最终 `agbench/pi:dev` image 的 Node 24、断网环境下同样 4 passed |
| TypeScript | CL entry/executor 的完整导入链 `tsc --noEmit` 通过;`pnpm -r check` 通过 |
| Images | `pnpm --dir runtime/pi image:build` 成功构建最终 Agent 与四个 MCP images |
| Measurement | 测试覆盖稳定 child identity,阶段 parent links,等待 Cloud 的空闲时间排除,compaction usage 计入 totals |

真实 Pi 测试使用 scripted provider,覆盖同 PID/context 两阶段复用,report tool result 保留,
交接后无多余执行请求,混合 report batch 的环境副作用拒绝,缺少报告时失败以及真实工具取消和 process cleanup.
它验证控制流与部署兼容性,没有调用真实 local/cloud 模型,不能证明正式任务的成功率或超时改善.
Python 跳过项仍来自可选 `pypdf`,`Bio`,`PIL` dependencies.本次未运行正式 60-task experiment,
未修改任务评分规则,未重启已有 Agent 或 inference services.
复现步骤见 [CL Integration](../tests/integration/agents/cl/README.md),设计和用法见 [CL](../agents/cl/README.md).

## Architecture MCP Migration, 2026-09-09

SL/SC/CL/LC 各自拥有 `mcp/` source,package 和 image.Agent schema v3 声明 MCP bundle,
task schema v2 只声明 environment/workspace,Runner 将 bundle 只读部署到每个 task node.
本次保留现有 CL/LC controller,不包含新的 CL 调度策略.

| Boundary | Evidence |
| --- | --- |
| Python Runner,Contracts,Tasks | `pytest tests/unit/agbench/runner tests/contract tests/unit/tasks`:438 passed,4 skipped |
| Architecture policies and MCP | `node --experimental-strip-types --test tests/unit/agbench/agents/*/*.test.mts`:55 passed,其中 MCP 30 项 |
| MCP adapter | `pnpm --filter @agbench/pi-mcp-adapter test`:22 passed |
| Workspace dependencies | `pnpm install --frozen-lockfile` 和 `pnpm -r check` 通过 |
| Architecture image builds | `pnpm --dir runtime/pi image:build` 成功构建 `agbench/pi:dev` 与四个独立 MCP images |
| Real Runner MCP gateway | 四种 architecture 各使用双 node,合计 4 passed;覆盖七工具,非 root,只读挂载,capability 拒绝,文件隔离及 cancellation |
| Portable MCP bundle | Ubuntu 22.04 无 Node/rg/fd,断网,非 root,只读 bundle 下的七工具和 image read:1 passed |
| Shared Verifier | Docker integration:1 passed;原 read-hello 与 two-node Verifier 正反例另有 4/4 通过 |
| Formal panel | `agbench panel build --dry-run` 成功解析全部 60 个 images |
| Task preservation | 2265 个非部署 task files 与迁移前 SHA256 相同;移除的旧 MCP files 和部署差异记录于 import receipt |

Python 跳过项仍为可选 `pypdf`,`Bio`,`PIL` dependencies.已构建 read-hello 和两个 two-node
开发 task images;未重建全部 60 个正式 task images,未调用模型或运行正式 benchmark.
Docker gateway 的可复现命令与 fixture 见
[Gateway Integration](../tests/integration/runner/mcp_gateway/README.md),跨 glibc 验证见
[Bundle Integration](../tests/integration/agents/mcp/README.md).
Task source 与部署迁移记录见 [Import Record](../tasks/agtasks/aoc-import.json).

## AOC Task Import, 2026-09-09

正式 60 个 AgTasks 已从 AOC Effbench working tree 更新,source manifests 为 60/60 `ready`.
逐文件 source/current hashes 和有限打包差异见 [Import Record](../tasks/agtasks/aoc-import.json).
Task IDs,论文分类和开发任务保持不变;题面,Verifier,reference,私有缓存及历史 evidence 按来源保留.

- `pytest tests/unit/agbench/runner tests/contract tests/unit/tasks`:416 passed,4 skipped.
- 跳过项需要本机可选 `pypdf`,`Bio`,`PIL` dependencies,不影响 source hash 与私有缓存校验.
- 正式 panel 构建计划成功解析 60 个独立 image.
- 原 AgBench 四项 TUA provenance failure 已由新 source revisions 和对应 evidence 替换解决.

Source readiness 不等于当前 AgBench image 的完整 E2E;本次未启动正式实验或重建全部 task images.

## Initial Import History

2026-09-08 在独立 AgBench checkout 中完成以下验证:

| Boundary | Evidence |
| --- | --- |
| Python dependencies | `uv sync --project runner --group dev` 成功,生成独立 `runner/uv.lock` |
| Node dependencies | `pnpm install --frozen-lockfile` 成功 |
| Runner and panel contracts | 118 tests passed,覆盖正式 60-task manifest 和自定义 source |
| Agent policies | 21 tests passed |
| MCP adapter | TypeScript check 和 22 tests passed |
| Service declarations | CUDA 和 Vulkan Compose config 均通过解析 |
| Agent image | `agbench/pi-subagent:dev` 成功构建,image digest 为 `sha256:2647b0a65160520e974e41833b69130d8afe5662d971279837f8225fb7fc46d7` |
| Python distribution | `agbench_runner-0.1.0` sdist 和 wheel 构建成功 |

本次未调用付费模型,未运行完整 60-task experiment,也未构建 GPU inference images.
依赖安装和 Agent image 构建已验证;模型服务的硬件兼容性和各 task 外部素材可用性仍需在目标设备验证.
原 Effbench 实验数据未迁入.没有 commit 或发布操作.

后续 model profile 重构更改了 provider namespace 和 Agent declarations,上表 image digest 属于迁移初版,
不能直接用于当前 source.当前变更需重建 Agent image 后再运行模型实验.
