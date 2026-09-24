# tua-079-fix-mp3-metadata Verifier

The Runner injects this directory after Agent execution. It must not enter the environment image,
Agent workspace, or architecture MCP bundle. `test.sh` implements the task's existing scoring protocol.

## Quick Start

In a disposable task container, after the Runner has injected `/tests` and created `/logs/verifier`,
run the verifier from the workspace declared in `task.yaml`:

```bash
bash /tests/test.sh
```

Rewards are written to `/logs/verifier/reward.txt`. Use the Runner for normal experiments.

## Files

- `assets/`: Private verifier assets and dependencies; never part of the Agent image.
- `desktop_env/`: Private verifier assets and dependencies; never part of the Agent image.
- `test.sh`: Verifier entry point and reward protocol.
- `test_outputs.py`: Task scoring assertions.
- `verifier_assets.py`: Offline, fail-closed resolver for private cached assets.

## Private Cache

`assets/manifest.json` pins asset URLs, sizes, and SHA256 values. Run
`python3 /tests/verifier_assets.py --check` after injection. Unknown URLs, missing/corrupt files,
and unsafe paths fail before scoring without a reward; there is no live-download fallback.
Task comparisons and reward aggregation remain unchanged. See
[Private Verifier Assets](../../../../docs/VERIFIER-ASSETS.md).
