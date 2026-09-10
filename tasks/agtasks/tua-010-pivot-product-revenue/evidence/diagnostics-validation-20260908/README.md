# Diagnostics Validation

2026-09-08 在 MSI 验证当前 `tua-verifier-diagnostics-v1`,并部署到 task.yaml 的正式 image tag.
当前 Dockerfile/context 经过 cached build,不是清空 cache 后重新下载全部依赖.

- `task-result.json`:image ID,源码 hashes,只读 image/input preflight,四个 fresh-container case 和完整 MSI evidence 路径.
- `baseline-checks.json`:未运行 reference 的 reward=0 诊断.
- `round-1-checks.json`,`round-2-checks.json`,`round-3-checks.json`:各轮 reward=1 的 private comparator evidence.
- `tls-failure-checks.json`:先前正确权限 batch 的 Verifier HF TLS 失败,没有隐藏或归类为任务内容错误.

每个 container 限制 2 CPU,4 GiB RAM,无额外 swap,reference/Verifier 各 900s.并行最多两个,
所有本次 container 已清理,旧正式 image tag 通过独立 backup tag 保留.

这里是 upstream gold acceptance,不是实际操作求解或 Agent E2E.原评分条件完全保留;
Verifier 仍依赖 live Hugging Face,不宣称 offline reproducibility.完整 Office/scaffold artifacts
保留在 `results/readiness-deploy-20260908/tua/`,本目录仅保留 checks 和 artifact hashes.

## Quick Start

在 MSI repo 查看本次完整报告:

```bash
sed -n '1,180p' /home/yzh/code/effbench/results/readiness-deploy-20260908/tua/tlsretry/010-pivot-product-revenue/task-result.json
```

本次 harness 首轮漏了 Runner 的注入后权限准备,0700 脚本导致非 root image 权限错误.
该 harness 问题已修正,旧日志保留且不计入 workload correctness;此处列的是重新执行结果.
