# Artifacts

## Attempt

`attempt.json` records status; `events.jsonl` contains root/child events; `metrics.json` derives timing,
usage, and cost; `final-response.txt` holds the answer; `verifier/` stores reward and logs. A completed
attempt with reward zero is a correctness failure, while `failed` denotes execution/protocol failure.
Rewards may include partial credit within `[0,1]`; `null` means no score. Do not collapse partial credit
into binary counts without an explicit reporting rule.

`mcp-deployment.json` records immutable MCP image ID, bundle path, command, and exact tools. The public
bundle is a read-only task mount outside the writable layer. Verifier semantics belong to the task;
never relax scoring to fix infrastructure failures.

CL stages share child identity and retain current `parent_tool_call_id`; stage-start events and tool
results contain `stage_id`. `execute_local` returns references, not Host exports. Artifact collection
still follows the task/verifier contract. `parent_tool_call_ids` includes all stage links; the legacy
singular field retains the first. `execution_ms/session_active_ms` sum active `agent_start` to
`agent_settled` intervals, excluding idle waits for Cloud; `process_wall_ms` includes those waits.
Compaction timing/usage is recorded separately and contributes to totals without fabricating assistant
turns. Model/provider identity comes from session spawn or recent assistant events.
`compaction_active_union_ms` is separate from observable assistant-turn LLM timing.

## Experiment

`queue.json` fixes order/hash; `schedule.jsonl` records terminal attempts; `experiment.json` and
`CONFIGURATION.md` retain run settings; `resources.jsonl` stores raw Host/container/serving observations.
`cache/mcp/` contains extracted public tools shared within the experiment, not task results.
Start the Runner with `umask 0002` so bundle roots are accessible to different task UIDs.
Runtime `mcp-nodes.json` contains connection metadata and remains private.

The collector does not generate resource summaries. External analysis/plotting consumers must retain
raw records. Writer fields are defined by `agbench_runner.resources.records` and the collector.
