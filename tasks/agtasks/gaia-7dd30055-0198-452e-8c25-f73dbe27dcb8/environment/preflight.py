"""Validate fixed PDB parsing with the required Biopython library, without answers."""

import argparse
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path

from Bio.PDB import PDBParser


def validate_input(path: Path) -> dict:
    """Check the file hash and atom coordinates; raise on missing or invalid input."""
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
