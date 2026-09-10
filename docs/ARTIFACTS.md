# Artifacts

## Attempt

`attempt.json` 保存状态,`events.jsonl` 保存 root/child events,`metrics.json` 保存基本 timing,
usage 和 cost,`final-response.txt` 保存回答,`verifier/` 保存 reward 和 Verifier logs.
`completed` 与 reward=0 表示正常执行但答案不正确;`failed` 表示 execution 或 protocol failure.
`mcp-deployment.json` 保存本次 architecture MCP image ID,bundle path,command 和 exact tools.
工具包是 task container 的只读挂载,与任务产物分开;共享缓存不计入 writable layer.
Verifier semantics 由 task 定义,不能通过降低评分要求修复 runtime 问题.

CL 各阶段共用一个 child `agent_id`,每条 child event 保留当前 `parent_tool_call_id`,
`agbench.subagent_stage_start` 和工具结果记录 `stage_id`;`execute_local` 返回简短报告及 task node/path refs.
Refs 本身不是 host export,文件仍按既有 task artifact/Verifier contract 保存和导出.
Metrics 的 `parent_tool_call_ids` 列出全部阶段关联,旧单值字段保留首次关联.
`execution_ms`/`session_active_ms` 汇总各 `agent_start` 到 `agent_settled` 区间,不包含阶段间等待 Cloud 的时间;
`process_wall_ms` 包含 process 存活期间的等待.
`compactions` 独立记录压缩的时间和原始 usage,计入 token/cost totals,不伪造成 assistant turn.
压缩 model/provider 从同一 session 的 spawn 或最近 assistant event 确定;
`compaction_active_union_ms` 单列压缩 wall time,`llm_calls`/LLM turn timing 仍仅覆盖可观测的 assistant turns.

## Experiment

`queue.json` 固定输入顺序和 hash,`schedule.jsonl` 记录每个 terminal attempt,
`experiment.json` 与 `CONFIGURATION.md` 保存运行配置,`resources.jsonl` 保存原始 host/container/serving records.
Collector 不自动执行 resource summary.跨实验统计和绘图由仓库外消费者实现,不得覆盖原始 records.

详细 record fields 以 `agbench_runner.resources.records` writer 和对应 collector 实现为准.
