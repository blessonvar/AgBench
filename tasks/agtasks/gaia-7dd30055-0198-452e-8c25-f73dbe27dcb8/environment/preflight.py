"""验证固定 PDB 可经题目指定的 Biopython 解析,不包含答案."""

import argparse
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path

from Bio.PDB import PDBParser


def validate_input(path: Path) -> dict:
    """检查 path 的 hash 和 atom coordinates,缺失或无效时抛出异常."""
    asset = json.loads(Path(__file__).with_name("assets.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != asset["sha256"]:
        raise ValueError("input SHA256 mismatch")
    atoms = list(PDBParser(QUIET=True).get_structure("input", path).get_atoms())
    if len(atoms) < 2 or not all(math.isfinite(float(v)) for atom in atoms for v in atom.coord):
        raise ValueError("invalid PDB coordinates")
    return {"input_sha256": asset["sha256"], "atoms": len(atoms),
            "biopython": version("biopython"), "numpy": version("numpy")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path,
                        default=Path("/app/files/7dd30055-0198-452e-8c25-f73dbe27dcb8.pdb"))
    print(json.dumps(validate_input(parser.parse_args().path), sort_keys=True))
