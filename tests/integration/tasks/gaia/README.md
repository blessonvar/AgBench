# GAIA Input and Reference Tests

`test_inputs_and_references.py` reads actual attachments and checks preflight, input-driven Applicants
counts, PDB Biopython/fixed-column agreement, changed/missing inputs, and three reference shell entries.
Real audio decode skips without ffmpeg/ffprobe rather than substituting mocks. No Docker, LLM, or
Harbor verifier is invoked; this does not prove builds or three-round oracle validation.

Use a separate Python 3.11 validation environment; parser dependencies do not belong in Runner runtime.
Active task builds run preflight and save `/opt/agbench/input-check/result.json`. Container validation
must be recorded separately, not inherited from old fixed-answer references. Attachment names come
from `environment/assets.json`, not directory names.

## Commands

```bash
uv venv --python 3.11 /tmp/agbench-gaia-validation
uv pip install --python /tmp/agbench-gaia-validation/bin/python --require-hashes \
  -r tasks/agtasks/gaia-bfcd99e1-0690-4b53-a85c-0174a8629083/environment/requirements.lock \
  -r tasks/agtasks/gaia-7dd30055-0198-452e-8c25-f73dbe27dcb8/environment/requirements.lock \
  -r tasks/agtasks/gaia-6359a0b1-8f7b-499b-9336-840f9ab90688/environment/requirements.lock
uv pip install --python /tmp/agbench-gaia-validation/bin/python 'pytest>=9,<10'
/tmp/agbench-gaia-validation/bin/python -m pytest \
  tests/unit/tasks/gaia tests/integration/tasks/gaia
```
