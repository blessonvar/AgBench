"""Validate parsing and reference boundaries with actual attachments, without models or Docker."""

from io import BytesIO
import json
import math
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[4]
GAIA = ROOT / "tasks/agtasks"
APPLICANTS = GAIA / "gaia-bfcd99e1-0690-4b53-a85c-0174a8629083"
PDB = GAIA / "gaia-7dd30055-0198-452e-8c25-f73dbe27dcb8"


@pytest.mark.parametrize("task,suffix,expected,dependencies", [
    (APPLICANTS, "zip", "17", ("pypdf", "openpyxl")),
    (PDB, "pdb", "1.46", ("Bio",)),
    (GAIA / "gaia-e142056d-56ab-4352-b091-b56054bd1359", None, "12000", ()),
])
def test_reference_shell_entrypoint(tmp_path: Path, task: Path, suffix: str | None,
                                   expected: str, dependencies: tuple) -> None:
    for module in dependencies:
        pytest.importorskip(module)
    output = tmp_path / "answer.txt"
    command = ["bash", str(task / "solution/solve.sh"), "--output", str(output)]
    if suffix is not None:
        command += ["--input", str(task / "environment/workspace" / json.loads((task / "environment/assets.json").read_text())["file"])]
    env = {**os.environ, "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]}
    subprocess.run(command, check=True, capture_output=True, text=True, env=env, timeout=30)
    assert output.read_text() == expected


@pytest.mark.parametrize("task,dependencies", [
    (APPLICANTS.name, ("pypdf", "openpyxl")),
    (PDB.name, ("Bio",)),
    ("gaia-6359a0b1-8f7b-499b-9336-840f9ab90688", ("PIL",)),
    ("gaia-1f975693-876d-457b-a649-393859e79bf3", ()),
])
def test_real_input_preflight(task: str, dependencies: tuple) -> None:
    for module in dependencies:
        pytest.importorskip(module)
    if not dependencies and (not shutil.which("ffmpeg") or not shutil.which("ffprobe")):
        pytest.skip("real Audio preflight requires ffmpeg and ffprobe")
    environment = GAIA / task / "environment"
    asset = json.loads((environment / "assets.json").read_text())
    check = runpy.run_path(str(environment / "preflight.py"))["validate_input"]
    assert check(environment / "workspace" / asset["file"])["input_sha256"] == asset["sha256"]


def test_applicants_reference_uses_real_inputs_and_reacts_to_changes(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    openpyxl = pytest.importorskip("openpyxl")
    solve = runpy.run_path(str(APPLICANTS / "solution/solve.py"))["solve"]
    source = APPLICANTS / "environment/workspace" / json.loads((APPLICANTS / "environment/assets.json").read_text())["file"]
    assert solve(source) == 17
    with ZipFile(source) as archive:
        pdf = archive.read("Job Listing.pdf")
        book = openpyxl.load_workbook(BytesIO(archive.read("Applicants.xlsx")))
    sheet = book.active
    for row in sheet.iter_rows(min_row=2):
        if row[0].value == "Nabil Bates":
            assert row[4].value == 1
            row[4].value = 3
            break
    else:
        raise AssertionError("expected control applicant missing")
    updated = BytesIO()
    book.save(updated)
    book.close()
    changed = tmp_path / "changed.zip"
    with ZipFile(changed, "w") as archive:
        archive.writestr("Job Listing.pdf", pdf)
        archive.writestr("Applicants.xlsx", updated.getvalue())
    assert solve(changed) == 16
    with pytest.raises(FileNotFoundError):
        solve(tmp_path / "missing.zip")
    with ZipFile(changed, "w") as archive:
        archive.writestr("Applicants.xlsx", updated.getvalue())
    with pytest.raises(KeyError):
        solve(changed)


def test_pdb_reference_matches_independent_fixed_columns_and_changed_input(tmp_path: Path) -> None:
    pytest.importorskip("Bio")
    solve = runpy.run_path(str(PDB / "solution/solve.py"))["solve"]
    source = PDB / "environment/workspace" / json.loads((PDB / "environment/assets.json").read_text())["file"]
    lines = [line for line in source.read_text().splitlines() if line.startswith("ATOM  ")][:2]
    coordinates = [tuple(float(line[start:start + 8]) for start in (30, 38, 46)) for line in lines]
    distance = math.dist(*coordinates)
    assert distance == pytest.approx(1.4564178658613103, abs=1e-12)
    assert solve(source) == f"{distance:.2f}" == "1.46"
    assert (PDB / "tests/expected_answer.txt").read_text().strip() == "1.46"
    changed = tmp_path / "changed.pdb"
    first = lines[0][:30] + f"{0:8.3f}{0:8.3f}{0:8.3f}" + lines[0][54:]
    second = lines[1][:30] + f"{3:8.3f}{4:8.3f}{0:8.3f}" + lines[1][54:]
    changed.write_text(first + "\n" + second + "\nEND\n")
    assert solve(changed) == "5.00"
    changed.write_text(first + "\nEND\n")
    with pytest.raises(ValueError, match="at least two"):
        solve(changed)
    with pytest.raises(FileNotFoundError):
        solve(tmp_path / "missing.pdb")
