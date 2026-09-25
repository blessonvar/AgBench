# Validation

## Setup

Install dependencies with `uv sync --project runner --group dev` and
`pnpm install --frozen-lockfile`. Run the commands below from the repository root.
Integration prerequisites are documented in each test directory.

## Task Checks

```bash
uv run --project runner pytest -q tests/contract/tasks tests/unit/tasks \
  tests/integration/tasks/sanitize_git_repo
uv run --project runner agbench panel build --dry-run
```

These tests cover task-file integrity, source provenance, deployment, private assets, diagnostics,
scoring/reference boundaries, and Git-history verification. Task-file hashes are checked against
`tasks/agtasks/release-manifest.json`; import manifests record upstream identities and adaptations.
The panel dry run validates the build plan without building images.

## Runner And Agent Checks

```bash
uv run --project runner pytest tests/unit/agbench/runner tests/contract/agents
node --experimental-strip-types --test \
  tests/unit/agbench/agents/*/*.test.mts tests/unit/agbench/runtime/pi/*.test.mts
pnpm check
```

Agent tests cover architecture tool registration, coordination protocols, process transport,
cancellation, deadlines, and cleanup. Unit tests do not require model calls.

## Recorded Results

The September 24, 2026 checks reported:

- Task contracts, task unit tests, and Sanitize Git integration: 289 passed, 5 skipped.
- Runner unit tests and all contract tests: 186 passed.
- Agent and runtime Node unit tests: 142 passed.
- Panel build dry run: all 60 task images resolved.

Skipped task checks require optional parser dependencies or explicit Docker setup. The Python
commands cover overlapping suites; their pass counts should not be added together.

## Limitations

These results do not establish complete image builds, GPU compatibility, provider connectivity,
or full-panel experiment acceptance. Validate those boundaries on the intended devices and models.

The Runner relies on creation permissions for public MCP bundles. Start setup and experiments with
`umask 0002`; existing restrictive caches need targeted repair. See
[File Permissions](../README.md#file-permissions). MCP gateway stderr is not persisted as a separate
attempt artifact.
