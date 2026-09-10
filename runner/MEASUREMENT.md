# AgBench Measurement Contract

本文档定义 AgBench Runner 如何观察一次 benchmark attempt,以及如何从 observation log 派生 V1 metrics.

Measurement contract 只定义可观测事实和 metric semantics,不定义 Agent implementation.

Experiment-level CPU,memory,disk和GPU measurement由container resource collector独立完成.其raw records,scope labels和aggregation semantics见
[`src/agbench_runner/resources/README.md`](src/agbench_runner/resources/README.md).

## Measurement Layers

AgBench measurement 分为三层:

```text
Raw observations
    ↓
Derived spans
    ↓
Benchmark metrics
```

`events.jsonl` 保存 raw observations.

Derived spans 和 metrics 可以从 `events.jsonl` 重新生成.Collector 不在 event collection 阶段修改 Pi event semantics 或计算聚合指标.

## Observation Record

每个 observation 在 `events.jsonl` 中占一行,使用以下 envelope:

```json
{
  "schema_version": 1,
  "attempt_id": "read-hello-001",
  "sequence": 1,
  "source": {
    "kind": "pi_rpc_stdout",
    "agent_id": "root",
    "parent_agent_id": null,
    "parent_tool_call_id": null
  },
  "observed_at": "2026-08-29T12:34:56.123456Z",
  "observed_at_unix_ns": 1788006896123456000,
  "observed_at_monotonic_ns": 4827123456789,
  "event": {
    "type": "agent_start"
  }
}
```

### `schema_version`

Observation envelope schema version.

V1 固定为:

```json
"schema_version": 1
```

### `attempt_id`

当前 benchmark attempt 的稳定 ID.

同一个 `events.jsonl` 中的所有 records 必须具有相同 `attempt_id`.

### `sequence`

Collector 分配的全局递增整数,从 `1` 开始.

`sequence` 表示 observation 写入顺序.当 timestamps 相同或非常接近时,仍使用 `sequence` 确定顺序.

### `source`

Observation source identity.

`kind` V1 支持:

```text
runner
pi_rpc_stdout
pi_rpc_stderr
pi_subagent
```

Root Agent 使用:

```json
{
  "kind": "pi_rpc_stdout",
  "agent_id": "root",
  "parent_agent_id": null,
  "parent_tool_call_id": null
}
```

Runner lifecycle event 使用:

```json
{
  "kind": "runner",
  "agent_id": null,
  "parent_agent_id": null,
  "parent_tool_call_id": null
}
```

Subagent 使用:

```json
{
  "kind": "pi_subagent",
  "agent_id": "root/call_subagent_01/1",
  "parent_agent_id": "root",
  "parent_tool_call_id": "call_subagent_01"
}
```

Subagent `agent_id` 使用 `root/<parent_tool_call_id>/<one-based-child-ordinal>`.
同一个 parent tool call 内的 children 通过 ordinal 区分.

### `observed_at`

Collector wall clock 的 RFC 3339 UTC representation.

它用于:

- 人类检查 attempt timeline.
- 和 Docker、provider 或 resource monitor logs 对齐.
- 跨 process observation correlation.

它不得用于计算 duration.

### `observed_at_unix_ns`

Collector wall clock:

```python
time.time_ns()
```

它提供适合机器处理的 absolute timestamp.

它不得用于计算 benchmark latency,因为 wall clock 可能被 NTP 或系统管理员调整.

### `observed_at_monotonic_ns`

Collector monotonic clock:

```python
time.monotonic_ns()
```

所有 duration 必须使用这个字段计算:

```text
duration_ms =
    (end_monotonic_ns - start_monotonic_ns)
    / 1,000,000
```

Monotonic timestamp 只在产生它的 Runner process 内有意义,不得直接比较不同 attempts 的 absolute value.

### `event`

对于 Pi RPC stdout 和 Subagent child transport,该字段完整保留解析后的原始 JSON object.

Collector 不得:

- 删除未知字段.
- 重命名 Pi event type.
- 修改 message usage.
- 重排 events.
- 用 aggregate record 替代原始 lifecycle events.

Runner 自己产生的 lifecycle event 也放在该字段中.

## Timestamp Capture

Collector 从 Pi stdout 或 dedicated subagent FD 读取一行后,必须立即获取 timestamp:

```python
line = await event_stream.readline()

observed_at_monotonic_ns = time.monotonic_ns()
observed_at_unix_ns = time.time_ns()
```

Timestamp capture 必须发生在以下操作之前:

- JSON parsing.
- Event validation.
- Metrics calculation.
- JSONL serialization.
- Disk write.

因此 timestamp 表示:

```text
collector-observed event arrival time
```

它不表示 provider 内部的精确 event time.

## Subagent Event Transport

Runner 为每个 Agent process 创建一个 OS-assigned dedicated pipe,并只把 write FD 传给
Parent Pi process:

```text
AGBENCH_SUBAGENT_EVENT_FD=<inherited-write-fd>
```

Parent subagent extension 分别读取每个 Child Pi 的 stdout JSONL,添加 ancestry 和
`child_sequence`,再通过一个 shared serialized writer 将 frames 写入该 FD.Runner 持续读取
read FD,在每个完整 frame 到达后捕获 observation timestamp,并使用唯一 `EventWriter` 写入
`events.jsonl`.

Transport frame 使用 JSONL:

```json
{
  "schema_version": 1,
  "agent_id": "root/call_subagent_01/1",
  "parent_agent_id": "root",
  "parent_tool_call_id": "call_subagent_01",
  "child_sequence": 1,
  "event": {
    "type": "agent_start"
  }
}
```

`child_sequence` 必须在每个 `agent_id` 内从 `1` 连续递增,用于检测 frame loss 或
reordering.Collector 验证后保存原始 `event`,不把 transport fields 注入 Pi event.

Extension 产生以下 process lifecycle observations:

```text
agbench.subagent_spawn_start
agbench.subagent_process_started
agbench.subagent_process_error
agbench.subagent_process_exit
agbench.subagent_protocol_error
process.stderr
```

Child Pi stdout 中具有合法 `type` 的 events 必须全部转发.未知 event type 也必须保留.
Malformed frame,invalid ancestry 或 non-contiguous `child_sequence` 必须产生
`runner.protocol_error`,并使 attempt execution 失败.

Root stdout 和 subagent FD 是独立 OS pipes.Global `sequence` 表示 Runner 的实际 observation
顺序,不得单独用于推断跨 process causal order.Parent-child causality 使用
`parent_tool_call_id` 和 per-source lifecycle 判断.

## Runner Lifecycle Events

Runner 应产生以下 lifecycle events:

```text
runner.attempt_start
runner.image_build_start
runner.image_build_end
runner.container_start
runner.container_end
runner.agent_process_spawn_start
runner.agent_process_spawn_end
runner.rpc_ready
runner.prompt_send_start
runner.prompt_send_end
runner.verifier_start
runner.verifier_end
runner.cleanup_start
runner.cleanup_end
runner.attempt_end
runner.failure
```

Node-specific lifecycle event 应包含 `node_id`.

例如:

```json
{
  "type": "runner.container_start",
  "node_id": "workspace",
  "container": "agbench-read-hello-001-workspace"
}
```

Runner lifecycle event 使用与 Pi events 相同的 observation envelope 和 clock.

## Task Execution Boundary

V1 Agent execution latency 的起点是:

```text
runner.prompt_send_end
```

该 event 必须在 prompt JSON 已完整写入 Pi stdin 且 `drain()` 完成后产生.

终点是:

```text
agent_settled
```

`agent_end` 不作为终点,因为其后仍可能发生:

- Automatic retry.
- Compaction retry.
- Queued continuation.

Primary metric:

```text
agent_execution_ms =
    agent_settled.monotonic_ns
    - runner.prompt_send_end.monotonic_ns
```

## Attempt Boundary

完整 attempt 的起点是:

```text
runner.attempt_start
```

终点是:

```text
runner.attempt_end
```

`runner.attempt_end` 必须在 cleanup 完成后产生.

```text
attempt_wall_ms =
    runner.attempt_end.monotonic_ns
    - runner.attempt_start.monotonic_ns
```

Image build、container startup 和 cleanup 不进入 `agent_execution_ms`,但进入 `attempt_wall_ms`.

## Pi Event Collection

Collector 应保存 root 和 children 的全部合法 Pi events,包括但不限于:

```text
response
agent_start
agent_end
agent_settled
turn_start
turn_end
message_start
message_update
message_end
tool_execution_start
tool_execution_update
tool_execution_end
queue_update
compaction_start
compaction_end
auto_retry_start
auto_retry_end
summarization_retry_scheduled
summarization_retry_attempt_start
summarization_retry_finished
extension_error
```

Collector 必须保留未知但合法的 JSON events.Metrics implementation 可以忽略未知 event type,但应记录 anomaly.

Malformed stdout line 不得被伪装成正常 Pi event.Collector 应生成:

```json
{
  "type": "runner.protocol_error",
  "raw_line": "original invalid line"
}
```

并将 attempt 标记为 protocol failure.

Pi stderr 应保存为 `pi-stderr.log`,并可同时产生 `pi_rpc_stderr` observation.

## V1 Primary Metrics

### Correctness

```text
reward
```

由 workload Verifier 产生.Runner 不得修改或重新解释 reward.

### Agent execution latency

```text
agent_execution_ms
```

定义:

```text
runner.prompt_send_end → agent_settled
```

### Attempt wall time

```text
attempt_wall_ms
```

定义:

```text
runner.attempt_start → runner.attempt_end
```

### Token usage

Token usage 只从以下 event 累加:

```text
message_end
where message.role == assistant
```

记录:

```text
uncached_input_tokens
output_tokens
reasoning_tokens
cached_input_tokens
cache_write_tokens
total_tokens
prompt_tokens
cache_hit_ratio
```

不得再次从以下重复位置累加:

```text
turn_end.message
agent_end.messages
message_update.usage
```

Provider 未提供的 usage 字段记录为 `null`,不记录为 `0`.

### Cost

```text
cost.amount
cost.currency
cost.source
cost.complete
```

Pi根据model metadata中的per-million-token rates计算cost.Pi 0.84.1将该值定义为USD estimate.

`local`明确使用zero rates,记录`0 USD`和`source: local_zero`.其他Pi providers记录
`source: pi_estimated_usd`.Usage或pricing metadata缺失时记录`amount: null`和`complete: false`,
不得伪装为zero cost.

### Counts

V1 记录:

```text
turn_count
tool_call_count
tool_error_count
agent_count
retry_count
compaction_count
extension_error_count
```

`agent_count` 按唯一 `agent_id` 计算,不能用 `agent_start` 数量代替,因为 retry 可能产生多个 low-level Agent runs.

## V1 Diagnostic Metrics

### Time to first output

```text
time_to_first_output_ms
```

定义:

```text
runner.prompt_send_end
    →
first assistant message_update block start or delta
```

可接受的 first output event 包括:

```text
thinking_start
thinking_delta
text_start
text_delta
toolcall_start
toolcall_delta
```

### Time to first text

```text
time_to_first_text_ms
```

定义:

```text
runner.prompt_send_end
    →
first text_delta
```

如果 Agent 最终只产生 tool call 而没有 text,该 metric 为 `null`.

### Observed LLM turn time

```text
observed_llm_turn_ms
```

每个 turn 定义为:

```text
turn_start
    →
assistant message_end
```

它可能包括:

- Context preparation.
- Provider request latency.
- First-token latency.
- Thinking streaming.
- Text streaming.
- Tool-call generation.

它不是精确的 provider inference time.

### Turn wall time

```text
turn_wall_ms
```

定义:

```text
turn_start → turn_end
```

它包括当前 assistant response 和该 turn 中产生的 tool execution.

### Thinking stream time

```text
thinking_stream_ms
```

定义:

```text
thinking_start → thinking_end
```

它只表示 thinking block 在 RPC stream 中可见的持续时间,不表示完整 reasoning compute time.

### Action generation time

每个 tool call 可以记录:

```text
action_ready_ms =
    toolcall_end - turn_start
```

它表示该 action 从 turn 开始到完整 tool call 可执行的 collector-observed time.

### Tool dispatch time

```text
tool_dispatch_ms =
    tool_execution_start - toolcall_end
```

它表示 tool call 完成到 Pi 开始执行 tool 的间隔.

### Tool execution time

每个 tool call 使用 `toolCallId` 配对:

```text
tool_execution_ms =
    tool_execution_end - tool_execution_start
```

### Tool aggregate time

记录:

```text
tool_execution_sum_ms
tool_active_union_ms
max_tool_concurrency
```

其中:

- `tool_execution_sum_ms`:所有 tool duration 之和.
- `tool_active_union_ms`:至少一个 tool 正在运行的 wall time union.
- `max_tool_concurrency`:同时运行的 tool 数量峰值.

辅助指标:

```text
tool_parallelism_factor =
    tool_execution_sum_ms
    / tool_active_union_ms
```

该指标只描述 execution overlap,不解释为 speedup.

## Node-level Tool Metrics

Agent tool name 等于 MCP tool name.Node selection 记录在 required `node` argument 和 adapter result
details 中:

```text
read(node="node_1",path="hello-1.md")
```

Pi MCP extension result details 还应提供:

```text
nodeId
nodeDescription
mcpToolName
agentToolName
```

Metrics 可以按 `nodeId` 聚合:

```text
tool_call_count
tool_error_count
tool_execution_sum_ms
tool_active_union_ms
```

## Pairing Rules

Event pairing 优先使用稳定 identity:

```text
toolCallId
agent_id
turn order
contentIndex
```

禁止仅根据 event type 查找最近 event 并假定一定配对.

如果 span 缺少 start 或 end:

```json
{
  "duration_ms": null,
  "status": "incomplete"
}
```

同时在 metrics 中加入 anomaly.

不完整 span 不得按 `0 ms` 处理.

## Overlap Rules

以下数值通常不能直接相加:

```text
observed_llm_turn_ms
tool_execution_sum_ms
turn_wall_ms
agent_execution_ms
```

原因包括:

- Parallel tools.
- Nested Agents.
- Streaming overlap.
- Collector scheduling.
- Retry 和 compaction.

Metrics report 必须保留各自定义,不能声称它们构成严格 additive decomposition.

## Output Artifacts

Measurement 相关 artifacts:

```text
.agbench/runs/<attempt_id>/
├── events.jsonl
├── pi-stderr.log
├── protocol-errors.jsonl
└── metrics.json
```

`events.jsonl` 是 observation source of truth.

`metrics.json` 是可从 `events.jsonl` 重新生成的 derived artifact.

## V1 Exclusions

V1 暂不测量:

- 精确 provider internal inference time.
- CPU energy.
- Network bytes.
- 精确per-request local model queue time.
- 推断式 dependency graph.
- 单一 composite efficiency score.

Experiment-level resource collector已经测量GPU energy,peak GPU memory,llama.cpp aggregate queue depth,
cache behavior和serving throughput.这些records独立于attempt observation envelope.

## Comparison Rules

比较不同 Agent organization 时必须同时报告:

```text
reward or success rate
agent_execution_ms
token usage
USD cost及其source
tool and turn counts
failure count
```

不能只报告成功 attempts 的 latency 而隐藏 failure rate.

Cold-start 和 warm-run 应分开统计.

同一 configuration 应执行多次,至少报告:

```text
sample count
median
p90 or p95
confidence interval
```

不同 configurations 的执行顺序应随机化,避免 machine load 和 provider load 的时间趋势形成系统性偏差.
