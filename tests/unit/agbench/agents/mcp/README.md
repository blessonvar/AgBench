# Architecture MCP Tests

- `server.test.mts`: independent four-architecture inventories, internal publisher, read ranges,
  absolute task paths, truncation, images, edit/write/bash/list, failures, cancellation, and real stdio.
- `publisher.test.mts`: bytes/hashes, filename bounds, large publication, workspace/symlink isolation,
  cancellation cleanup, and persistence across stdio connections.
- `package-bundle.test.mts`: relocated frozen dependency closure resolves without the source workspace.
- `build-images.test.mts`: architecture discovery, shared-image deduplication, and conflict rejection.

Workspace is cwd, not a filesystem sandbox. Containers define isolation. Real bundled find/grep
executables are exercised by Docker integration tests.

## Commands

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/mcp/*.test.mts
```
