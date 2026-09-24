# Resource Measurement Unit Tests

- `test_cgroup.py`: cgroup v2 discovery, CPU/memory/block I/O/process accounting.
- `test_collector.py`: pre-enumeration event watermark and replay deduplication.
- `test_host.py`: Host CPU and memory normalization.
- `test_gpu.py`: NVIDIA/AMD discovery, PCI identity, connectors, missing values, and memory busy semantics.
- `test_network.py`: independent-namespace RX/TX and invalid-counter errors.
- `test_records.py`: JSONL envelope, sequence, and tick timestamps.
- `test_serving.py`: Prometheus normalization and trusted loopback boundary.
- `test_serving_sampling.py`: nonblocking slow HTTP, single-request backpressure, actual error time,
  ended-scope response discard, and shutdown drain.

No Docker or GPU is required. Real cgroup/NVML/amdgpu boundaries need device validation.

```bash
uv run --project runner pytest tests/unit/agbench/runner/resources
```
