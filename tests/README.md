# Software Tests

Unit tests cover Runner, Agent runtime, serving, models, and task verifier behavior. Contracts check
configuration and release boundaries; integration tests require the dependencies documented locally.
Task-private verifiers remain under `tasks/agtasks/*/tests/` and are not collected as software tests.
See each subdirectory README for test files, fixtures, and commands.
