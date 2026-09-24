# Terminal-Bench Private Verifier Assets

`test_mnist_assets.py` checks original MNIST test provenance, hashes/IDX headers, unsafe paths,
missing/corrupt assets, loader equivalence, original scoring ASTs, and real shell preflight behavior.
Private caches must stay outside Agent build contexts; invalid assets fail without stale rewards.

```bash
runner/.venv/bin/python -m pytest -q tests/unit/tasks/terminal_bench_verifier_assets
```

No Docker, model, or archived validation logs are required.
