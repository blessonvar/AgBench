# Cloud-Local

A read-only Cloud Planner inspects the task and results, then drives one persistent Local Executor
through `execute_local`. Local completes stages in one Pi process/session, writes artifacts directly
to task files, and returns control through `report_stage`.

## Quick Start

Configure the local service and cloud credentials, then run from the repository root:

```bash
umask 0002
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/cl/agent.yaml --timeout 7200 --build
```

Models and thinking settings come from [Model Profiles](../../models/README.md).

## Public Entry Points

- `agent.yaml`: Runner declaration, MCP image, and Cloud extension.
- `extension.ts`: attempt-local persistent Executor and controller registration.
- `controller.ts:registerCloudLocal`: tool access, stage admission, usage/deadline, and cleanup.
- `executor.ts`: seven task tools and `report_stage`, with recursive delegation disabled.
- `contract.ts`: stage requests, reports, references, markers, schemas, and validation.
- [MCP](mcp/README.md): independent task tools mounted read-only by the Runner.

## Contract

Cloud has `read/ls/find/grep/execute_local`; Local has
`read/bash/edit/write/ls/find/grep/report_stage`. Cloud assigns coherent stages rather than individual
shell commands. Artifacts and detailed evidence stay on the task filesystem; reports return concise
summaries and `{node,path}` references. Cloud can inspect original files. A completed stage does not
prove the task is correct. Message lengths and item counts are prompt guidance, not hard schema caps;
structure, nonempty content, statuses, and node/path boundaries remain validated.

Each attempt has at most one Local process and one active stage. Conversation and native Pi
compaction persist between stages; inference KV retention is not guaranteed. Sessions never cross
attempts. Stages share the 7200-second attempt deadline without a cumulative token cap. Cancellation
or process/protocol failure does not silently create a replacement Executor.

`report_stage` must be the only call in its tool batch. Mixed batches are rejected before task side
effects. A valid report uses native Pi `terminate:true` and preserves the report result and context.
An ordinary assistant stop is not a successful handoff. Stage completion waits for `agent_settled`,
including required compaction. Cloud completion and session shutdown close Local. Child events
retain usage and stage-to-parent tool-call links.

See [Stage Policy](prompts/README.md) for examples. Shared [Pi Runtime](../../runtime/pi/README.md)
provides transport only. Copies of this architecture own their YAML, package/image names, Dockerfile
paths, controller, executor, prompts, and schemas; no shared policy registry is required.
