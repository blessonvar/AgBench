"""Validate Applicants reference qualification rules without changing upstream assertions."""

from pathlib import Path
import runpy

import pytest

pytest.importorskip("pypdf")
pytest.importorskip("openpyxl")

ROOT = Path(__file__).resolve().parents[4]
REFERENCE = runpy.run_path(str(ROOT / "tasks/agtasks/gaia-bfcd99e1-0690-4b53-a85c-0174a8629083/solution/solve.py"))
TEXT = """Qualifications:
• Masters Degree or higher in biology, biochemistry, or biotechnology
• 3+ years of experience
• Training with laboratory equipment
• 3+ publications in the field of biotechnology
• Citizenship in X Country
• C++, C#, or Fortran experience
• 1+ second language
How to Apply:
"""


@pytest.fixture
def applicant() -> dict:
    return dict(zip(REFERENCE["HEADERS"],
                    ("Example", "Biology", "Master", 3, 3, "Y", "Y", "Fortran", "Spanish"),
                    strict=True))


def test_reads_thresholds_and_exact_language_choices() -> None:
    rules = REFERENCE["parse_requirements"](TEXT.replace("3+ years", "5+ years"))
    assert rules["experience"] == 5
    assert rules["programming"] == {"C++", "C#", "Fortran"}


@pytest.mark.parametrize("change", [
    lambda text: text.replace("• 1+ second language", ""),
    lambda text: text.replace("• 1+ second language", "• 1+ second language\n• 1+ second language"),
    lambda text: text.replace("Training with laboratory equipment", "Unknown qualification"),
])
def test_rejects_unknown_missing_and_duplicate_rules(change) -> None:
    with pytest.raises(ValueError):
        REFERENCE["parse_requirements"](change(TEXT))


def test_degree_field_and_level_form_one_qualification(applicant: dict) -> None:
    applicant.update({"Degree Level": "Bachelor", "Degree Field": "Accounting"})
    assert REFERENCE["missing_qualifications"](applicant, REFERENCE["parse_requirements"](TEXT)) == ("degree",)


def test_programming_match_is_not_a_substring(applicant: dict) -> None:
    rules = REFERENCE["parse_requirements"](TEXT)
    assert REFERENCE["missing_qualifications"](applicant, rules) == ()
    applicant["Programming Lang"] = "JavaSFortranript"
    assert REFERENCE["missing_qualifications"](applicant, rules) == ("programming",)
    applicant["Citizen (Y/N)"] = "N"
    assert set(REFERENCE["missing_qualifications"](applicant, rules)) == {"citizen", "programming"}


@pytest.mark.parametrize("value", [None, "3", True, -1, float("nan")])
def test_rejects_invalid_numeric_cells(applicant: dict, value: object) -> None:
    applicant["Experience (Years)"] = value
    with pytest.raises(ValueError, match="numeric"):
        REFERENCE["missing_qualifications"](applicant, REFERENCE["parse_requirements"](TEXT))
