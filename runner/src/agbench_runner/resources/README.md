# Container Resource Measurement

该module在experiment window内采样host和带`agbench.role` Docker label的containers.它只负责system resource observation,不负责Agent event timing,correctness或request attribution.

## Public Entry Points

- `agbench_runner.resources.ResourceCollector`:collector orchestration API.
- `agbench_runner.resources.collector.collect_until_signal`:将`SIGINT`和`SIGTERM`转换为graceful artifact finalization.
- `agbench_runner.resources.serving.ServingMetricsReader`:读取trusted loopback llama.cpp Prometheus metrics.
- CLI `agbench resources collect`:面向experiment execution的foreground collector.

## Quick Start

先启动长期LLM service和可选的长期Agent service,再启动collector:

```bash
uv run --project runner agbench resources collect \
  --experiment-id qwen-concurrency-01 \
  --interval-ms 100
```

在另一个shell中启动任意数量的attempts.实验结束后向collector发送`SIGTERM`或按`Ctrl-C`.Artifacts写入:

```text
.agbench/experiments/qwen-concurrency-01/
├── experiment.json
├── resources.jsonl
└── resources.jsonl
```

## Measurement Boundary

Container roles通过`agbench.role` label区分:

- `llm-service`:长期LLM inference container,记录cgroup total和serving metrics.
- `agent-service`:长期Agent service container,计入Agent total.
- `agent`:ephemeral Agent container,计入Agent total.
- `workload`:按`agbench.attempt_id`和`agbench.node_id`独立汇总.

Host scope记录整机CPU,memory和唯一一份device-wide NVIDIA/AMD GPU metrics.Runner process和Host MCP gateway不作为独立scope,但其资源会体现在host total中.Collector首先枚举已有scopes,然后通过Docker events跟踪并发container start/die.每个physical container每个sampling tick只读取一次.

## Metric Semantics

Docker events使用initial enumeration前的`--since` watermark,重放枚举与订阅之间的start/die
events;重复start按container ID去重.该恢复依赖Docker保留的event history,不是任意长断线的补采.

- CPU使用`cpu.stat` cumulative counters;percentage允许超过100%,表示多个logical CPUs.
- Memory使用`memory.current`和`memory.stat`;`file_bytes`表示page cache,不是physical disk traffic.
- Disk使用`io.stat` physical block I/O counters.
- Network从独立container network namespace的`/proc/<pid>/net/dev`读取non-loopback cumulative counters.`host`和`container:<id>`network modes标记为`shared_namespace`,不产生不可归因的container network metrics.
- Host CPU和memory来自`/proc/stat`与`/proc/meminfo`.Host CPU utilization以整机total CPU time为分母,范围为0%-100%.
- GPU自动使用NVML或amdgpu sysfs,每个sampling tick只写入一次`host_sample`.若native cumulative energy可用则使用其delta,否则对power samples做trapezoidal integration.没有energy counter或有效power interval时,`energy_mj`和`energy_source`为null.
- Serving使用`agbench.metrics_url`声明的loopback Prometheus endpoint,记录prompt/cache/decode counters和active/deferred request gauges.默认约250 ms采样.
- Duration和rates只使用monotonic timestamps.Wall clock仅用于logs correlation.
- 同一sampling tick的`host_sample`,container `sample`和同步error records共享相同`sample_index`,`observed_at`,`unix_ns`与`monotonic_ns`.
- Serving HTTP 每个scope最多一个in-flight request,超时10s,不会阻塞host/container/GPU采样.慢响应期间不补造或重复旧snapshot.
  `serving_sample`/`serving_error`使用响应完成时的timestamps,`sample_index`关联发起tick,并记录`request_started_monotonic_ns`和`request_duration_ms`.
  Collector停止时等待in-flight请求结束后关闭writer;scope已结束的响应不再写入.

Raw `resources.jsonl` 是公开原始记录,分析汇总由仓库外工具执行.
Experiment ID不得复用;collector拒绝覆盖已有artifacts.

## AMD Telemetry

395 无需安装额外 Python GPU package.Collector 在 Host 读取
[`amdgpu sysfs`](https://docs.kernel.org/gpu/amdgpu/driver-misc.html):
`gpu_busy_percent`,`mem_info_vram_used`,`mem_info_vram_total`,以及可用的 GTT gauges 和
`mem_busy_percent`.VRAM bytes 表示 driver 管理的显存分区;UMA 设备不能将其与 Host memory
简单相加.`memory_utilization_percent`表示 memory busy,不是显存容量占用比例.

AMD metadata 的 `backend` 为 `amdgpu_sysfs`,`uuid` 为 `amd-pci:<PCI address>`,标识本机
PCI topology,不是 hardware serial.不依赖可能变化的 `cardN` 编号,不重复枚举 display connectors.
必需字段缺失或读取失败保存在该 device sample 的 `read_errors`,不填零且不丢弃其他字段.
AMD power/energy 和 thermal metrics 暂不采集,避免将 APU package power 当成独立 GPU power.
