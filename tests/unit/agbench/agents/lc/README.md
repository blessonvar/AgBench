# Local-Cloud Unit Tests

- `controller.test.mts`: initial tools and zero-help completion, length/failed-check review, remaining
  batch denial, settled delivery, truncated-call audit/removal, failure/cancellation, usage, deadlines,
  uncapped consultation, session reuse/replacement, IDs, role guards, handoff/cleanup, direct delivery,
  and waiting for both review and compaction.
- `contract.test.mts`: question-only/defaulted requests, clarification without invented evidence,
  schemas, node/path bounds, long messages, filenames, unrestricted publication sizes, trusted events.
- `specialist.test.mts`: read-only tools and submit_help, hidden-tool denial, exclusive batches,
  publication retry, independent multi-turn handoff without final approval.
- `artifacts.test.mts`: multi-node publication, exact byte/hash receipts, cancellation/error cleanup.
- `checks.test.mts`: node/command/timeout routing, real output/error preservation, no inferred semantic
  success from exit zero, invalid input/response rejection, transport cancellation and cleanup.
- `entry.test.mts`: real entry model/thinking, specialist extension, and persistent RPC configuration.

No model calls. Real Pi/MCP and container file boundaries are covered by the LC and MCP integration suites.

## Commands

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/lc/*.test.mts
```
