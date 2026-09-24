# Web-extension Reference

This reference generates a manifest and copies four fixed templates for `gold_acceptance`; it does not simulate browser or website operations.

## Quick Start

Run in a dedicated reference container:

```bash
bash /solution/solve.sh
```

Inspect outputs in an isolated host directory:

```bash
TUA_SANITY_ROOT=/tmp/effbench-webext-reference python3 tasks/agtasks/tua-085-webext-happy-scaffold/solution/solve.py
```

## Entry Points and Boundary

- `solve.sh` invokes `solve.py` and writes `/app/happy-extension`; `TUA_SANITY_ROOT` relocates the output root.
- `solve.py` changes only upstream `fetch`, using `verifier_assets.resolve_asset(url)` to validate this directory's
  `assets/manifest.json` and four templates, without network access, `/tmp` download caches, or private `tests/`.
- `verifier_assets.py` reuses the workload-local standard-library resolver, rejecting unknown URLs, missing/corrupt files, and symlinks.
- `solve.upstream.py` preserves the original code byte-for-byte for auditing, not as the active entry point.

This directory is injected only for reference validation; never copy it into the Agent image or formal Agent workspace.
See `assets/manifest.json` for exact sources, sizes, hashes, and recovery provenance.
