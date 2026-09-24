# CL Unit Tests

- `protocol.test.mts`: exact assignment/report fields, prompt-only size guidance, node/path references,
  private-verifier path rejection, trusted handoff markers, long messages, and large reference lists.
- `executor.test.mts`: seven tools plus report, no recursion, exclusive handoff, stage guard reset,
  and mixed-report rejection before side effects.

No models are called. Real Pi request counts, result persistence, and session reuse are integration boundaries.

## Commands

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/cl/*.test.mts
```
