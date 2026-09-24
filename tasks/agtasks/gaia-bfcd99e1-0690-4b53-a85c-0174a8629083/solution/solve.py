"""Compute answers from PDF qualifications and XLSX applicants without reading private GT."""

import argparse
from io import BytesIO
import math
from pathlib import Path
import re
from zipfile import ZipFile

from openpyxl import load_workbook
from pypdf import PdfReader


HEADERS = ("Name", "Degree Field", "Degree Level", "Experience (Years)",
           "Publications", "Lab Trained (Y/N)", "Citizen (Y/N)",
           "Programming Lang", "Second Language")
DEGREE_RANK = {"Associate": 1, "Bachelor": 2, "Master": 3, "Ph. D.": 4}


def _alternatives(text: str) -> set[str]:
    return {item.strip() for item in re.split(r",\s*(?:or\s+)?|\s+or\s+", text)}


def parse_requirements(text: str) -> dict:
    """Parse seven PDF qualifications; raise ValueError for unknown or duplicate rules."""
    if text.count("Qualifications:") != 1 or text.count("How to Apply:") != 1:
        raise ValueError("missing qualification section")
    section = text.split("Qualifications:", 1)[1].split("How to Apply:", 1)[0]
    bullets = [" ".join(item.split()) for item in section.split("\u2022") if item.strip()]
    rules: dict = {}
    for item in bullets:
        if match := re.fullmatch(r"Masters Degree or higher in (.+)", item):
            key, value = "degree", _alternatives(match[1].casefold())
        elif match := re.fullmatch(r"(\d+)\+ years of experience", item):
            key, value = "experience", int(match[1])
        elif item == "Training with laboratory equipment":
            key, value = "lab", True
        elif match := re.fullmatch(r"(\d+)\+ publications in the field of biotechnology", item):
            key, value = "publications", int(match[1])
        elif item == "Citizenship in X Country":
            key, value = "citizen", True
        elif match := re.fullmatch(r"(.+) experience", item):
            key, value = "programming", _alternatives(match[1])
        elif match := re.fullmatch(r"(\d+)\+ second language", item):
            key, value = "second_language", int(match[1])
        else:
            raise ValueError(f"unsupported qualification: {item}")
        if key in rules:
            raise ValueError(f"duplicate qualification: {key}")
        rules[key] = value
    expected = {"degree", "experience", "lab", "publications", "citizen",
                "programming", "second_language"}
    if set(rules) != expected:
        raise ValueError("incomplete qualification rules")
    return rules


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"invalid numeric applicant value: {value!r}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"invalid numeric applicant value: {value!r}")
    return float(value)


def missing_qualifications(row: dict, rules: dict) -> tuple[str, ...]:
    """Return an applicant's unmet PDF bullet IDs; raise ValueError for invalid numeric/boolean values."""
    for field in ("Lab Trained (Y/N)", "Citizen (Y/N)"):
        if row[field] not in {"Y", "N"}:
            raise ValueError(f"invalid Y/N value: {field}")
    language = row["Second Language"]
    languages = [] if language in {None, "", "N/A"} else str(language).split(",")
    conditions = {
        "degree": (DEGREE_RANK.get(row["Degree Level"], 0) >= DEGREE_RANK["Master"]
                   and str(row["Degree Field"]).casefold() in rules["degree"]),
        "experience": _number(row["Experience (Years)"]) >= rules["experience"],
        "lab": row["Lab Trained (Y/N)"] == "Y",
        "publications": _number(row["Publications"]) >= rules["publications"],
        "citizen": row["Citizen (Y/N)"] == "Y",
        # The workbook cell is a language label, not a Fortran substring match.
        "programming": row["Programming Lang"] in rules["programming"],
        "second_language": len(languages) >= rules["second_language"],
    }
    return tuple(key for key, matched in conditions.items() if not matched)


def solve(path: Path) -> int:
    """Read PDF/XLSX from a ZIP and count applicants missing exactly one criterion; raise on invalid input."""
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError("invalid ZIP member CRC")
        pdf = PdfReader(BytesIO(archive.read("Job Listing.pdf")))
        rules = parse_requirements("\n".join(page.extract_text() for page in pdf.pages))
        book = load_workbook(BytesIO(archive.read("Applicants.xlsx")),
                             read_only=True, data_only=True)
        try:
            if len(book.worksheets) != 1:
                raise ValueError("expected exactly one applicant sheet")
            rows = iter(book.active.values)
            if tuple(next(rows, ())) != HEADERS:
                raise ValueError("unexpected applicant headers")
            applicants = [dict(zip(HEADERS, values, strict=True))
                          for values in rows if any(value is not None for value in values)]
        finally:
            book.close()
    if not applicants:
        raise ValueError("no applicants")
    return sum(len(missing_qualifications(row, rules)) == 1 for row in applicants)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path,
                        default=Path("/app/files/bfcd99e1-0690-4b53-a85c-0174a8629083.zip"))
    parser.add_argument("--output", type=Path, default=Path("/app/answer.txt"))
    args = parser.parse_args()
    answer = solve(args.input)
    args.output.write_text(str(answer), encoding="utf-8")
