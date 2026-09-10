# GAIA Input and Reference Tests

- `test_inputs_and_references.py`:读取仓库内真实附件,验证 preflight,Applicants 输入驱动计数,
  PDB Biopython/fixed-column 交叉计算,输入变化与缺失的 negative cases,以及三个真实 reference
  的 shell entrypoint 输出.
  Audio 完整 decode 在缺少 Host ffmpeg/ffprobe 时 skip,不以 mock 充当真实 decode evidence.
- 这些 Tests 不启动 Docker 或模型,不运行 Harbor Verifier,不证明 image build 或 3 次 oracle validation.

## Quick Start

在 repo root 创建独立 validation environment,不要把 workload parser dependencies 加入 Runner runtime:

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

每个 workload 的 active Dockerfile 在 build 时运行 input preflight,记录
`/opt/agbench/input-check/result.json`.重新构建和 reference→Verifier 的 container validation
必须单独记录,不能沿用旧 hardcoded oracle 的 3 次通过.

Fixtures 从 `tasks/agtasks/<task-id>/` 加载;附件名称以 `environment/assets.json` 为准,不从目录名推导.
