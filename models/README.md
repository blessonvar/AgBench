# Model Profiles

`agbench.toml` 的 `model_profile` 选择一份 YAML,路径相对 project root.
Agent 的 `local`/`cloud` 引用和 `agbench serving` 使用同一份文件,不依赖模型文件名或 GPU backend.

## Quick Start

复制 `qwen-q6-deepseek-flash.yaml` 为自己的 profile,修改模型字段,然后更新 `agbench.toml`:

```toml
model_profile = "models/my-model.yaml"
```

无需修改四种 Agent declarations.只有 local serving 使用 GGUF;cloud 模型由 Pi provider 调用.

## Schema

`schema_version: 1`,必填 `local` 和 `cloud` mappings.

| Field | Meaning |
| --- | --- |
| `local.alias` | HTTP model ID,用于 serving alias 和 Pi `local/<alias>` selector |
| `local.context_window`,`local.max_tokens` | 正整数;output 不得超过 context |
| `local.reasoning`,`local.thinking` | reasoning capability 与 Pi level;不支持 reasoning 时 level 必须为 `off` |
| `local.compatibility` | 可选 Pi OpenAI-compatible adapter settings,缺省为空 mapping |
| `local.serving.model_file` | 相对设备模型根目录的 GGUF path,禁止越界 |
| `local.serving.draft_file`,`draft_max` | 可选 MTP draft path 和长度;不设 draft_file 时关闭 MTP |
| `local.serving.chat_template_kwargs` | 可选 chat template 参数 mapping |
| `cloud.model`,`cloud.thinking` | Pi provider/model selector 与 reasoning level |
| `cloud.credential_environment` | 只填写允许继承的 credential variable names,不得填写 secret values |

例如普通非 reasoning 模型应使用 `reasoning: false`,`thinking: off`,`compatibility: {}`,
并移除 Qwen 的 draft 和 chat template 参数.不同 API 的实际能力需按 provider contract 声明.
模型参数由 `agbench_runner.models` 验证并转换;`PI_LOCAL_COMPAT` 仅为内部 transport,不在 Agent YAML 中填写.

## Download Local Models

在 repository root 准备设备文件.示例显式设置 `LLAMA_MODEL_ROOT=.data/models`.
下载和 serving 将相对路径按项目根目录解析,也支持绝对路径.代码不提供模型目录回退值.
`.data/` 已从 Git 和 Docker build context 排除:


```bash
cp services/llama-cpp/device.env.example services/llama-cpp/device.env
uv run models/download.py --dry-run
uv run models/download.py
```

`download.py` 是独立脚本,不是 AgBench CLI 子命令.uv 按脚本内 dependency metadata 安装
Hugging Face Hub 和 PyYAML,无需将下载工具加入 Runner dependencies.
它自动读取 `agbench.toml` 选择的 profile 和默认 device.env;
可用 `--device-env PATH` 选择其他文件.参数相对 project root 解析.

`local.download` 是 download entries list,每项包含 `repo_id`,`revision`,`filename`,`path`,`sha256`.
`revision` 必须为完整 Git commit,`filename` 是仓库内相对文件路径,`path` 是模型根目录下的目标路径.
使用 HF `local_dir` 直接下载,因此 `path` 的尾部必须完整保留 `filename`,不支持下载时重命名.
例如 `filename=subdir/model.gguf` 可对应 `path=my-model/subdir/model.gguf`.
所有 serving main/draft paths 必须有下载项;分片模型需要逐项列出所有 shards.
当前 profile 使用 [Unsloth Q6](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/blob/4ca720788d1e01f1bff70c033e0d0028fd02e502/Qwen3.8-27B-UD-Q6_K_L.gguf)
和 [ggml-org MTP](https://huggingface.co/ggml-org/Qwen3.8-27B-GGUF/blob/0669b98607d47046c7c2b3f801011d54a08cfccf/mtp-Qwen3.8-27B-Q4_0.gguf) 的固定版本和 SHA-256.

已存在且 SHA-256 一致的文件直接复用,无需请求下载;已有不同内容的文件报错,不主动覆盖.
HF 通过 `local_dir` 将文件直接下载到 serving 使用的位置,在该目录下的 `.cache/huggingface/`
保存下载元信息和临时文件.脚本不创建独立 Hub 权重缓存,不再自行 hard link,复制或 rename 模型.
临时文件和下载锁交给 HF 管理,完成后脚本再验证 SHA-256.校验失败返回非零退出,
保留文件供检查,需移走失败文件后重试.下载命令应成功结束后再启动 serving.
`--dry-run` 只验证并打印下载计划,不下载权重或写入模型目录.
访问受限仓库可使用 Hugging Face 本地登录或 `HF_TOKEN`,不把 token 写进 profile.
