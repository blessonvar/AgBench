# CL Session Integration Tests

Real pinned Pi RPC processes and `createPersistentChild` exercise the CL controller and Executor
using a scripted provider, without model calls or Docker for Host session tests.

- `session.test.mts`: shared process/context across stages, retained report results, no extra provider
  request after handoff, mixed-batch side-effect rejection, missing-report failure, cancellation, and cleanup.
- `fixtures/scripted.ts`: deterministic responses, context/PID recording, real temporary file tools,
  cancellable waits, and extra recursive tools used to test role denial.
- `serving-schema.test.mts`: optional one-token real-local-serving grammar check for `report_stage`;
  skipped without endpoint/model settings and never calls Cloud.

The fixture does not prove gateway isolation or model quality. Container commands below mount only
tests and exercise the actual image's Node/Pi/architecture implementation.

## Commands

```bash
pnpm install --frozen-lockfile
node --experimental-strip-types --test tests/integration/agents/cl/session.test.mts
```

```bash
pnpm --dir runtime/pi image:build
docker run --rm --init --network none \
  --mount "type=bind,source=$PWD/tests/integration/agents/cl,target=/opt/agbench/tests/integration/agents/cl,readonly" \
  agbench/pi:dev node --experimental-strip-types --test tests/integration/agents/cl/session.test.mts
```

```bash
AGBENCH_TEST_LLAMA_BASE_URL=http://127.0.0.1:8080/v1 \
AGBENCH_TEST_LLAMA_MODEL=Qwen3.8-27B-UD-Q6_K_L \
node --experimental-strip-types --test tests/integration/agents/cl/serving-schema.test.mts
```
