# Task Adaptations

These adaptations are part of the distributed tasks. They document differences from upstream and
remaining limitations, not historical machine deployments or new model acceptance. Source identities
and adaptation IDs are retained in each task's `import-manifest.json`.

| Task | Retained boundary |
| --- | --- |
| GAIA PDB 7dd30055 | Ground truth 1.46 Angstrom follows nearest-picometer precision; reference computes from the PDB with Biopython. |
| GAIA Prize e142056d | Empty boxes are allowed; one box must contain at least two coins. Corrected ground truth is 12000; reference enumerates maximin placements. |
| GAIA Applicants bfcd99e1 | PDF/XLSX parsers and an input-driven reference; ground truth 17, whole-language matching, and exact-match scoring retained. |
| GAIA Audio 1f975693 | Offline CPU small.en ASR with fixed dependencies/model hashes; Agent invokes the existing bash tool. No precomputed transcript; reference is fixed-answer acceptance. |
| GAIA Polygon 6359a0b1 | Pillow decoding/input checks only; no OCR or vision model. Ground truth 39; reference is fixed-answer acceptance. |
| GAIA World Bank/USGS | Upstream answers/counting conventions retained despite live-data and interpretation limitations. |
| TUA079 | Recovered the same original audio from the original source ID. Build checks hashes, decoding, and blank tags; scoring still checks metadata and retains missing-input recovery. |
| TUA085 | Recovered two JS templates previously contaminated with download-warning HTML. Sources/hashes remain in asset manifests; comparisons unchanged. Reference copies fixed templates, not browser interactions. |
| TUA010/026/061/085 | Private diagnostics record original scores/first differences and export artifacts; logging failures do not alter rewards. |
| TUA116 | Original page-number verifier retained; a fixed footer number does not prove full page-number behavior. |
| TUA110 | Reference uses gold-compatible vflip without the upstream extra horizontal flip; video comparison and threshold unchanged. |
| TB2 SAM | Four required named CLI flags and CSV output path are explicit; original algorithm requirements and hidden assertions retained. |
| TB2 Raman | NumPy 2.3.1 and SciPy 1.16.0 are preinstalled; runtime network is none. Parameter/unit ambiguity remains; no instruction/reference/scoring change. |
| TB2 Sanitize Git | Independent private baseline survives history cleanup; unrelated bytes/types/executable modes are checked directly. Secret-removal assertions remain unchanged; no full-history secret scan. |
| TB2 MNIST CLI | Private original test split, download=False, unchanged transforms/order/predictions/thresholds; invalid caches fail before scoring. |
| TB2 QEMU | Bullseye security feed pinned to Debian snapshot 20260831T235959Z; check-valid-until=no only for that source. Signature checks remain enabled. This is not a lock of every build dependency. |
| TB2 SQLite | Bridge networking permits compiler/gcov installation. The upstream verifier only checks coverage-file existence; retain build logs to assess actual compilation. |

## Validation Meaning

Input preflight validates files/parsers/decoders, not task solving. Fixed-answer or gold acceptance
shows that supplied artifacts pass, not independent capability. Input-driven references compute or edit
public inputs without private ground truth. Private tests are injected only after Agent execution.
Build dependency downloads and runtime network access are separate boundaries.

Changed inputs, instructions, ground truth, or scoring require an explicit benchmark revision; do not
mix results across revisions or rewrite old rewards. The release inventory proves file integrity only.
For current checks, see [Validation](VALIDATION.md) and [Private Assets](VERIFIER-ASSETS.md).
