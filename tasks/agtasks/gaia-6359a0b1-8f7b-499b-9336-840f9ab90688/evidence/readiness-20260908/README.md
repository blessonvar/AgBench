# Readiness Regression Evidence

MSI full active image 构建、三轮 fresh-container 原 reference→Verifier 及错误答案反例.

- `task-result.json`:source hashes,image ID,validation kind,各轮结果和实际部署/backup tag.
- `build.log`:完整 image build 输出,允许使用 Docker cache,不等于 clean build 性能测量.
- `1/`,`2/`,`3/`:每轮原始 stdout/stderr,输入检查,正反例和 container cleanup.

验证完成后只更新 workload README/manifest/evidence,这些记录不是重新导入任务的通过证明.
验证脚本位于 AOC `results/readiness-deploy-20260908/gaia/validate_deploy.py`,MSI staging 为
`/home/yzh/code/effbench/results/gaia-readiness-20260908-HSxzBq/`.
原 reference 的 `answer_acceptance` 和真实 `solution_path` 必须按 `kind` 区分.
