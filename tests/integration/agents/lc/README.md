# LC Session Integration Tests

Real pinned Pi RPC processes load Local and Cloud extensions with independent stdio MCP processes.
Scripted providers avoid external model calls.

- `session.test.mts`: zero-help completion, question-only requests, unlimited clarification, stale-ID
  rejection, cross-issue session reuse, exact artifact receipts, exclusive handoff, role guards,
  recovery, cancellation, and cleanup. Real Local Pi exercises length/check-failure review, rejected
  remaining batch calls, usage, terminal failure, compaction overlap and failure, removed truncated
  calls, and both same-batch write/consultation orders. Gates verify either review/compaction finish order.
- `fixtures/scripted.ts`: deterministic responses, context/PID/usage recording, real LC MCP, publisher
  and check connections, cancellable waits, and controlled small-context compaction.
- `fixtures/local-scripted.ts`: Local fixture using the real controller and lazy Cloud process.
- `gateway.test.mts`: opt-in production bridge with real Agent image and two Ubuntu task containers,
  default publisher, exact bytes, reconnect reads, and unchanged task outputs. It exits before model calls.

Use `AGBENCH_PI_IMAGE`, `AGBENCH_LC_MCP_BUNDLE_IMAGE`, and `AGBENCH_MCP_TASK_IMAGE` to select built
images. Gateway tests skip unless explicitly enabled. Session tests do not establish model quality
or benchmark performance. No final mandatory review is added after optional pre-delivery consultation.

## Commands

```bash
pnpm install --frozen-lockfile
node --experimental-strip-types --test tests/integration/agents/lc/session.test.mts
```

```bash
pnpm --dir runtime/pi image:build
docker run --rm --init --network none \
  --mount "type=bind,source=$PWD/tests/integration/agents/lc,target=/opt/agbench/tests/integration/agents/lc,readonly" \
  agbench/pi:dev node --experimental-strip-types --test tests/integration/agents/lc/session.test.mts
```

```bash
AGBENCH_LC_GATEWAY_INTEGRATION=1 node --experimental-strip-types --test \
  tests/integration/agents/lc/gateway.test.mts
```
