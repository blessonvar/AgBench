#!/bin/sh
# Build argv from explicit environment configuration for both backends; never evaluate arbitrary shell commands.
set -eu
: "${LLAMA_MODEL_FILE:?Set LLAMA_MODEL_FILE relative to LLAMA_MODEL_ROOT}"
: "${LLAMA_MODEL_ALIAS:?Set LLAMA_MODEL_ALIAS}"
case "$LLAMA_MODEL_FILE" in /*|../*|*/../*|*/..) echo "Model path must stay inside /models" >&2; exit 2;; esac
set -- --model "/models/$LLAMA_MODEL_FILE" --alias "$LLAMA_MODEL_ALIAS" \
  --ctx-size "${LLAMA_CTX_SIZE:-65536}" --parallel "${LLAMA_PARALLEL:-8}" \
  --cache-type-k "${LLAMA_CACHE_TYPE_K:-q8_0}" --cache-type-v "${LLAMA_CACHE_TYPE_V:-q8_0}" \
  --n-gpu-layers "${LLAMA_GPU_LAYERS:-all}" --flash-attn "${LLAMA_FLASH_ATTN:-on}" \
  --batch-size "${LLAMA_BATCH_SIZE:-2048}" --ubatch-size "${LLAMA_UBATCH_SIZE:-512}" \
  --kv-unified --jinja --reasoning-preserve --metrics --host 0.0.0.0 --port 8080
if [ -n "${LLAMA_DRAFT_FILE:-}" ]; then
  case "$LLAMA_DRAFT_FILE" in /*|../*|*/../*|*/..) echo "Draft path must stay inside /models" >&2; exit 2;; esac
  set -- "$@" --model-draft "/models/$LLAMA_DRAFT_FILE" --spec-type draft-mtp \
    --spec-draft-n-max "${LLAMA_DRAFT_MAX:-2}" --n-gpu-layers-draft "${LLAMA_GPU_LAYERS:-all}"
fi
if [ -n "${LLAMA_CHAT_TEMPLATE_KWARGS:-}" ]; then
  set -- "$@" --chat-template-kwargs "$LLAMA_CHAT_TEMPLATE_KWARGS"
fi
if [ -n "${LLAMA_FIT:-}" ]; then
  set -- "$@" --fit "$LLAMA_FIT"
fi
exec /app/llama-server "$@"
