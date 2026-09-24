# Container Resource Measurement

Samples the Host and Docker containers labeled `agbench.role` during an experiment. This module owns
resource observation, not Agent timing, correctness, or per-request attribution.

## Public Entry Points

- `agbench_runner.resources.ResourceCollector`: collection orchestration.
- `agbench_runner.resources.collector.collect_until_signal`: graceful SIGINT/SIGTERM finalization.
- `agbench_runner.resources.serving.ServingMetricsReader`: trusted loopback Prometheus reads.
- `agbench resources collect`: foreground collection CLI.

## Quick Start

Start inference and optional Agent services first, then collect while attempts run in another shell:

```bash
umask 0002
uv run --project runner agbench resources collect --experiment-id qwen-concurrency-01 --interval-ms 100
```

Ctrl-C/SIGTERM finalizes `.agbench/experiments/qwen-concurrency-01/experiment.json` and
`resources.jsonl`. Experiment IDs cannot be reused; existing artifacts are not overwritten.

## Measurement Boundary

Roles distinguish `llm-service`, `agent-service`, ephemeral `agent`, and task `workload` containers.
Tasks retain attempt/node IDs. Host scope includes whole-machine CPU/memory and one device-wide GPU
sample per tick. Runner and gateway resources appear in Host totals, not separate scopes.
Initial enumeration is followed by Docker event tracking. An event watermark taken before enumeration
replays the subscription gap and deduplicates starts by container ID. Recovery depends on Docker's
retained event history, not arbitrary-duration disconnection. Each physical container is sampled once per tick.

## Metric Semantics

- CPU uses cumulative `cpu.stat`; container CPU percentages may exceed 100% across cores.
- Memory uses `memory.current/stat`; file bytes are page cache, not physical disk traffic.
- Disk uses `io.stat` block I/O counters.
- Network reads non-loopback `/proc/<pid>/net/dev` counters only for independent namespaces;
  host/shared modes are marked `shared_namespace`, not given unattributable per-container bytes.
- Host CPU/memory use `/proc/stat` and `/proc/meminfo`; Host CPU is normalized to 0%-100% of all CPUs.
- GPU uses NVML or amdgpu sysfs. Prefer native cumulative energy deltas, otherwise integrate valid
  power intervals. Unavailable energy and source are null, not zero.
- Serving samples loopback `agbench.metrics_url` prompt/cache/decode counters and active/deferred
  gauges at approximately 250 ms by default.
- Durations/rates use monotonic time; wall clocks are for correlation. System samples and synchronous
  errors share tick index and timestamps.
- Serving allows one in-flight request per scope, with a 10-second timeout, without blocking system
  ticks. Slow reads do not fabricate snapshots. Responses/errors use completion timestamps, originating
  `sample_index`, `request_started_monotonic_ns`, and `request_duration_ms`. Shutdown drains requests;
  responses for ended scopes are discarded.

Raw `resources.jsonl` is the record contract; external consumers perform analysis.

## AMD Telemetry

No additional Python GPU package is required on 395. Host amdgpu sysfs provides GPU busy, VRAM used/total,
available GTT gauges, and memory busy. UMA VRAM must not simply be added to Host RAM usage.
`memory_utilization_percent` means busy time, not capacity occupancy. Backend is `amdgpu_sysfs` and
identity `amd-pci:<PCI address>` identifies local topology, not a hardware serial. Do not depend on
unstable `cardN` names or enumerate connectors as devices. Missing fields become per-device read
errors without zero filling or dropping other fields. AMD power/energy/thermal data is currently
not collected, to avoid treating APU package power as independent GPU power.
