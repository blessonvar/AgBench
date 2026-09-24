# Architecture Controller Tests

- `coordinator.test.mts`: CL read-only access, serial stage admission, persistent executor reuse,
  file-reference handoff, missing/invalid/blocked reports, usage, cancellation, deadlines, and cleanup.
- `architecture-copy.test.mts`: complete CL/LC tool inventories, duplicate registration rejection,
  copied local controller/prompts, and undeclared-role rejection.

CL protocol tests are in `../cl/`, LC tests in `../lc/`, transport tests in `../../runtime/pi/`.
No models, Docker, or private benchmark verifiers are used.

## Commands

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/pi-subagent/*.test.mts
```
