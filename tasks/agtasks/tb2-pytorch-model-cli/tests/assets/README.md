# Private MNIST Test Assets

This cache contains only the original MNIST test images and labels, totaling 7,850,024 bytes.
`manifest.json` pins original gzip source URLs, official MD5, compressed/decompressed sizes, and SHA256.
Sources follow torchvision v0.22.1. There are no added samples, train split, or changed predictions.
The Runner injects these files after Agent execution; they are not part of the environment image.

## Quick Start

From the project root:

```bash
python3 tasks/agtasks/tb2-pytorch-model-cli/tests/mnist_assets.py
```

The check rejects missing/non-regular files, incorrect size/hash/IDX headers, and unsafe paths.
It neither downloads replacements nor changes scoring. Agent inputs under `/app/data` remain separate.
