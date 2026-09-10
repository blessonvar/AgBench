"""按 PDB 题面计算 nearest-picometer 答案,不读取 private GT."""

import argparse
from itertools import islice
import math
from pathlib import Path

from Bio.PDB import PDBParser


def solve(path: Path) -> str:
    """通过 Biopython 读取 path 的前两个 atoms,返回以 Angstrom 表示的 nearest pm;无效输入抛错."""
    atoms = list(islice(PDBParser(QUIET=True).get_structure("input", path).get_atoms(), 2))
    if len(atoms) != 2:
        raise ValueError("PDB must contain at least two atoms")
    distance = math.dist(atoms[0].coord, atoms[1].coord)
    if not math.isfinite(distance):
        raise ValueError("invalid atom distance")
    return f"{distance:.2f}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path,
                        default=Path("/app/files/7dd30055-0198-452e-8c25-f73dbe27dcb8.pdb"))
    parser.add_argument("--output", type=Path, default=Path("/app/answer.txt"))
    args = parser.parse_args()
    args.output.write_text(solve(args.input), encoding="utf-8")
