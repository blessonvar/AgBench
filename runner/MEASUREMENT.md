# AgBench Measurement Contract

This contract defines observable facts and derived metrics, not Agent implementation. Experiment-level
resource records are separate; see [Resources](src/agbench_runner/resources/README.md).

## Measurement Layers

Raw observations in `events.jsonl` produce derived spans and metrics. Preserve Pi event semantics;
aggregates must never replace raw observations.

## Observation Record

```json
{"schema_version":1,"attempt_id":"read-hello-001","sequence":1,"source":{"kind":"pi_rpc_stdout","agent_id":"root","parent_agent_id":null,"parent_tool_call_id":null},"observed_at":"2026-08-29T12:34:56.123456Z","observed_at_unix_ns":1788006896123456000,"observed_at_monotonic_ns":4827123456789,"event":{"type":"agent_start"}}
```

V1 uses schema version 1, a stable attempt ID, and a global sequence starting at 1. Sequence is observed
write order, including when timestamps tie. Source kinds are `runner`, `pi_rpc_stdout`, `pi_rpc_stderr`,
and `pi_subagent`. Root identity is `root`; Runner source Agent fields are null. Child identities use
`root/<parent_tool_call_id>/<one-based-child-ordinal>` and retain parent identity/call links.

Wall timestamps are UTC RFC 3339 and `time.time_ns()`, for correlation only. Durations use
`time.monotonic_ns()` differences divided by 1,000,000 for milliseconds. Do not compare absolute
monotonic values from unrelated clock domains. Capture both timestamps immediately after a complete
line/frame arrives, before parsing, validation, metric calculation, serialization, or disk writes.
These are collector arrival times, not exact provider timestamps.

`event` preserves the parsed JSON object, including unknown fields/types and original usage. Do not
rename types, reorder records, or substitute aggregates. Runner lifecycle events use the same envelope.

## Subagent Event Transport

The parent owns an inherited pipe exposed as `AGBENCH_SUBAGENT_EVENT_FD`. It reads child stdout,
adds ancestry and per-child sequence, and serializes frames through one writer. Container wrappers
forward the dedicated FD through framed stderr; the Runner timestamps and records complete frames.

```json
{"schema_version":1,"agent_id":"root/call_subagent_01/1","parent_agent_id":"root","parent_tool_call_id":"call_subagent_01","child_sequence":1,"event":{"type":"agent_start"}}
```

Child sequence starts at 1 and stays contiguous for each identity, including persistent stages.
Malformed frames, invalid ancestry, or missing sequence entries produce `runner.protocol_error` and
fail execution. Preserve unknown valid child events. Lifecycle observations include spawn, process
start/error/exit, protocol errors, and stderr. Root and child pipes are independent: global observation
order alone cannot prove cross-process causality; use ancestry and source lifecycle.

## Execution Boundaries

Agent execution starts at `runner.prompt_send_end`, after stdin write and drain, and ends at
`agent_settled`. `agent_end` may precede retries, compaction, or queued continuation and is not the
final boundary. Attempt wall time runs from `runner.attempt_start` through `runner.attempt_end` after
cleanup. Builds/startup/cleanup contribute to attempt wall time, not Agent execution time.

Preserve root and child response, agent, turn, message, tool, queue, compaction, retry, and extension
error events, including valid unknown types. Invalid stdout becomes a protocol failure, not a fabricated
Pi event. Stderr is diagnostic output. Metrics may ignore unknown types but should record anomalies.
Actual lifecycle names/fields are defined by the event-producing implementation.

## Primary Metrics

| Metric | Interpretation |
| --- | --- |
| `reward` | Task verifier output, including partial credit; never reinterpreted by Runner |
| `agent_execution_ms` | Prompt sent to settled |
| `attempt_wall_ms` | Attempt start through completed cleanup |
| Token usage | Uncached input, output, reasoning, cache read/write, total/prompt tokens, hit ratio |
| Cost | Amount, currency, source, and completeness |
| Counts | Turns, tool calls/errors, distinct Agents, retries, compactions, extension errors |

Count assistant usage once from `message_end`, never again from `turn_end.message`, `agent_end.messages`,
or streaming usage. Compaction usage is separately identified and included in totals without inventing
assistant turns. Missing provider usage is null, not zero. Count Agents by unique identity, not repeated
`agent_start` events. Persistent-stage active intervals exclude waits; process wall time includes them.

Pi estimates USD using model rates. Local models explicitly use zero rates (`local_zero`); cloud
providers use `pi_estimated_usd`. Missing usage/pricing yields null amount and incomplete cost, not zero.
These are estimates, not provider billing statements.

## Diagnostic Metrics

| Metric | Observed span |
| --- | --- |
| First output | Prompt sent to first thinking/text/tool-call start or delta |
| First text | Prompt sent to first text delta; null if none |
| LLM turn | `turn_start` to assistant `message_end` |
| Turn wall | `turn_start` to `turn_end`, including tools |
| Thinking stream | Visible thinking start to end |
| Action ready | Turn start to complete tool call |
| Tool dispatch | Complete tool call to tool execution start |
| Tool execution | Tool execution start to end, paired by `toolCallId` |

LLM turn time can include context preparation, request latency, and streaming; it is not precise
provider inference time. Thinking visibility is not full reasoning compute time. Report tool duration
sum, active-time union, and maximum concurrency separately. Sum/union is an overlap factor, not speedup.
Node-specific aggregates use required routing `node` and result details such as `nodeId`,
`nodeDescription`, `mcpToolName`, and `agentToolName`.

## Pairing And Overlap

Pair by stable tool-call/Agent identity, turn order, and content index. Never assume the nearest same-type
event matches. Missing endpoints yield null duration with `status: incomplete` and an anomaly, not zero.
Parallel tools, nested Agents, streaming, retries, compaction, and collector scheduling prevent a strict
additive decomposition of LLM, tool, turn, and Agent time.

## Output And Limits

`events.jsonl` is the source of truth; `metrics.json` is reproducible derived output. Protocol errors
and stderr remain diagnostic artifacts. V1 does not claim precise provider inference time, CPU energy,
per-request local queue attribution, inferred dependency graphs, or a composite efficiency score.
The separate resource collector records available device energy, memory, aggregate queue/cache/throughput,
and namespace network counters; these are not per-request measurements.

## Comparison Rules

Report reward/success, execution time, tokens, cost with source, tool/turn counts, and failures together.
Do not hide failures by reporting only successful latency. Distinguish cold and warm runs, repeat
configurations, report sample count, median, tail quantiles, and uncertainty, and randomize configuration
order to reduce time-varying host/provider effects. Partial-credit mean reward is not full-success rate.
