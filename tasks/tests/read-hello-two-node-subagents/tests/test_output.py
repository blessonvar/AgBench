import os
from pathlib import Path
import sys

TESTS_DIR = Path(__file__).parent
RESPONSE_PATH = Path(
    os.environ.get(
        "AGBENCH_FINAL_RESPONSE_PATH",
        "/logs/agent/final-response.txt",
    )
)


def _normalize(value: str) -> str:
    """Normalize line endings and ignore trailing newlines."""

    return value.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def test_final_response_matches_ground_truth() -> None:
    """Verify the ordered two-subagent response against private ground truth."""

    actual = RESPONSE_PATH.read_text(encoding="utf-8")
    expected = (TESTS_DIR / "ground-truth.txt").read_text(encoding="utf-8")

    assert _normalize(actual) == _normalize(expected)


if __name__ == "__main__":
    try:
        test_final_response_matches_ground_truth()
    except (AssertionError, OSError) as error:
        print(f"verification failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
