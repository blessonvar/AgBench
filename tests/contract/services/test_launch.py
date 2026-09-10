"""Validate serving configuration conversion to argv without GPUs or models."""
from pathlib import Path
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]


def test_launch_optional_draft_and_quoted_arguments(tmp_path):
    probe = tmp_path / "probe.py"
    probe.write_text("import json,sys; print(json.dumps(sys.argv[1:]))")
    script = tmp_path / "launch.sh"
    script.write_text((ROOT / "services/llama-cpp/launch.sh").read_text().replace(
        "exec /app/llama-server", f'exec "{sys.executable}" "{probe}"'))
    env = {**os.environ, "LLAMA_MODEL_FILE": "custom model.gguf", "LLAMA_MODEL_ALIAS": "custom",
           "LLAMA_CTX_SIZE": "131072", "LLAMA_DRAFT_FILE": ""}
    def launch():
        result = subprocess.run(["sh", str(script)], env=env, check=True, capture_output=True, text=True)
        return json.loads(result.stdout)
    args = launch()
    assert args[args.index("--model") + 1] == "/models/custom model.gguf"
    assert args[args.index("--ctx-size") + 1] == "131072"
    assert "--model-draft" not in args
    env["LLAMA_DRAFT_FILE"] = "draft model.gguf"
    args = launch()
    assert args[args.index("--model-draft") + 1] == "/models/draft model.gguf"
    assert args[args.index("--spec-type") + 1] == "draft-mtp"
