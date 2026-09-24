# TUA Verifier Diagnostics Tests

`test_diagnostics.py` checks four tasks' private first-difference/hash diagnostics, unwritable logs,
original exceptions/rewards, and artifact export. Real comparators are extracted with boundary fakes
for Office/external objects. Fixed scoring AST digests and instruction/reference expectations remain
checked. Adjacent private-asset tests constrain retrieval changes independently.

```bash
runner/.venv/bin/python -m pytest -q tests/unit/tasks/tua_diagnostics
```

No GUI, model, Docker, or historical deployment logs are required. Gold acceptance is not independent
Agent solving. Release digests preserve the approved logic with English documentation.
