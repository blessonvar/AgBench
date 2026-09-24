# Benchmark Panels

`panel-60.yaml` selects the formal 60 tasks under `tasks/agtasks/<task-id>/task.yaml`. `source` and
`id` preserve benchmark identity; `class` preserves selection class. Paper categories and separate
resource profiles are recorded in each task's `metadata.yaml`; see [AgTasks](../tasks/agtasks/README.md).

## Schema

A panel requires `schema_version: 1` and a nonempty `tasks` list with `source`, `id`, `class`, and
`path`. Paths resolve relative to the manifest and must remain inside the project and identify valid
tasks. Duplicate paths or `(source,id)` pairs are rejected. Custom sources need no Runner changes.
The queue sorts by `(source,id)`, shuffles with the seed, and executes each entry once.

## Quick Start

```bash
umask 0002
uv run --project runner agbench panel build --selection benchmarks/panel-60.yaml --dry-run
uv run --project runner agbench panel build --selection benchmarks/panel-60.yaml
```

The dry run invokes no Docker. Builds validate all declarations, deduplicate image tags, and reject
conflicting inputs for one tag. Order is stable and Docker cache is reused; build failure stops with
a nonzero exit and may be retried after repair. No Agent service, model profile, cloud credential,
or model call is required. See [Configuration](../docs/CONFIGURATION.md#quick-start) for experiments.
