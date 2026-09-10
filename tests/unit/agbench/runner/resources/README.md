# Resource Measurement Unit Tests

该目录验证 experiment-level container resource measurement 的纯 runtime boundary.

- `test_cgroup.py`:验证 cgroup v2 path resolution,CPU,memory,block I/O 和 process accounting.
- `test_collector.py`:验证initial enumeration前的event watermark覆盖subscription race,以及重放start event去重.
- `test_host.py`:验证 host-wide CPU counters 和 memory gauges normalization.
- `test_gpu.py`:验证 NVIDIA/AMD discovery,PCI identity,connector 去重,缺失字段和 memory busy 语义.
- `test_network.py`:验证独立 network namespace 的 non-loopback RX/TX counters和无效counter的error boundary.
- `test_records.py`:验证 raw JSONL envelope,sequence 和 sampling tick timestamp contract.
- `test_serving.py`:验证llama.cpp Prometheus metrics normalization和trusted loopback boundary.

这些 Tests 不依赖 Docker daemon 或 GPU.真实 Docker,cgroup,NVML 和 amdgpu sysfs boundary 分别在 MSI/395 smoke 中验证.

- `test_serving_sampling.py`:验证慢HTTP响应不阻塞system ticks,单请求背压,错误的实际观测时间,scope结束后的响应丢弃和shutdown前排空.
