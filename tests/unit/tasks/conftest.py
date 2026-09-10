"""Provide original packaging bytes for source evidence; the import contract validates current packaging."""
import hashlib
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def source_bytes():
    """Return a source-byte reader that rejects deployment or historical content mismatches."""
    receipt = json.loads((ROOT / "tasks/agtasks/aoc-import.json").read_text())
    records = {item["id"]: item for item in receipt["tasks"]}
    def read(task, relative):
        record = records[task.name]
        for destination, change in record["packaging_changes"].items():
            if change["source_path"] == relative:
                assert hashlib.sha256((task / destination).read_bytes()).hexdigest() == change["sha256"]
                original = change["source_text"].encode()
                assert hashlib.sha256(original).hexdigest() == change["source_sha256"]
                return original
        if relative in record["removed_files"]:
            assert not (task / relative).exists()
            digest = record["removed_files"][relative]
            assert record["source_files"][relative] == digest
            original = receipt["removed_source_blobs"][digest].encode()
            assert hashlib.sha256(original).hexdigest() == digest
            return original
        return (task / relative).read_bytes()
    return read
