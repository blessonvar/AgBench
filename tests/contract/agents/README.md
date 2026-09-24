# Agent Organization Contracts

`test_organizations.py` uses the real loader to check four model placements, independent extensions
and MCP packages/images, seven task tools plus LC's internal publisher, no cumulative token caps,
hybrid deadlines, persistent CL/LC entries, credential inheritance, image-loadable paths, and removal
of LL/legacy worker limits. Singles use the Runner deadline. `test_panel.py` checks the formal
60-task panel, custom sources, and duplicate rejection. No models or Docker are used.

## Commands

```bash
runner/.venv/bin/python -m pytest -q tests/contract/agents
```
