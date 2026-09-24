# Release Boundary

## Included

The Runner, SL/SC/CL/LC architectures, shared runtime, model profiles, serving templates, panel,
software tests, and English documentation are distributed. Keep `tasks/agtasks/` in Git, including
all 60 instructions, inputs, private verifiers/assets, references, metadata, and source/license records.
Private tests and solutions must remain outside Agent-visible images and execution workspaces.

`tasks/agtasks/release-manifest.json` records current task-file hashes. Source manifests describe
upstream origins and adaptations, not host deployments or validation pass counts.

## Excluded

| Path | Git and root Docker context |
| --- | --- |
| `paper/`, `research/`, `analysis/`, `legacy/` | Excluded |
| `results/`, `.agbench/`, `.data/` (including local cleanup backups) | Excluded |
| `.codex/`, `.agents/` | Excluded |
| `.env`, `.env.*` | Excluded; Git retains `.env.example` |
| Serving `device.env`, `service.env` | Excluded |
| Dependencies, virtual environments, and generated caches | Excluded |
| `tasks/agtasks/*/evidence/` | Removed and excluded |
| AOC import and English-translation receipts | Removed and excluded |

Ignore rules do not remove files already tracked. Review `git status --short` and
`git ls-files -ci --exclude-standard`; stage intended deletions when preparing the commit.
Root Docker exclusions do not govern task builds with their own environment build context.

## Release Scope

Use `umask 0002` for setup and experiment launch, as documented in the root README.
AgBench's original code and documentation use the [MIT License](../LICENSE). Imported tasks,
assets, and third-party code retain their own terms; the MIT License does not replace them.
See [Validation](VALIDATION.md) for current checks and limitations. Directory cleanup does not rewrite
Git history, publish the repository, or certify full image/model acceptance.
