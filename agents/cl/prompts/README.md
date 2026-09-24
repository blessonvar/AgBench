# Cloud Planner And Local Executor

`parent.md` serves Cloud; `worker.md` and `child.md` serve the same persistent Local session.
Entry points are `../controller.ts:registerCloudLocal` and `../executor.ts`; schemas are in
[contract.ts](../contract.ts).

## Stage Handoff

Cloud inspects inputs with read-only tools and assigns a complete stage:

```json
{"goal":"Convert the input","input_refs":[{"node":"workspace","path":"/workspace/input.csv"}],"instructions":"Reuse existing scripts and preserve inputs","output_contract":"Write /workspace/output.json and record field and row checks in /workspace/check.log"}
```

Local performs the stage, saves artifacts and evidence, and calls `report_stage` alone:

```json
{"status":"completed","summary":"Conversion and row checks completed","artifacts":[{"node":"workspace","path":"/workspace/output.json"}],"evidence":[{"node":"workspace","path":"/workspace/check.log"}],"unresolved":[]}
```

Statuses `completed`, `blocked`, and `needs_decision` all return control to Cloud. They describe the
stage, not final task correctness. Observation-only stages may return empty references. References
validate the node and absolute POSIX path, not file existence or correctness. Cloud may read original
files and continue the same Local session with a revised stage.

## Invariants

Cloud has `read/ls/find/grep/execute_local`; Local has seven task tools and `report_stage`.
Mixed report batches are rejected before execution. Valid handoff uses Pi's native stop mechanism
and waits for `agent_settled`, including compaction. Missing reports, invalid markers, or process
failures cannot become success by parsing ordinary assistant text.

The attempt shares one deadline without a cumulative token cap. Recursive delegation and parallel
Local stages are prohibited. Concise reports are prompt guidance; details belong in files. Private
verifiers and ground truth remain inaccessible. A stable child identity spans stages, with each
stage linked to its parent tool call.
