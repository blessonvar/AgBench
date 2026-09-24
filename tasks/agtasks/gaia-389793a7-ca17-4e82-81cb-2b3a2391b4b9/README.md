# gaia-389793a7-ca17-4e82-81cb-2b3a2391b4b9

Calculate the minimum number of cell towers from a road-layout description.

Source: `gaia`, task `389793a7-ca17-4e82-81cb-2b3a2391b4b9`.
Paper category: `local_file_analysis`. Runtime network: `none`.
See [Task Sources](../SOURCES.md) for attribution and license boundaries.

## Quick Start

After [project setup](../../../README.md#quick-start), run from the project root:

```bash
umask 0002
uv run --env-file .env --project runner agbench run \
  tasks/agtasks/gaia-389793a7-ca17-4e82-81cb-2b3a2391b4b9/task.yaml --agent agents/sc/agent.yaml --build
```

Use another architecture's `agent.yaml` after configuring its model/service requirements.
Builds may download dependencies even when task runtime networking is disabled.

## Public Entry Points

- `task.yaml`: Runtime declaration, build context, workspace, and network policy.
- `instruction.md`: Agent-visible task and required outputs.
- `environment/Dockerfile.agbench`: Active environment build entry point.
- `tests/test.sh`: Private Harbor-compatible verifier, injected after Agent execution.
- `solution/`: Reference implementation for dedicated validation, not Agent execution.
- `metadata.yaml`: Stable ID, source benchmark, paper category, and resource profile.
- `import-manifest.json`: Upstream source identity and retained task adaptations.

## Boundaries

The environment build context excludes private tests and reference solutions. The selected Agent
architecture provides tools. Input assets, instructions, and verifier conditions define this task;
do not change them to improve a model's score. A reference may use a fixed answer or gold artifact,
which does not demonstrate independent Agent solving.

See [Task Adaptations](../../../docs/WORKLOAD-REPAIRS.md) for retained corrections and limitations,
and [Private Verifier Assets](../../../docs/VERIFIER-ASSETS.md) for cache isolation.
[Release inventory](../release-manifest.json) records file integrity, not image or model acceptance.
