# Pi Runtime

Shared Pi execution infrastructure for all architectures. It contains no scheduling policies or role prompts.

## Quick Start

```bash
umask 0002
pnpm install --frozen-lockfile
pnpm --dir runtime/pi check
pnpm --dir runtime/pi image:build
pnpm --dir runtime/pi image:build --dry-run
```

The image builder discovers `agents/*/agent.yaml`, deduplicates shared Agent images, and builds each
architecture's MCP Dockerfile with the project root as context. Conflicting Dockerfiles for one image
are rejected. The Dockerfile installs the declared pnpm version through npm and preserves `agents/`
and `runtime/` under `/opt/agbench`. Pi is at `runtime/pi/node_modules/.bin/pi`. Relative extension
paths resolve from `/opt/agbench`. New dependencies require a lockfile update and image rebuild.

## Public Entry Points

- [mcp-adapter/](mcp-adapter/README.md): tool registration, node routing, and Host gateway transport.
- `build-images.mjs:imageBuildCommands`: discover declarations and generate Docker commands.
- `launcher.ts:createChildRunner`: isolated children from caller-supplied policy identity and role prompts.
- `persistent-child.ts:createPersistentChild`: sequential `run(request,ctx)` and `close()` over one Pi RPC session.
- `child-contract.ts`: requests, usage callbacks, and outcomes.
- `read-only.ts`: child read-only or tool-free restrictions.
- `extensions/local.ts`: model-profile-driven local provider registration.
- `extensions/organization-budget.ts`: usage/deadline accounting and opt-in token limits.
- [container/](container/README.md): Pi RPC wrapper and persistent Agent service transport.

## Invariants

Runtime never imports architecture implementations. Unknown roles fail before spawn. Isolated children
do not load architecture extensions; persistent children load only explicitly supplied role extensions,
never an implicit parent coordinator. Child model/thinking use `PI_SUBAGENT_MODEL` and
`PI_SUBAGENT_THINKING`. Tool-free children do not load MCP or inherit task `AGBENCH_*` environment.

The parent alone owns the measurement FD. Child identities and event sequences remain independent and
continuous across stages, with current parent tool-call links. Each `message_end` is counted once;
compaction usage is separate. Stage completion waits for `agent_settled`, including retry/compaction.
Native auto-compaction is enabled; `--no-session` disables disk persistence, not in-process context.

Cancellation/close sends RPC abort, waits for MCP cancellation, and escalates to SIGTERM/SIGKILL when
needed. Each child has a fresh MCP startup deadline. Startup/protocol errors do not silently replace
sessions. Default RPC response timeout is 120 seconds and each shutdown step has 5 seconds.
Formal architectures have no cumulative token cap. Opt-in limits account at response completion and
are not strict reservations. Credentials follow the profile allowlist and never enter task containers.
See [Configuration](../../docs/CONFIGURATION.md) and [Artifacts](../../docs/ARTIFACTS.md).
