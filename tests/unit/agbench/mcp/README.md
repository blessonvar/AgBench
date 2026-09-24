# MCP Unit Tests

- `startup-deadline.test.mts`: root deadline consumption, child isolation, shared initialization/paged
  discovery budget, exhausted-budget rejection, and cleanup using a mock SDK.
- `tool-execution.test.mts`: explicit timeouts, cancellation, invalid timer rejection, typed images,
  and text-only undelivered-image notices without base64 text.

No Docker or provider calls.

## Commands

```bash
pnpm --filter @agbench/pi-mcp-adapter test
```
