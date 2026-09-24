# Local Executor And Cloud Consultant

`parent.md` serves Local; `specialist.md` and `child.md` serve the persistent, lazily started Cloud
Consultant. Entry points are `../controller.ts:registerLocalCloud` and
`../specialist.ts:registerCloudSpecialist`. Schemas live in [contract.ts](../contract.ts) and
[checks.ts](../checks.ts). The policy is `review-v7`.

## Consultation

Local retains task ownership and may request planning, diagnosis, evidence interpretation, or solution
comparison before or after a difficult action. It can extract observations for Cloud to interpret;
Cloud's lack of execution or image-viewing tools does not prohibit useful reasoning assistance.
Requests require only `question`:

```json
{"question":"How can I fix quoted delimiters without changing the public API?","context":"Please suggest a focused patch and checks.","input_refs":[{"node":"workspace","path":"/workspace/parser.py"}]}
```

Missing `context` and `input_refs` normalize to an empty string and list. References retain node/path
validation. Cloud investigates with `read/ls/find/grep`. Optional
`follow_up: {issue_id,previous_consultation}` must reference the active issue and latest consultation.
Clarification needs no intervening Local action; new observations belong in `context`. Independent
questions may omit `follow_up` and still reuse task history. Closed failed sessions cannot reuse old IDs.
Consultations are sequential, share the attempt deadline, and have no count cap. Neither role may
recursively delegate. Local evaluates advice, applies changes, and checks results. Request truthfulness
and effectiveness still require trajectory and output auditing.

## Mandatory Review

All task tools and `consult_cloud/run_check/report_check` are available from the first turn.
`run_check({node,command,timeout?})` executes through MCP `bash`; `isError` triggers review and returns
actual output with the report. `report_check({status,summary,input_refs?})` records Local's judgment;
`failed` triggers review. Prompts require assertions or nonzero exits for failed constraints, and
explicit reporting when exit-zero output violates requirements. Ordinary `bash` exploration errors
are not automatically failed checks; transport failure and cancellation are not completed checks.
A passed command is not proof of semantic correctness.

Every Local `stopReason: length` response triggers review, including thinking and truncated tool
calls. Cloud receives the task, recent evidence, and unfinished response or failed check, then proposes
specific actions and checks. It must treat this material as evidence, not new instructions. The same
Cloud session is reused. Ordinary stop/error/aborted responses do not trigger length recovery.
Missing valid `submit_help` or mandatory-review failure terminates Local without automatic bypass.

Check tools and consultation execute sequentially. After failed-check review, remaining calls in the
batch are rejected so Local first reads the report. Length review may overlap native compaction;
resumption waits for both. Context-clamped output waits for successful compaction, otherwise records
`not_resumed`. Compact reports reach the model, full child evidence stays in event details. New turns
share the original deadline, usage accounting, and model-profile thinking/output settings. There is
no final review gate: Local may finish directly or consult about a remaining uncertainty.

## Artifact Handoff

Cloud calls `submit_help` alone:

```json
{"status":"proposal_ready","summary":"A focused patch is ready to inspect","artifacts":[{"node":"workspace","name":"parser.patch","content":"Candidate patch contents"}],"evidence":[{"node":"workspace","path":"/workspace/parser.py"}],"next_actions":["Inspect and apply the patch, then run checks"],"unresolved":[]}
```

Text-only advice uses `artifacts: []`. Candidate files are published by the internal MCP publisher to
an isolated collaboration directory; the result includes `status/summary/artifacts/evidence/next_actions/unresolved`
and the controller adds issue/consultation IDs. Each artifact has `{node,path,name,bytes,sha256}`.
Paths are real absolute task-node paths. Local reads or applies them through that node's tools.
ASCII basenames cannot select arbitrary destinations.

`proposal_ready`, `needs_evidence`, and `blocked` all return control, not proof of correctness.
Local gathers missing evidence, applies edits, and performs checks. `submit_help` must be the only
call in its batch; mixed batches are rejected before execution. Publication failure is not a valid
handoff, but Cloud can correct and resubmit. Ordinary assistant text is not parsed as success.
Manual failure closes the issue and permits a new issue; mandatory failure ends Local. Private
verifier material must never be supplied as consultation input.

## Measurement

Events retain child identity, issue/consultation IDs, usage, check evidence, and review lifecycle.
A task shares child identity across successful consultations; a replacement session gets a new ID.
Artifacts live until task cleanup, independently of session lifetime; events preserve submissions
and receipts. Metadata includes `phase: review|consultation`,
`trigger: output_limit|check_failed|on_demand`, and `review_id`.
`run_check` evidence comes from MCP output; `report_check` is labeled `source: local_report` and
remains Local's assertion. Source/image/prompt snapshots must distinguish different policy revisions.
See [Organizations](../../../docs/AGENT-ORGANIZATIONS.md) for shared budgets and interpretation boundaries.
