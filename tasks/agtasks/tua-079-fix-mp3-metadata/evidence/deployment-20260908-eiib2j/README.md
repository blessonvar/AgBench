# Deployment Regression

`task-result.json` 记录 2026-09-08 MSI 完整 active image build 和三轮 fresh-container 回归,
包含 39 个 source hashes,image IDs,rewards 和 cleanup.不包含音频或任务产物.

- Build exit=0,耗时 641.78 s,使用已有 apt/pip cache,不是 clean-build 性能测量.
- 三轮原 `solution/solve.sh` 实际编辑五首 baked MP3 metadata,原 `tests/test.sh` 均 reward=1.
- 每轮初始五首输入的 hash/full decode/blank tags 通过,原 Verifier 对 blank tags 返回 0.
- 每轮 reference 前后五首 decoded PCM hash 相同,全部临时 containers 已清理.
- 新 image 已部署至 task.yaml 的 `:dev`;旧 image 通过唯一 backup tag 保留.

这些检查不改变原评分,未执行 Agent E2E.原 Verifier 仍保留 missing-input download 和
metadata-only 限制;PCM preservation 仅用于本次回归,不是新增评分条件.

## Raw Evidence

原始 127 个 `.json`/`.txt` 文件,共 61,169 bytes,仅留在 MSI:
`/tmp/effbench-mp3-deploy-20260908-EiIB2J/evidence/`.
其中为 build/command logs,文件 hash/metadata 和 reward;没有 `.mp3` 产物.
`summary.json` SHA256 为 `817ee15f2f9deb82558aa1de3ca2db41398e1f763eea6eae0a310dfd7f492fd8`.

完整日志复制到 AOC 的请求被 approval review 拒绝,没有改用其他传输方式重试.
本地仅保存上述不含任务产物的精炼验证摘要和验证脚本,不宣称本地已有 raw logs.

## Quick Start

在 MSI 用 `docker image inspect effbench/tua-079-fix-mp3-metadata:dev` 检查新 image ID.
验证脚本位于 `/tmp/effbench-mp3-deploy-20260908-EiIB2J/deploy.py` 和 `check_audio.py`,
其完整构建使用 staging 的 `task/environment/Dockerfile.effbench`.
如需再次回归,须创建新的 staging/token,避免覆盖本次 evidence 或 backup tag.
