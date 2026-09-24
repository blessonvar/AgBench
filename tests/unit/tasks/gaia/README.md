# GAIA Workload Unit Tests

- `test_applicants.py`: PDF qualifications, exactly-one-missing counts, degree-bullet merging, and
  exact programming-language matching.
- `test_preflight.py`: four input hash checks, audio probe/decode errors, and no implicit ASR.
- `test_prize_boxes.py`: maximin 12 coins with empty boxes, 14/16 with minimum 1/2, and approved revisions.

Parser tests skip without optional dependencies. Full inputs/commands are documented in
[GAIA Integration](../../../integration/tasks/gaia/README.md). Stable task IDs and source manifests preserve provenance; release integrity has separate contracts.
