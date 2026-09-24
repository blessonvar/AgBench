# Pi Runtime Unit Tests

`persistent-child.test.mts` uses controlled RPC fixtures to check stage reuse, stable identity,
event order, stage usage, compaction completion, cancellation, bounded shutdown, and fatal failures.
`read-only.test.mts` checks the shared tool-free guard, independent of LC's Cloud permissions.
No models or Docker; real Pi handoff is covered by CL/LC integration.

## Commands

```bash
node --experimental-strip-types --test tests/unit/agbench/runtime/pi/*.test.mts
```
