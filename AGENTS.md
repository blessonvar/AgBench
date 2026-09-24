# AgBench Contributor Instructions

## Reading Order

Read the root README and the code, tests, schemas, and documentation relevant to the request before editing.

## Language

Use English for project-maintained documentation, comments, docstrings, configuration explanations,
logs, errors, tool descriptions, Agent prompts, and ordinary test descriptions. Preserve identifiers,
commands, paths, schema keys, and enum values. Use ASCII punctuation.
Preserve benchmark instructions, data, executable verifier/reference logic, source identities, and licenses.
Historical development logs and source snapshots are excluded from the release.
Task changes require explicit review of `tasks/agtasks/release-manifest.json`.
Unicode fixtures with meaningful behavior must retain that behavior.

## Engineering

Keep code and documentation concise. Maintain a README for modules with a stable responsibility,
public boundary, or substantial conceptual complexity. Include purpose, a usable Quick Start, public
entry points, responsibility boundaries, invariants, dependencies, and links to schemas and design notes.
Do not duplicate complete schemas. Update the README when those boundaries change; generated and
simple internal directories do not require their own README.

Document public APIs with native documentation comments or Python docstrings covering purpose,
parameters, returns, errors, constraints, and examples where useful. Document non-obvious internal
invariants. Explain responsibilities and reasons, not a restatement of the implementation.

Each directory receiving new or modified tests must have a README describing its test files and
fixtures. Runtime tests belong under `tests/`, with unit tests mirroring packages under
`tests/unit/agbench/`. Use integration, acceptance, contract, or end-to-end tests for actual boundaries.
Task verifiers stay with their tasks and expose the Harbor protocol through `tests/test.sh` or
`tests/test.bat`. Runtime source directories contain runtime code only.

## Delivery

Preserve observable behavior and public contracts. Never weaken an evaluator or verifier to make a
change pass; report conflicts. Run validation proportional to the change and report exact evidence
and unresolved decisions. Do not commit, merge, release, or create production effects without explicit
user authorization.
