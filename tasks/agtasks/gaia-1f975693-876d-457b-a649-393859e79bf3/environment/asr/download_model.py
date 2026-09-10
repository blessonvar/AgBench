"""仅在 image build 下载固定 model assets,流式验证 size/SHA256,不处理任务录音."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
FILES = {"config.json", "model.bin", "tokenizer.json", "vocabulary.txt"}


def download_model(manifest_path: Path, output: Path) -> dict:
    """下载 manifest 的四个固定文件到 output;网络/hash/size 错误直接失败,仅替换已验证文件."""
    spec = json.loads(manifest_path.read_text(encoding="utf-8"))
    if set(spec["files"]) != FILES or len(spec["revision"]) != 40:
        raise ValueError("invalid immutable model manifest")
    output.mkdir(parents=True, exist_ok=True)
    verified = {}
    for name, expected in spec["files"].items():
        url = f"https://huggingface.co/{spec['repository']}/resolve/{spec['revision']}/{name}?download=true"
        temporary = None
        try:
            digest, count = hashlib.sha256(), 0
            with tempfile.NamedTemporaryFile(dir=output, prefix=".download-", delete=False) as target:
                temporary = Path(target.name)
                with urlopen(url, timeout=120) as source:
                    while block := source.read(1024 * 1024):
                        count += len(block)
                        if count > expected["bytes"]:
                            raise ValueError(f"model asset exceeds expected size: {name}")
                        target.write(block)
                        digest.update(block)
            if count != expected["bytes"] or digest.hexdigest() != expected["sha256"]:
                raise ValueError(f"model asset size/SHA256 mismatch: {name}")
            temporary.chmod(0o444)
            temporary.replace(output / name)
            verified[name] = {"bytes": count, "sha256": digest.hexdigest()}
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return {"repository": spec["repository"], "revision": spec["revision"], "verified": verified}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "model.json")
    parser.add_argument("--output", type=Path, default=ROOT / "model")
    args = parser.parse_args()
    print(json.dumps(download_model(args.manifest, args.output), sort_keys=True))
