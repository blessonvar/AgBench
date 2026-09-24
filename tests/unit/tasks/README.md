# Task Unit Tests

Tests use stable AgTasks IDs and execute the distributed helpers and verifier boundaries. They cover
parsers, private-cache failures, diagnostics, and preserved scoring/reference semantics without models
or historical machine logs. See each subdirectory README for its files and dependencies.

Fixed AST/file expectations were migrated to English text only after checking the archived originals'
expected digests and executable equivalence. Do not regenerate baselines to conceal scoring changes.
Release file integrity and upstream attribution are checked separately in `tests/contract/tasks/`.
