# Serving Contracts

`test_launch.py` 使用 argv probe 替换模型 binary,验证两个 backend 共用的启动脚本保留带空格参数,
可选 MTP 和 KV 配置.不调用模型或依赖 GPU.

```bash
uv run --project runner pytest tests/contract/services
```
