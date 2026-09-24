# Local-Cloud

The Local Executor owns planning, execution, checks, and final delivery. It may consult a read-only
Cloud Consultant at any time for reasoning, diagnosis, evidence interpretation, or candidate code.
The formal policy is `review-v7`, selected by `agents/lc/agent.yaml`. It automatically requests Cloud
review after Local output reaches its limit or an explicit execution check fails. There is no final
review or Cloud approval gate. Prompts encourage consultation when uncertain, while allowing routine,
well-supported work to proceed locally.

## Quick Start

Configure the local service and cloud credentials through the device env and model profile:

```bash
umask 0002
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/lc/agent.yaml --timeout 7200 --build
```

## Contract

`agent.yaml` selects the parent `local` and child `cloud` roles. Models, thinking, and compatibility
come from [Model Profiles](../../models/README.md). Consultations have no count or cumulative token
cap; all work shares the attempt deadline, normally 7200 seconds.

Local has seven task tools plus `consult_cloud`, `run_check`, and `report_check` from the first turn.
Cloud has only `read/ls/find/grep/submit_help`. The extension registers both check tools: `run_check`
executes a task-node command through MCP `bash`, while `report_check` records Local's interpretation.
The [MCP bundle](mcp/README.md) also exposes the internal artifact publisher, blocked from direct model
access by role guards. Artifacts are created in the task container, not the Agent cwd, and are not
automatically applied to task outputs. Workspace cwd is not an additional filesystem sandbox.

## Implementation

`extension.ts` loads the local controller, specialist, and prompts. `controller.ts:registerLocalCloud`
owns consultation, review, and handoff; `specialist.ts:registerCloudSpecialist` owns Cloud permissions
and `submit_help`. `contract.ts` defines consultation and report schemas, `checks.ts` implements
`RunCheckParameters/runCheck`, and `artifacts.ts:publishHelpArtifacts` routes publication to task nodes.
Shared [Pi Runtime](../../runtime/pi/README.md) provides `createPersistentChild` transport only.
To copy the architecture, update YAML IDs/paths, package and image names, MCP Dockerfile COPY/filter
paths, and measurement identity. No shared policy registration is required.

Cloud starts on the first consultation or mandatory review. Manual requests require only `question`;
`context` and `input_refs` are optional. The same task reuses Cloud context across independent issues
and reviews. Optional `follow_up` must name the current issue and latest consultation. The first
request includes task instructions; later requests send new tool evidence. Clarification needs no
new Local action. Failed sessions close; a new manual issue may start a new session with evidence.
Cloud uses native Pi compaction. Context never crosses tasks.

## Review And Recovery

Every Local assistant `stopReason: length` triggers review, including thinking, text, and tool-call
responses. Review starts asynchronously at `turn_end`, capturing the unfinished response and new
evidence while native Local compaction may run. A full output-limit response queues delivery at
`agent_end`; a context-clamped response waits for successful `session_compact`. Delivery waits for
Cloud handoff so the next Local request follows both review and any required compaction.
If compaction fails, has no compressible history, or is disabled, context-clamped recovery follows
native termination, cancels undelivered review, and records `not_resumed`; it does not repeatedly
bypass failure. Ordinary errors and aborted responses do not trigger length recovery.

Truncated tool calls are removed through public `message_end` replacement to leave the tool loop.
Usage is preserved; the original calls are separately audited. Native compaction usage is recorded.
`run_check` treats MCP `bash` `isError` as a failed check and completes review before returning.
Exit-zero semantic failures require `report_check(status: failed)`. Ordinary exploratory `bash`
errors do not automatically count as failed checks. Transport failures and cancellation are not
completed checks. `passed` reports execution without an error, not proven semantic correctness;
evidence auditing is still necessary.

`consult_cloud`, `run_check`, and `report_check` make their tool batch sequential. After a failed
check's mandatory review, guards reject remaining calls in the batch; Local reads the report and
chooses its next action in a new turn. Missing handoff, failure, or cancellation during mandatory
review terminates Local rather than skipping review. Without a trigger, zero Cloud calls are valid.
New turns are accounted normally and share the original deadline and model-profile thinking/output settings.
Local can deliver directly after its checks, or consult again if a specific uncertainty remains.
Private verifiers are never exposed.

## Evidence And Lifecycle

`agbench.lc.review` records started/finished lifecycle, review ID, and trigger. Consultation metadata
includes `phase`, `trigger`, `review_id`, `issue_id`, `consultation_id`, and
`consultation_policy: review-v7`. Length reviews use a custom message; failed checks return review
through their tool result. Models receive concise reports; full child details and check evidence
remain in events.

Stderr `agbench.lc.truncated_response` events retain removed tool calls, content indices, and original
provider/model/response ID/timestamp/usage. They do not create a second billable assistant response.
Raw `message_update` preserves streaming content; final `message_end` contains the filtered content.
Cloud still receives the full original response. No tool execution or provider error is fabricated.

At most one Cloud session and one consultation are active per attempt. Local waits during consultation,
but background processes or external data may still change; files are not snapshots. End/cancellation
cleans up children. Valid `submit_help` preserves its tool result and returns control. Manual failure
closes the issue and allows a new one; mandatory-review failure ends Local execution.

Artifacts outlive Cloud sessions within an attempt, but their paths expire with task container cleanup.
Original submissions and publication receipts remain in events. `proposal_ready` means a candidate
was delivered, not that checks or the verifier passed. Message lengths, reference counts, artifact
counts, filename lengths, and content sizes are prompt guidance, not schema/runtime size caps.
Structure, node/path boundaries, ASCII basenames, uniqueness, and byte/hash receipts remain validated;
actual writes remain subject to filesystem limits.

See [Protocol](prompts/README.md) and [Integration Tests](../../tests/integration/agents/lc/README.md).
