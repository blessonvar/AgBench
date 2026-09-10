# 7dd30055-0198-452e-8c25-f73dbe27dcb8

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:解析 PDB 并计算 atom distance.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.
- `environment/requirements.lock`:锁定 Biopython/NumPy versions 与 package SHA256.
- `environment/preflight.py`:校验 PDB hash 和 Biopython atom parsing,不输出答案.
- `solution/solve.sh`:通过 Biopython 计算前两个 atoms 的距离,按题意舍入到 nearest picometer.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/7dd30055-0198-452e-8c25-f73dbe27dcb8/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```

## Corrected Revision

`gaia-pdb-precision-r1` 保留 instruction,按用户确认将 GT 从 `1.456` 修正为 `1.46`.
原距离约为 `1.456417865861 Angstrom`;`1 pm = 0.01 Angstrom`,因此原 GT 的精度与题意不一致.
Exact-match Verifier 不变,历史 attempts/rewards 不回写.当前 reference 根据实际 PDB 计算,
不读取 GT;Host Test 还用 fixed-column parser 独立核对.

Image build 预装锁定 Biopython 并运行 preflight,结果保存在
`/opt/effbench/input-check/result.json`;`environment/assets.json` 固定附件 hash.
MSI 完整 active image 已通过三轮 fresh-container reference→Verifier,均得到 `1.46` 和 reward `1`.
Reference 运行时没有 `/tests`;[Validation Evidence](evidence/validation-20260908/task-result.json)
保存源码 hashes,image ID 和各轮结果.原 3 次 hardcoded-answer smoke evidence 仅作为历史保存.
保留的 upstream base image tag
并非 immutable digest,不宣称整个 image bit-for-bit reproducible.

```bash
docker exec "$EFFBENCH_WORKSPACE_CONTAINER" python3 /opt/effbench/input-check/preflight.py
```

Host Tests 及依赖安装命令见 [`GAIA Tests`](../../../tests/integration/workloads/gaia/README.md).

## Deployment Regression

用户再次确认保留修正 GT `1.46`.2026-09-08 在 MSI 重建 active image,
三轮真实 reference→Verifier 均 reward=`1`,错误答案反例均 reward=`0`.
正式 `:dev` 已部署验证 image,旧 tag 对应 image 保留独立备份.
见 [Deployment Evidence](evidence/readiness-20260908/task-result.json).
