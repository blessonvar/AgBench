# Task Contracts

- `test_catalog.py`: Stable IDs, source identities, paper categories, resource profiles, and development isolation.
- `test_deployment.py`: Task schema/workspaces and architecture-owned tools across formal and development tasks.
- `test_release.py`: Exact release file inventory, source manifests, and absence of development history.

```bash
runner/.venv/bin/python -m pytest -q tests/contract/tasks
```

File integrity is not evidence of image or model acceptance. No model, container, or private verifier
is invoked by these contracts.
