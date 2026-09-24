"""Validate fixed attachments and parser dependencies without private GT or answer generation."""

import argparse
import hashlib
from importlib.metadata import version
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook
from pypdf import PdfReader


def validate_input(path: Path) -> dict:
    """Check the hash, ZIP members, and document parsing; raise on failure."""
    asset = json.loads(Path(__file__).with_name("assets.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != asset["sha256"]:
        raise ValueError("input SHA256 mismatch")
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError("invalid ZIP member CRC")
        if set(archive.namelist()) != {"Job Listing.pdf", "Applicants.xlsx"}:
            raise ValueError("unexpected ZIP members")
        pdf = PdfReader(BytesIO(archive.read("Job Listing.pdf")))
        if not pdf.pages or not all(page.extract_text().strip() for page in pdf.pages):
            raise ValueError("PDF has no extractable text")
        book = load_workbook(BytesIO(archive.read("Applicants.xlsx")), read_only=True)
        try:
            if book.active.max_row < 2 or book.active.max_column != 9:
                raise ValueError("invalid applicant table shape")
            rows = sum(1 for _ in book.active.values)
        finally:
            book.close()
    return {"input_sha256": asset["sha256"], "pdf_pages": len(pdf.pages),
            "spreadsheet_rows": rows, "pypdf": version("pypdf"),
            "openpyxl": version("openpyxl")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path,
                        default=Path("/app/files/bfcd99e1-0690-4b53-a85c-0174a8629083.zip"))
    print(json.dumps(validate_input(parser.parse_args().path), sort_keys=True))
