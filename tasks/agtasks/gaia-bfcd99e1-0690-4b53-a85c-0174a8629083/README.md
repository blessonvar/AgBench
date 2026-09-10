# bfcd99e1-0690-4b53-a85c-0174a8629083

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:联合分析 ZIP 中 PDF 和 applicant records.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.
- `environment/requirements.lock`:Python 3.11 parser dependencies 的 exact versions 与 SHA256.
- `environment/preflight.py`:校验固定 ZIP,PDF text extraction 和 XLSX parsing,不生成答案.
- `solution/solve.sh`:通过 PDF 的七条 qualifications 与真实 spreadsheet rows 计算答案.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/bfcd99e1-0690-4b53-a85c-0174a8629083/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```

## Revision and Validation

`gaia-applicants-input-r1` 预装 pypdf/openpyxl,保留 instruction,GT `17`,exact-match Verifier
和 `network: none`.Programming language 使用完整 label 匹配,不把 `JavaSFortranript` 当成 Fortran.
Reference 不读取 private tests,也不再硬写答案.原 `source_tree_sha256` 和旧 3 次 oracle evidence
仍保留,但旧验证只是 hardcoded-answer smoke test.当前 revision 已在 MSI 构建完整 active image,
三次 fresh containers 均先在没有 `/tests` 时运行真实 reference,再注入原 Verifier,各得 reward `1`.
当前 `ready` 来自这次 [Validation Evidence](evidence/validation-20260908/task-result.json),不沿用旧结果.

Image build 会运行 preflight,失败即停止构建;结果保存到
`/opt/effbench/input-check/result.json`.手动验证已启动的 revised container:

```bash
docker exec "$EFFBENCH_WORKSPACE_CONTAINER" python3 /opt/effbench/input-check/preflight.py
```

Input hashes 位于 `environment/assets.json`.依赖通过 `pip --require-hashes` 安装.
Upstream base image tag 仍未改成 digest,因此不宣称整个 image 是 bit-for-bit reproducible.
Host reference/negative cases 与依赖验证命令见
[`GAIA Tests`](../../../tests/integration/workloads/gaia/README.md).

## Deployment Regression

2026-09-08 在 MSI 重建 active image,三轮真实 reference→Verifier 均 reward=`1`,
错误答案反例均 reward=`0`.正式 `:dev` 已部署验证 image,旧 image 保留独立 backup tag.
见 [Deployment Evidence](evidence/readiness-20260908/task-result.json).
