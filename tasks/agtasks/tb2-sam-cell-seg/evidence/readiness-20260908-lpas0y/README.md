# SAM Readiness Validation

2026-09-08 在 MSI 验证 `sam-named-flags-v1`,三轮 fresh reference→Verifier 全部通过.
每轮先运行 byte-preserved `solution/solve.sh`,再对公开 demo 执行生成的 MobileSAM script;
两次确认 private tests 不存在后才注入原 hidden tests.没有修改算法,fixtures 或 assertions.

| Round | Reference s | Demo s | Verifier s | Passed | Reward | Peak bytes |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 42.025 | 101.696 | 59.364 | 9/9 | 1 | 2262110208 |
| 2 | 42.357 | 101.625 | 59.260 | 9/9 | 1 | 2289455104 |
| 3 | 42.158 | 100.946 | 59.042 | 9/9 | 1 | 2262712320 |

Build 与各轮 container 均限制为 4 CPU,8 GiB,no swap,无 GPU;runtime 保留 `bridge`.
Reference timeout 为 1800 s,Verifier 为 900 s.三轮 `oom=0`,`oom_kill=0`,container 已清理.
三个输出 CSV 的 SHA256 均为
`acf520ccd2cc70cff6667ab02b1b713113a29becdaf804a17fe4be6e601080c8`.

另用独立 fresh container 验证缺失 solution 的负例:原 Verifier 用时 14.496 s,
`9 failed`,reward=`0`,符合预期.该 container 未运行 reference,已清理,不计入三次正例 passes.
当前 Terminal-Bench selection/importer 静态回归为 `37 passed`,含 CLI 负例,ready evidence linkage
及 fresh-import `staged/0` boundary.

## Provenance

- Candidate image: `sha256:09c0ab4966d676058a16caa2e1665e50cdcf0833f3a0155093af8c19ae903054`.
- Environment tree SHA256: `07a84e7d9e04b3b390ba3998ca86c646429b2bc1100123f07b6cbeb8b4373099`.
- Captured task tree SHA256: `ff6d1139a0f270a84149ea8aa0c4fb49dc05beb110bb5d86c0e03ba4d7bedb13`.
- Original instruction SHA256: `0ef90109155c26d518e800a9e21464f8ee8671c95cbd12d1dccf667552e3c73c`.

完整 build 用时 45.666 s,从当前完整 context 命中相同 runtime layers,再加入上述 provenance
labels.首次因 legacy builder 不支持 `--progress` 而失败,记录保留在
`driver-build-option-failure/`;重试只修改 driver,未改 task 或 environment.
Captured snapshot 位于 MSI `results/readiness-deploy-20260908/sam/validation-20260908-lPAS0Y/stage/`.
该 digest 覆盖采集时全部 files,包含既有 `__pycache__`;部署排除 cache,后续只更新 README,
manifest 和本 evidence,不改已验证的 runtime inputs.

## Evidence Files

- `validation.json`,`source-hashes.json`,`candidate-image.stdout.log`:结果摘要,逐文件 hashes 和 image metadata.
- `round-*.json`,`round-*.log`,`round-*/verifier/`:命令,timings,private boundary,cgroup evidence 和原 CTRF/reward.
- `round-*/convert_masks.py`,`round-*/demo_output.csv`,`round-*/test_output.csv`:实际 reference 及计算产物.
- `validate.py`,`deploy.py`:本次受限验证与备份部署的可审计 driver,不属于 workload runtime.
- `deployment.json`,`post-deploy-audit.json`:实际部署后的 before/after image IDs,备份路径,文件 hashes 和最终 cleanup 检查.
- `negative.json`,`negative-*.log`,`negative-verifier/`:缺失 solution 的预期拒绝及原 CTRF/reward.
- `static-tests.json`:当前 `37 passed` 的命令与范围.

原 `:dev` image 在 promotion 前保留为 `effbench/tb2-sam-cell-seg:before-readiness-20260908-lpas0y`.
MSI task 备份保留在同一 results directory 的 `deployment-backup-task/`.
完整 staging 和 logs 保留,不执行 Docker prune.现有 paused experiment,Agent service 和 LLM
service 不在操作范围内,没有恢复实验或运行 Agent/LLM E2E.
