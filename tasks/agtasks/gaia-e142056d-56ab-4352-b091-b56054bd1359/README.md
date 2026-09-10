# e142056d-56ab-4352-b091-b56054bd1359

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:求 prize-box game 的 maximin strategy.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:明确允许空盒的 corrected Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.
- `solution/solve.sh`:使用 Python stdlib 枚举合法 placements/guesses,计算保证收益.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/e142056d-56ab-4352-b091-b56054bd1359/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```

## Corrected Revision

`gaia-prize-empty-boxes-r1` 按用户确认明确允许空盒,保留 one box 至少 2 coins 的约束.
题面不再被解释为 every box 至少 2;GT 从 `16000` 修正为 `12000`.
Reference 枚举 30 coins 的全部合法 placements,并取所有预先提交 guesses 的 maximin,
不读取 private GT.每盒下界 0/1/2 时保证收益分别为 12/14/16 coins,均有回归测试.

不修改 image/network/exact-match Verifier,不回写历史 reward.旧 3 次 hardcoded-answer smoke
evidence 与 source digest 保留.当前 corrected revision 已在 MSI 构建完整 active image,
三轮 fresh containers 均先在没有 `/tests` 时运行真实 reference,再注入原 Verifier,
得到 `12000` 和 reward `1`.见 [Validation Evidence](evidence/validation-20260908/task-result.json).
Host Tests 见 [`GAIA Tests`](../../../tests/unit/workloads/gaia/README.md).

## Deployment Regression

用户再次确认保留空盒说明和修正 GT `12000`.2026-09-08 在 MSI 重建 active image,
三轮真实 reference→Verifier 均 reward=`1`,错误答案反例均 reward=`0`.
正式 `:dev` image 与部署前一致,仍为本次验证的 image;已保留独立 backup tag.
当前 instruction,reference 和 GT 必须随 task files 一同同步到 MSI.
见 [Deployment Evidence](evidence/readiness-20260908/task-result.json).
