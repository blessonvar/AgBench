# Task Sources

## GAIA

Thirty validation tasks imported through the Harbor GAIA adapter: 12 local-file, 10 retrieval, and
8 calculation/tool-use tasks; levels 1/2/3 contain 15/12/3 tasks. Local-file/calculation tasks are offline;
retrieval uses bridge networking and requires timestamps because sources are live. Agents write
`/app/answer.txt`; private normalized exact-match ground truth is injected after execution.

## TUA-Bench

Eighteen tasks from commit `3497fd320abcafaf4797424192c891a593fd7964`: eight office, four multimedia,
four scientific/engineering, and two system/software tasks. External LLM judges were excluded. Required
setup assets for 000/050 are included. Bridge networking preserves upstream environment needs. Approved
input/gold/cache revisions are recorded separately without silently changing comparisons.
Upstream terms are retained in [LICENSE.tua-bench](LICENSE.tua-bench); third-party assets retain their
own terms. A source license does not automatically license the AgBench runtime.

## Terminal-Bench 2

Twelve tasks from commit `69671fbaac6d67a7ef0dfec016cc38a64ef7a77c`, selected using three rounds of
reference container resource measurements. Each of cpu_heavy, io_heavy, memory_heavy, and
mixed_long_horizon has three tasks. Selection tooling and historical measurements are outside the release. Stable category/profile mappings are in
metadata and [Catalog](../CATALOG.md).

Preserve pinned instructions, canaries, environment state, and scoring assertions. Keep tests/solutions
out of Agent-visible images. `sanitize-git-repo` has the separately documented host-baseline-v1 assertion
revision. Default runtime networking is none; SAM, SQLite, and Sanitize Git use bridge. Raman's current
revision preinstalls numerical dependencies and runs offline. The extra `tasks/tests/tb2-fix-git` task
is development-only. MCP tools now belong to architectures, not tasks.

## Quick Start

```bash
umask 0002
uv run --env-file .env --project runner agbench run \
  tasks/agtasks/tb2-password-recovery/task.yaml --agent agents/sc/agent.yaml --build
```

Prepare images/credentials first. `task.yaml` is authoritative for networking. Installation/retrieval
can add mirror variability; do not mix revised results with historical offline cohorts. Per-task
import manifests retain source identities, digests, and active adaptations. Current file hashes are in
[release-manifest.json](release-manifest.json). An inventory match does not establish image or model acceptance.
