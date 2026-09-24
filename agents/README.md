# Agent Architectures

Each directory owns its YAML declaration, collaboration implementation, prompts, and MCP server.
MCP packages do not import other architectures. The model profile resolves `local` and `cloud` roles.

| Directory | Architecture | Entry point |
| --- | --- | --- |
| sl | Single-Local | [agent.yaml](sl/agent.yaml), native Pi |
| sc | Single-Cloud | [agent.yaml](sc/agent.yaml), native Pi |
| cl | Cloud-Local | [agent.yaml](cl/agent.yaml), [extension.ts](cl/extension.ts) |
| lc | Local-Cloud | [agent.yaml](lc/agent.yaml), [extension.ts](lc/extension.ts) |

## Quick Start

```bash
umask 0002
pnpm install --frozen-lockfile
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml --build
```

Configure credentials first. Local roles also require a device env, weights, and a running local
service. The build command builds the shared Agent image and each architecture's MCP image;
`--dry-run` prints the commands. Rebuild after changing implementations or prompts.

## Boundaries

SL/SC use native Pi without empty architecture extensions. CL/LC own their controllers, prompts,
and communication schemas, without a `PI_SUBAGENT_POLICY` registry. The shared
[Pi Runtime](../runtime/pi/README.md) provides dependencies, providers, process transport,
usage/deadline handling, and generic tool guards, never architecture policies.

The Runner extracts MCP bundles by immutable image ID, mounts them read-only at `/opt/agbench/mcp`
in task containers, and starts each server in the declared workspace. Agent containers have neither
direct task filesystem access nor Docker authority. Bundle creation requires the documented
`umask 0002` prerequisite. The workspace sets relative path resolution, not an extra path sandbox.
Models and credentials do not enter MCP bundles.

All four MCP servers provide seven Pi task tools; LC adds an internal artifact publisher. YAML
`mcp.tools` defines the inventory; controllers enforce role access. CL coordinates one persistent
Local Executor through a read-only Cloud Planner. LC `review-v7` supports Local execution and
on-demand Cloud consultation, with mandatory read-only review after output truncation or an explicit
failed check. `run_check` uses MCP `bash`; `report_check` records semantic check results. Unreported
semantic failures are not guaranteed to be detected. No final Cloud approval gate is required.

Extension paths resolve from `runtime.working_directory`, currently `/opt/agbench`. See
[Configuration](../docs/CONFIGURATION.md) and [Organizations](../docs/AGENT-ORGANIZATIONS.md).

## Add An Architecture

```bash
cp -r agents/cl agents/my-architecture
```

Set a unique YAML ID and extension path. Update package names, MCP server identity, MCP image,
Dockerfile COPY/filter paths, and the measurement policy ID. Keep tools in `mcp/server.mjs` and
collaboration code and prompts in the new directory; no task or shared policy registry changes are
needed. Use relative imports and `import.meta.url` for local assets.

`createChildRunner` accepts role-to-prompt mappings for isolated calls; `createPersistentChild`
accepts a role, prompt, and explicit role extension for sequential reuse. Custom protocols can
implement the transport interfaces.

```bash
pnpm install --no-frozen-lockfile
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/my-architecture/agent.yaml --build
```

Keep tests under `tests/` and cover extension loading, role permissions, and communication. Private
verifiers remain unavailable to all roles. Sessions never cross task boundaries.
