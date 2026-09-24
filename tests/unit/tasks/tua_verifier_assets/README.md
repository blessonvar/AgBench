# TUA Private Verifier Asset Tests

- `test_assets.py`: Real cache helpers, unsafe/corrupt/missing assets, shell preflight, scoring ASTs, and instruction/reference boundaries.
- `test_webext_repair.py`: Recovered JS gold, unchanged comparisons, and standalone offline reference behavior.
- `baseline.json`: Fixed approved scoring/reference expectations, migrated to English comments/docstrings only after executable-equivalence checks.

```bash
runner/.venv/bin/python -m pytest -q tests/unit/tasks/tua_verifier_assets
```

No model, container, or historical run archive is needed. These tests do not establish image acceptance.
