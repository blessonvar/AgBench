# Raman Runtime Network Validation

## Material Passport

- Origin Skill: academic-research-suite / experiment-agent
- Origin Mode: run
- Origin Date: 2026-09-09
- Verification Status: VERIFIED
- Version Label: raman-runtime-network-v1

## Result

2026-09-09 18:21:51–18:25:07 UTC 在 MSI 当前 adapted image 执行,process exit=0.

| Case | Reward | Reference Duration |
| --- | ---: | ---: |
| baseline | 0 | N/A |
| round-1 | 1 | 53.44s |
| round-2 | 1 | 51.71s |
| round-3 | 1 | 51.61s |

四个 fresh containers 各限制为 2 CPU / 4 GiB.三个 reference 分别完整执行 `solution/solve.sh`,
通过 bridge 安装 `numpy==2.3.1` 和 `scipy==1.16.0`.每轮 reference 前后 `/tests` 不存在,
结束后断开 bridge,再注入 Verifier;原 3 个 assertions 均通过.
三轮 `results.json` 完全一致.所有 owned containers 已清理,无 OOM,没有自动重试或评分修改.
这验证 `solution_path`,不代表 Agent capability result.

## Evidence Boundary

- [run/task-result.json](run/task-result.json):image ID,四轮结果,27 个 source hashes 和 257 个 raw log hashes.
- `run/`:原样归档全部命令,stdout/stderr,Verifier logs 和输出,没有只摘录成功结果.
- [source-manifest.json](source-manifest.json) 和 `source/`:执行时完整独立 source 快照.
- [validate.py](validate.py):实际执行的 harness 原始 bytes.其中绝对路径只记录当时 MSI staging 位置,
  不参与 workload 执行或本地 evidence 核验.

Source 快照的 README 和 import-manifest 保留验证前的 `staged/0`,不回写成 `ready`.
当前 workload 的 readiness 只匹配该快照中的 execution files,排除 README 和 import-manifest 等状态文档;
报告内原始 source hashes 全部保留并针对归档快照核验,不伪造文档更新前后的完整 source 相等.
移动 workload 后仍可读取和核验所有证据,不依赖旧 `results/`,MSI 或其他临时目录.

Image ID: `sha256:52279afe7f5985e6dd326e4bfe1abda8524cca92e4949835c4d9acedd30eaac9`.
Report SHA256: `7c627b582a16917bd7f3b8931c19f2091b005bcd09ae9a0ccdf6ee52948a60a5`.
Harness SHA256: `783619a45e0dd1bb987d563b8fb246edb44e6778b6a4a49c54780c6d80027cde`.

## Check

```bash
uv run --project runner pytest tests/unit/research/terminal_bench_2_selection/test_raman_readiness.py
```

测试只读取归档 bytes,不执行 Docker 或 reference.需要重新执行时,应以新输出目录运行独立 validation,
不修改本归档或把旧 reward 作为新运行结果.
