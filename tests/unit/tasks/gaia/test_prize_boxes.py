"""Validate maximin outcomes under empty-box and per-box minimum constraints without deriving answers from ground truth."""

from pathlib import Path
import runpy

import pytest

ROOT = Path(__file__).resolve().parents[4]
TASK = ROOT / "tasks/agtasks/gaia-e142056d-56ab-4352-b091-b56054bd1359"
SOLVE = runpy.run_path(str(TASK / "solution/solve.py"))["guaranteed_coins"]


@pytest.mark.parametrize("minimum,expected", [(0, 12), (1, 14), (2, 16)])
def test_minimum_per_box_changes_guarantee(minimum: int, expected: int) -> None:
    assert SOLVE(minimum) == expected


@pytest.mark.parametrize("minimum", [-1, True, 0.5, 11])
def test_invalid_or_impossible_constraint_fails(minimum) -> None:
    with pytest.raises(ValueError):
        SOLVE(minimum)


def test_current_instruction_and_gt_explicitly_allow_empty_boxes() -> None:
    assert "Boxes may be empty." in (TASK / "instruction.md").read_text()
    assert (TASK / "tests/expected_answer.txt").read_text().strip() == "12000"
