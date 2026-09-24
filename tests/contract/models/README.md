# Model Download Contracts

`test_download.py` checks pinned HF revisions/local_dir, main/subdirectory/MTP path mapping,
matching-file reuse, mismatch rejection, checksum failures, unexpected returned paths, serving-file
coverage, and traversal/rename rejection. Tiny fixtures and a fake HF client avoid real weight downloads.
Download and serving share an explicit model root independently of cwd.

## Commands

```bash
uv run --project runner pytest tests/contract/models
```
