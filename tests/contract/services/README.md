# Serving Contracts

`test_launch.py` replaces the model executable with an argv probe to check space-containing arguments,
optional MTP, and shared KV settings for both backends. No model or GPU is required.

## Commands

```bash
uv run --project runner pytest tests/contract/services
```
