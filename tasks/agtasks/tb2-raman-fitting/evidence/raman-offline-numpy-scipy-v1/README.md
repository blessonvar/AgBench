# Raman Offline Validation

## Material Passport

- Origin Skill: academic-research-suite / experiment-agent
- Origin Mode: run
- Origin Date: 2026-09-09
- Verification Status: VERIFIED
- Version Label: raman-offline-numpy-scipy-v1

## Scope

在 MSI 的新 image 中运行 3 次 fresh reference→Verifier,每轮另用 fresh container 检查 unsolved baseline.
全程 `network: none`,固定 2 CPU / 4 GiB;reference 和 Verifier timeout 均为 900s.
不修改 upstream `solution/solve.sh` 或评分,不调用 Agent / LLM,不修改 canonical workload 或 Agent service.
只在 reference 结束后注入 private tests;source 和 logs 随本报告保存,不会依赖其他 validation 临时目录.

Success criteria: 三次 reference reward=1,三次 baseline reward=0,已装 `numpy==2.3.1` / `scipy==1.16.0`,
image 安装报告包含两者 wheel SHA256,两阶段 network 均为 none,source hashes 不变且六个 owned containers 收尾完成.
本报告验证环境和 reference path,不代表 Agent 独立求解通过.

## Reproduction

```bash
python3 validate.py \
  --source source \
  --source-manifest source-manifest.json \
  --output run \
  --image-id sha256:579fb8b1cade23bc6474b743f4d3d759dec667caa5b27db23841ccb0572f7f06
```

在保存本目录的任意位置执行,或为三个路径传入绝对路径.`run` 必须不存在,source 和 output 不可互相嵌套.
`--image-id` 必须与批准后的 `effbench/tb2-raman-fitting:offline-numpy-scipy-v1` 一致.
不自动重试失败,不覆盖既有输出.每条 Docker command 的 argv,UTC timestamp,timeout,stdout,stderr 和 exit code 均留存.

## Monitoring

保持 SSH session,每 30s 检查 process 和 step log.除硬 timeout 外,异常只报告,不自动终止运行或改评分.

## Result

2026-09-09 18:49:02–18:50:12 UTC 在 MSI 完成,process exit=0,总计 70.28s.

| Case | Reward | Reference Duration | Cleanup |
| --- | ---: | ---: | --- |
| baseline-1 | 0 | N/A | completed |
| round-1 | 1 | 5.24s | completed |
| baseline-2 | 0 | N/A | completed |
| round-2 | 1 | 5.24s | completed |
| baseline-3 | 0 | N/A | completed |
| round-3 | 1 | 5.27s | completed |

六个 containers 的 `HostConfig.NetworkMode` 和唯一 network attachment 均为 `none`.
新 image 中不存在 `/solution`;reference 前后 private `/tests` 均不存在,只在评分前注入.
三轮原 `solve.sh` 直接执行通过,pip 报 `Requirement already satisfied`,没有依赖下载.
唯一 stderr 是 upstream reference 的常规 root pip warning,无 crash,timeout 或 OOM.
每次 Verifier 均通过 3 个原 assertions;三份 `results.json` 内容和 SHA256 完全相同.
在 AOC 拉回后重新核验 379 个 log hashes 和 27 个 source hashes,全部匹配.
最终只读查询专属 label `effbench.validation=1ad276ee28`,返回为空,六个 owned containers 均已收尾.

### Provenance

- Image ID: `sha256:579fb8b1cade23bc6474b743f4d3d759dec667caa5b27db23841ccb0572f7f06`.
- Result: [run/task-result.json](run/task-result.json),SHA256 `e513ca84e57552248b27ba3cdebe2ae4dc822fb7a3952590de28ed81196f9e02`.
- Output SHA256: `81ac76d0cf41e5f7e5f046fc47d11c2a07ff06c8cda00cea45be72a4bd046a6c`.
- Install report: [round-1/raman-packages.json](run/round-1/raman-packages.json),SHA256 `5b2f4a07c7e335cffbb1125fba1df6c4511997d5cd702d0a974da614282d0406`.
- NumPy wheel SHA256: `5902660491bd7a48b2ec16c23ccb9124b8abfd9583c5fdfa123fe6b421e03de1`.
- SciPy wheel SHA256: `1d8747f7736accd39289943f7fe53a8333be7f15a82eea08e4afe47d79568c32`.

本次只验证此 MSI x86-64 / Python 3.13 image.跨设备或重建 image 后需重新核对 package wheel 和 image provenance.
本目录未修改 AOC/MSI canonical workload 的 readiness,也未触碰 Agent service 或其他实验容器.
