# SC MCP

This package independently defines architecture task tools. Role access is enforced by the
architecture controller. `server.mjs` exports `createPiToolRegistry`, `listMcpTools`, `callPiTool`,
and `createMcpServer`. `package.json` pins Pi/MCP dependencies; the workspace lockfile pins their
transitive closure. `package-bundle.mjs /absolute/path` copies the frozen install and recreates
direct dependency links without resolving versions again.

## Quick Start

```bash
AGBENCH_WORKSPACE_ROOT=/tmp PI_OFFLINE=1 pnpm --dir agents/sc/mcp start
docker build -f agents/sc/mcp/Dockerfile -t agbench/sc-mcp:dev .
# Build all Agent and architecture MCP images:
pnpm --dir runtime/pi image:build
```

Install workspace dependencies first. Manual startup needs Node.js 24 and `rg`, `fd` or `fdfind`
on PATH. The packaged deployment does not require installing these tools into each task image.

## Bundle Contract

`../agent.yaml` declares the image, bundle path, command, and tools; see
[Configuration](../../../docs/CONFIGURATION.md). The Runner extracts `/opt/agbench/mcp`, mounts it
read-only in each task node, sets the workspace cwd, `AGBENCH_WORKSPACE_ROOT`, `PI_OFFLINE=1`, and
bundle `bin/` on PATH, then runs `bin/serve`. Start the Runner with `umask 0002` so different task
UIDs can enter the extracted bundle. Existing restrictive caches require separate repair.

The bundle includes Node.js 24, `rg`, `fd`, the dynamic loader, and libraries. It requires matching
CPU architecture, Linux, `/bin/sh`, and `bash`; Windows and musl-only task images are unsupported.
`run-tool.sh` sets the library path only for bundled executables, not for task commands.
No task data, model credentials, or private verifier assets are bundled.

The seven tools are `read/bash/edit/write/ls/find/grep`, reusing Pi argument and execution behavior,
including partial reads, output truncation, and cancellation. Workspace cwd controls relative
paths, not a separate filesystem sandbox; task containers provide the isolation boundary.

Collaboration tools belong to the architecture extension, not this MCP server.
