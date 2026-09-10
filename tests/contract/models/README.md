# Model Download Contracts

`test_download.py` 验证 `models/download.py` 向 HF 传入固定 revision 和 local_dir,
主模型/子目录/MTP 的路径映射,已有文件复用与不同内容拒绝,下载校验失败和非预期返回路径拒绝,
以及 serving path 覆盖和配置越界/重命名拒绝.使用小型 fixtures 与 fake HF client,不下载真实权重.
下载和 serving 使用同一显式模型根目录,不受 cwd 影响.

```bash
uv run --project runner pytest tests/contract/models
```
