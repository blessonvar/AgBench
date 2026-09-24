"""Read private test IDX data with pinned torchvision parsing and transform semantics."""

from pathlib import Path

from torchvision.datasets import MNIST

from mnist_assets import validate_assets


class PrivateMNIST(MNIST):
    """Read only MNIST test data from a validated private asset root.

    train and download must be False or raise ValueError; pass transform unchanged to MNIST.
    Preserve images, labels, sample order, and __getitem__; only narrow the cache-existence check's split.
    """

    resources = tuple(item for item in MNIST.resources if item[0].startswith("t10k-"))

    def __init__(self, root, train=False, download=False, transform=None):
        if train is not False or download is not False:
            raise ValueError("private verifier dataset requires train=False, download=False")
        validate_assets(Path(root))
        super().__init__(root=root, train=False, download=False, transform=transform)

    @property
    def raw_folder(self):
        """Keep the official MNIST/raw layout regardless of the subclass name."""
        return str(Path(self.root) / "MNIST/raw")
