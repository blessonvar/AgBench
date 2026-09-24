# Model Profiles

`agbench.toml:model_profile` selects a YAML path relative to the project root. Agent `local`/`cloud`
roles and `agbench serving` use this profile independently of model filenames or GPU backend.

## Quick Start

Copy `qwen-q6-deepseek-flash.yaml`, edit its model fields, and select it:

```toml
model_profile = "models/my-model.yaml"
```

The four Agent declarations need no edits. Local serving uses GGUF; Pi providers call cloud models.

## Schema

Use `schema_version: 1` with required `local` and `cloud` mappings.

| Field | Meaning |
| --- | --- |
| `local.alias` | HTTP model ID and Pi `local/<alias>` selector |
| `local.context_window`, `local.max_tokens` | Positive integers; output cannot exceed context |
| `local.reasoning`, `local.thinking` | Reasoning capability and Pi level; non-reasoning models require `off` |
| `local.compatibility` | Optional Pi OpenAI-compatible settings, default empty mapping |
| `local.serving.model_file` | GGUF path within the device model root |
| `local.serving.draft_file`, `draft_max` | Optional MTP model and draft length; no file disables MTP |
| `local.serving.chat_template_kwargs` | Optional template parameters |
| `cloud.model`, `cloud.thinking` | Provider/model selector and reasoning level |
| `cloud.credential_environment` | Allowed credential variable names, never secret values |

A non-reasoning model normally uses `reasoning: false`, `thinking: off`, and `compatibility: {}`;
remove model-specific draft/template settings. Declare actual provider capabilities.
`agbench_runner.models` validates and resolves profiles. `PI_LOCAL_COMPAT` is internal transport,
not a field to duplicate in Agent YAML.

## Download Local Models

```bash
umask 0002
cp services/llama-cpp/device.env.example services/llama-cpp/device.env
uv run models/download.py --dry-run
uv run models/download.py
```

The example explicitly sets `LLAMA_MODEL_ROOT=.data/models`. Relative paths resolve from the project
root; absolute paths are supported. There is no implicit model-root fallback. `.data/` is excluded
from Git and Docker context.

`download.py` is a standalone uv script with Hugging Face Hub and PyYAML dependencies, not an AgBench
subcommand. It reads the selected profile and device env; `--device-env PATH` selects an alternative,
relative to the project root. `--dry-run` validates and prints a plan without downloading or writing.

Each `local.download` entry has `repo_id`, a full-commit `revision`, repository-relative `filename`,
model-root-relative `path`, and `sha256`. The target path must end in the complete filename because
HF `local_dir` preserves repository paths; for example `subdir/model.gguf` can target
`my-model/subdir/model.gguf`. List all main/draft files and all shards.
The included profile pins Unsloth Q6 and ggml-org MTP files and their hashes.

Matching existing files are reused without downloading. Mismatched existing files are rejected,
not overwritten. HF downloads directly into the serving location and stores metadata/temporary
files under `.cache/huggingface/`; the script creates no separate Hub weight cache or custom hard
links, copies, or renames. HF owns locks and temporary files. The script verifies SHA-256 after
completion, retaining mismatched files for inspection; move them aside before retrying. Finish the
download successfully before starting serving. Use local HF login or `HF_TOKEN` for gated repositories,
never embed secrets in profiles.
