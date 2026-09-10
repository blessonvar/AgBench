# 6359a0b1-8f7b-499b-9336-840f9ab90688

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:从 diagram 计算 polygon area.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.
- `environment/requirements.lock`:Pillow exact version 与 package SHA256.
- `environment/preflight.py`:校验 PNG hash,format 和全部像素解码.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/6359a0b1-8f7b-499b-9336-840f9ab90688/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```

## Revision Boundary

`gaia-polygon-decoder-r1` 仅预装 Pillow 并在 image build 时验证附件,不修改 instruction,GT `39`
或 network policy.不加入 OCR,vision model 或人工文字描述,不声称 decoder 等同于图像理解能力.
现有 `solution/solve.sh` 仍为 upstream hardcoded-answer smoke fixture,不是 image→answer reference.
MSI 完整 active image 与三轮 fresh-container PNG preflight 均已通过,见
[Validation Evidence](evidence/validation-20260908/task-result.json).按确认仅保留 Pillow,不加 OCR.
上述旧 preflight 不构成真实 image→answer reference validation.随后实际读图诊断确认边长
一致,分层面积为 `20 + 8 + 2 + 5 + 4 = 39`,不按像素比例推算面积.

## Deployment Regression

2026-09-08 重新构建完整 active Dockerfile,三轮 fresh-container 输入检查及原
hardcoded reference→Verifier 均通过,每轮 reward=`1`,错误答案反例 reward=`0`.
当前 revision 为 `ready`,validation kind 为 `answer_acceptance`,不冒充自动视觉求解.
MSI 正式 `:dev` 已指向验证 image,旧 image 保留为独立 backup tag.
Image ID,source hashes,三轮结果和部署记录见
[Readiness Evidence](evidence/readiness-20260908/task-result.json).

Input hash 位于 `environment/assets.json`,build preflight evidence 位于
`/opt/effbench/input-check/result.json`.Upstream base image tag 尚未冻结成 digest.

```bash
docker exec "$EFFBENCH_WORKSPACE_CONTAINER" python3 /opt/effbench/input-check/preflight.py
```

Host Tests 及依赖安装命令见 [`GAIA Tests`](../../../tests/integration/workloads/gaia/README.md).
