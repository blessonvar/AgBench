# Architecture MCP Bundle Integration

`bundle.test.mts` extracts the real CL bundle and mounts it read-only into non-root, offline Ubuntu
22.04 without Node/rg/fd. It checks seven tools, image reads, file changes, and the portable library
closure across glibc versions. Override images with `AGBENCH_MCP_BUNDLE_IMAGE` and
`AGBENCH_MCP_TASK_IMAGE`. Temporary containers/workspaces are cleaned up; no model is called.

`lc-artifacts.test.mts` checks bytes/hashes, reconnect reads, and isolation from task outputs/private
verifier paths using the real LC bundle. Build `agbench/lc-mcp:dev` or override
`AGBENCH_LC_MCP_BUNDLE_IMAGE`. Runner multi-node routing/cancellation lives in the gateway integration suite.

## Commands

```bash
docker build -f agents/cl/mcp/Dockerfile -t agbench/cl-mcp:dev .
docker pull ubuntu:22.04
node --experimental-strip-types --test tests/integration/agents/mcp/bundle.test.mts
```

```bash
node --experimental-strip-types --test tests/integration/agents/mcp/lc-artifacts.test.mts
```
