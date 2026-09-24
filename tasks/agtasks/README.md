# AgTasks

The formal 60-task suite uses flat `<task-id>/` directories. Directory name equals `task.yaml.id`;
existing prefixes such as `gaia-`, `tua-`, and `tb2-` are stable IDs, not a substitute for source metadata.

## Quick Start

```bash
umask 0002
uv run --project runner agbench panel build --selection benchmarks/panel-60.yaml --dry-run
```

Run from the project root. See [Configuration](../../docs/CONFIGURATION.md) for execution.

## Metadata Schema

`metadata.yaml` uses schema version 1:

| Field | Meaning |
| --- | --- |
| `id` | Stable AgBench ID matching directory and task declaration |
| `source.benchmark` | gaia, tua_bench, or terminal_bench_2 |
| `source.task_id` | Original ID, matching the panel entry |
| `source.provenance` | Local import-manifest.json with revision, digest, and evidence |
| `category` | One of the eight paper categories |
| `selection_class` | Original panel class, preserved independently |
| `resource_profile` | Measured profile or null when unclassified, never assumed zero resource demand |

Metadata supports catalogs/analysis, not Agent instructions or execution schema. Update metadata and
panel together when changing formal tasks; contracts check identity and consistency.

## Paper Categories

| Category ID | Paper label | Count |
| --- | --- | ---: |
| local_file_analysis | Local-file analysis | 12 |
| information_retrieval | Information retrieval | 10 |
| calculation_tool_use | Calculation & tool use | 8 |
| office_productivity | Office productivity | 8 |
| multimedia_processing | Multimedia processing | 4 |
| scientific_engineering_computing | Scientific & engineering computing | 4 |
| system_software_operations | System & software operations | 2 |
| complex_terminal_problem_solving | Complex terminal problem solving | 12 |

Terminal-Bench's 12 tasks share one paper category and separately have three tasks each in cpu_heavy,
io_heavy, memory_heavy, and mixed_long_horizon. GAIA/TUA resource profiles are null, not guessed from
instruction text. The source mix is GAIA30, TUA18, Terminal-Bench12.

## Provenance And Release Integrity

[Sources](SOURCES.md) documents upstream origins and license boundaries. Per-task `import-manifest.json`
uses schema version 2 and retains upstream identities, source digests, and active adaptation descriptions.
It is provenance metadata, not runtime configuration or a claim that an image/model has passed validation.
`metadata.yaml` continues to map IDs to benchmarks and paper categories.

`release-manifest.json` uses schema version 1 and maps each task ID to a `files` dictionary of
relative POSIX paths and SHA256 hashes. It describes the current distribution, not historical runs.
Contract tests reject changed/missing/extra task files. Review deliberate task revisions before updating it.

Historical development logs, deployment snapshots, import receipts, and translation archives are
excluded. Scoring fixtures, source/asset provenance, and licenses remain included. See
[Task Adaptations](../../docs/WORKLOAD-REPAIRS.md) and [Validation](../../docs/VALIDATION.md).
