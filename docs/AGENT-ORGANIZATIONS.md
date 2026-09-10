# Four Agent Organizations

本表列出两个平台共用的四种 organization 入口.Local 统一使用
`local/Qwen3.8-27B-UD-Q6_K_L`;配置说明见
[Configuration](CONFIGURATION.md).Cloud 统一为 `deepseek/deepseek-v4-flash`.
名称先表示 parent placement,再表示 child placement.
Parent command 和 child `PI_SUBAGENT_THINKING` 显式固定 Qwen `medium`,Flash `high`,
保持相同 model 在各 organization 中使用相同 reasoning setting.
Flash `high` 来自当前 Pi 在未传 thinking 参数时的实际默认值;本矩阵将该值显式固定,
验证方法见 [Experiment Protocol](CONFIGURATION.md).

| Organization | Agent declaration | Roles and execution boundary |
| --- | --- | --- |
| Single-Local | [sl/agent.yaml](../agents/sl/agent.yaml) | 一个 Qwen Agent 完成全部任务 |
| Single-Cloud | [sc/agent.yaml](../agents/sc/agent.yaml) | 一个 Flash Agent 完成全部任务 |
| Cloud-Local | [cl/agent.yaml](../agents/cl/agent.yaml) | Flash Planner 只读规划和检查,一个持续 Qwen Executor 分阶段执行并交付文件 |
| Local-Cloud | [lc/agent.yaml](../agents/lc/agent.yaml) | Qwen Executor 执行和检查,按需请求只读 Flash Specialist 调查并交付候选文件 |

## Common Limits

四种 organization 均不设置每任务累计 total/cloud token 阈值.正式运行统一传入 Runner
`--timeout 7200`;两个 Single 不加载额外 budget extension,使用 Runner deadline.
两个协作 policies 另设 `PI_AGENT_TIMEOUT_SECONDS=7200`,从首个 agent turn 开始计时,
包括 child startup 和执行;Runner timeout 独立生效,两者取先到者.

协作 controller 仍汇总 parent/child 的 input,output,cacheRead,cacheWrite,用于 usage 记录,
不会因累计 token 数而停止.Budget helper 未设置 token limit 时返回 null,不存在隐含默认额度.
它保留显式 opt-in limits 供独立实验使用,正式四种 declarations 不设置这些变量.
`agbench.organization_budget` records 不替代 Runner 从原始 parent/child events 汇总的 metrics.
被中断请求若未报告 usage,统计可能不完整.

单次生成和 context 限制仍生效.Local Qwen provider 声明 `maxTokens=8192`,
`contextWindow=65536`;Pi 把单次输出额度传给 llama.cpp,并可能按剩余 context 缩小.
Service 的 `--ctx-size 65536 --kv-unified` 表示 inference slots 共享 KV capacity,
不代表每任务可累计使用 65536 tokens.Cloud 的单次输出设置由固定 Pi model registry 和
provider adapter 决定,与本地 llama.cpp service 无关.
2026-09-03 只读核对 MSI/395 的运行 Agent image:两者 `pi-ai 0.84.4` 的 Flash registry
均声明 `maxTokens=384000`,`contextWindow=1000000`.Adapter 默认使用 model.maxTokens,
并按估算剩余 context 减去 4096 safety tokens 后缩小,通过 `max_tokens` 发送给 provider.
这些是客户端单次请求上限,不是本地 service 参数或每任务累计额度;服务端仍会执行自身限制.

Cloud-Local 的 `execute_local` 每次向同一个持续 Qwen session 下发完整阶段,Local 并发固定为 1.
Cloud 开放 `read/ls/find/grep`,Local 使用七个环境工具,产物和详细 evidence 直接写入 task filesystem.
Local 独立调用 `report_stage` 后交回控制权,Cloud 按文件引用检查和继续调度.
不设置固定阶段数或单次 repair 限制,所有阶段受同一个 deadline 约束.持续 session 启用 Pi auto-compaction,
但不保证 serving KV cache 保留.子角色不加载 parent coordinator,不能递归委派.
Local-Cloud 允许零次求助,不设 consultation 次数上限或次数上限配置.Cloud 只有 `read/ls/find/grep/submit_help`,
候选文件通过 LC MCP 写入 task node 内独立协作目录,由 Local 应用并检查.同一 issue 追问复用 session,
必须引用 issue/consultation IDs,已采取动作和新 evidence;新 issue 关闭旧 session 并 fresh start.
每个 attempt 只保留一个 Cloud session,求助串行执行并共用 deadline.触发原因和 evidence 真实性仍需通过轨迹审计和实际实验评估.

## Quick Start

从 repository root 设置 local endpoint 和 cloud credential,然后对表中每个 declaration 使用同一 workload:

```bash
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello-two-node/task.yaml \
  --agent agents/lc/agent.yaml --timeout 7200 --build
```

首次使用修改后的配置前重建相应 Agent image;复用 Agent service 时也需使用新 image/configuration.
`read-hello-two-node-subagents` 强制 exactly-two children,仅适合旧 mechanism contract,
不能作为四种 organization 的共同 correctness workload.

## Interpretation And Reproducibility

本组同时改变 model placement 和 coordination policy,比较的是四种完整 organization,
不能单独归因于 placement 或 agent 数量.固定 task queue,重复次数,session concurrency,服务参数,
模型版本和 reasoning settings,报告成功率,latency,throughput,energy,实际 local/cloud tokens,
child 数量,CL stage 数量和 LC consultation 次数.需要 placement-only 结论时另做固定 policy 的消融.
按需策略可能零委派,不要求每个 Local-Cloud attempt 都产生 child.

正式发布目录只包含上述四种独立 architecture.CUDA 和 Vulkan 只区分 serving backend,不构成额外 organization.
历史 Pro/c16 数据保留当时的 model 和 policy,不得重新标成 Flash 新架构结果.
旧 CL 多 Worker 结果也不能标为当前持续 Executor;当前 policy identity 为 `cloud-planner-local-executor`.
旧 LC 无工具 Advisor 结果不能标为当前 Cloud Specialist;当前 policy identity 为 `local-executor-cloud-specialist`.
Architecture 合理性不等于已证明性能优势;limits 是起始设置,应仅在 development tasks 上调参.

## Contracts

- [Cloud Planner And Local Executor](../agents/cl/prompts/README.md):只读规划,持续 session 和阶段交接.
- [Local Executor And Cloud Specialist](../agents/lc/prompts/README.md):按需求助,issue session 和候选文件交付.
- [Pi Runtime](../runtime/pi/README.md):公共预算实现,credentials 和 provider.

