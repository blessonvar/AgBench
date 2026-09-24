# Four Agent Organizations

Names list parent placement before child placement. The included profile selects
`local/Qwen3.8-27B-UD-Q6_K_L` and `deepseek/deepseek-v4-flash`, with explicit Local `medium` and
Cloud `high` thinking across organizations. Profiles can replace these models; see [Configuration](CONFIGURATION.md).
The recorded Flash default was made explicit for the matrix, not left to future provider defaults.

| Organization | Declaration | Roles |
| --- | --- | --- |
| Single-Local | [SL](../agents/sl/agent.yaml) | One Local Agent performs the entire task |
| Single-Cloud | [SC](../agents/sc/agent.yaml) | One Cloud Agent performs the entire task |
| Cloud-Local | [CL](../agents/cl/agent.yaml) | Read-only Cloud Planner and one persistent Local Executor |
| Local-Cloud | [LC](../agents/lc/agent.yaml) | Local execution/checks, optional consultation, mandatory review on explicit triggers |

## Common Limits

Formal runs pass `--timeout 7200`. There is no cumulative task/cloud token cap. Singles use the Runner
deadline without an extra budget extension. Hybrid policies additionally use
`PI_AGENT_TIMEOUT_SECONDS=7200` from the first turn, including child startup/execution; the earlier
deadline wins. Budget helpers retain opt-in limits for separate experiments but formal declarations
do not set them. Accounting includes parent/child input, output, cache read/write; missing usage from
interrupted requests can leave incomplete totals. Organization-budget events do not replace raw-event metrics.

Per-request limits still apply. The included Local profile declares context 65536 and output 8192;
Pi may reduce output for remaining context. A unified serving KV pool is shared across slots, not a
task cumulative-token allowance. Backend pool defaults are in Configuration. Cloud request limits
come from the pinned Pi registry/adapter and provider. A 2026-09-03 image inspection recorded Flash
registry context 1000000 and output 384000 in pi-ai 0.84.4, with adapter context estimation and a 4096-token
safety margin. These are historical client limits, not a guarantee of provider acceptance or current images.

## Hybrid Policies

CL assigns full stages through `execute_local` to one sequential, persistent session with native
compaction. Cloud uses `read/ls/find/grep`; Local uses seven task tools and an exclusive `report_stage`
handoff with task-file references. There is no stage-count or repair-count limit. No recursive delegation
or cross-task sessions are allowed; KV retention is not guaranteed.

LC `review-v7` opens task tools and `consult_cloud/run_check/report_check` immediately. Manual requests
require only `question`; optional context and references are allowed before any Local failure. Cloud
has `read/ls/find/grep/submit_help`; candidate files go to a separate task-node collaboration directory
for Local to inspect/apply. One Cloud session is reused within the task, consultations are sequential,
and follow-ups validate current issue/latest consultation IDs. Closed failed sessions can be replaced
through new manual issues. Without a review trigger or voluntary consultation, zero Cloud calls are valid.

Every Local `stopReason: length` triggers review. `run_check` uses MCP bash and reviews `isError` results;
exit-zero semantic failures require explicit `report_check(status: failed)`. Exploration errors are not
automatically checks, and cancellation/transport failures are not completed checks. A passed command
does not prove semantic correctness. Review reuses Cloud history and incremental evidence; length review
can overlap native compaction but Local resumes only after both complete. Failed-check review rejects
remaining same-batch tools. Mandatory-review failure ends Local. No final approval gate exists.
Deadlines, normal thinking, per-response limits, and usage accounting remain unchanged. Private verifiers
are never exposed.

## Quick Start

```bash
umask 0002
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello-two-node/task.yaml --agent agents/lc/agent.yaml --timeout 7200 --build
```

Prepare models/services and rebuild changed Agent/MCP images first. Recreate service containers to match.
The exactly-two-child development fixture targets a custom legacy mechanism, not a common correctness
task for all four organizations.

## Interpretation And Reproducibility

Organizations jointly change placement and coordination; results cannot isolate placement or Agent
count without controlled-policy ablations. Fix queue, repeats, concurrency, serving settings, model
versions, and thinking. Report rewards/success, latency, throughput, energy, actual local/cloud tokens,
child/stage/consultation counts, and failures. Tune on development tasks only.

Preserve historical model/policy identities: Pro/c16 is not Flash; multi-worker CL is not the persistent
`cloud-planner-local-executor`; tool-free LC is not `local-executor-cloud-specialist`. `decision-v4`
and `review-v7` differ. Save source/image/prompt/configuration snapshots for each policy. LC metadata
records phase/trigger/review and issue/consultation IDs, with full child/check evidence in events.
Architecture plausibility alone does not establish a performance advantage. CUDA/Vulkan are serving
backends, not additional organizations.

## Contracts

- [CL Protocol](../agents/cl/prompts/README.md): stage ownership and persistent handoff.
- [LC Protocol](../agents/lc/prompts/README.md): consultation, review, checks, and candidate files.
- [Pi Runtime](../runtime/pi/README.md): transport, credentials, provider, and budgets.
