# GAIA ASR CLI Integration Tests

`test_cli.py` 仅在显式设置 image 时运行.它解析 immutable image ID,启动三次独立的
`network:none`,`--cpus 2`,`--memory 2g --memory-swap 2g` containers,调用真实 `effbench-asr`,记录 stdout/stderr,
wall time,process peak RSS,cgroup memory events,配置和清理状态.每轮 finally 只停止自己创建的
container;即使 run 失败也按 UUID name+label 核对后清理,command timeout 保留 partial logs.
首轮另保存 image build 的模型文件 SHA256 报告,依赖版本及 model-load check,不生成额外转写.
测试不 build、不调用 LLM、不读取 GT、不运行 task Verifier,不判断答案 correctness.

```bash
EFFBENCH_TEST_GAIA_ASR_IMAGE=effbench-validation/gaia-cpu-asr:YOUR_UNIQUE_TAG \
EFFBENCH_TEST_GAIA_ASR_EVIDENCE_DIR=/tmp/gaia-asr-YOUR_UNIQUE_RUN \
uv run --no-sync --project runner pytest tests/integration/tasks/gaia_asr -q
```

Evidence directory 必须不存在,避免覆盖旧结果.不设置 image 时 skip;禁止把 skip 或转写 smoke
记成 oracle success.测试的 CPU/memory 限制只属于 validation,不暗改正式 Runner 的 quota.

Fixtures 对应导入的 AOC ASR task API;来源内容按 import contract 保持不变.
