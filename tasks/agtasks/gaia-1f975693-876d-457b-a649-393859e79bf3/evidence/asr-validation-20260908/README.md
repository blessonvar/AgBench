# ASR Tool Validation

MSI 在独立目录 `results/asr-validation-20260908-dG4iH8/` 完成 full active Dockerfile build,
随后用同一个 canonical image ID 执行三轮 fresh-container 离线 CLI smoke.不运行 Agent,
不读取 GT,不执行 task Verifier,不生成 `answer.txt`,不能记为 oracle success.

## Results

| Round | CLI wall time (s) | Process peak RSS (MiB) | Cleanup |
| --- | ---: | ---: | --- |
| 1 | 40.849 | 803.184 | stopped |
| 2 | 40.840 | 803.562 | stopped |
| 3 | 40.869 | 803.141 | stopped |

三轮均为 `network:none`,2 CPU quota,2 GiB memory,no swap;`memory.events` 无 OOM.
CT2 实际 backend 为 `cpu/int8_float32`,`cpu_threads=2`,`num_workers=1`.此设置只定义
CT2 inference threading,不承诺全 process thread 数最多 2.三轮 transcript SHA256 相同,
但这里不判断内容与题目答案是否一致,也不推断其他输入或硬件的 transcript 一致性.

Image build elapsed 为 418.80 s,包含 layer cache 命中,不是 clean-cache build benchmark.
`build-time.txt` 的 RSS 是 Docker CLI process RSS,不是 ASR inference RSS.
Image reported size 为 883744804 bytes;runtime model files 总计 486098798 bytes.

## Evidence

- `task-result.json`:Validation scope,image ID 和本地 source hashes.
- `build.log`,`build-time.txt`:完整 image build 与 exit 0.
- `smoke-pytest.log`:真实 integration test `1 passed`,内部完成三轮.
- `smoke/image.json`,`smoke/summary.json`:实际 image,每轮 wall/RSS 与清理结果.
- `smoke/model-download.json`:Build 流式下载并验证的四个 model assets SHA256/size.
- `smoke/build-check.json`,`smoke/installed-packages.txt`:实际 CPU int8 backend 和安装版本.
- `smoke/{1,2,3}/`:完整 CLI stdout/stderr/JSON,命令时间,container limits,memory events 和 cleanup.

这些 evidence 仅存于 workload source 的 `evidence/`,不属于 Docker build context,不会预先
暴露给 Agent.重现命令和边界见 [`ASR CLI Integration Tests`](../../../../../tests/integration/workloads/gaia_asr/README.md).
本 revision 保持 `staged`,保留历史 decoder-only evidence,真实 input-driven reference 尚未实现.
