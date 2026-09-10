"""只从私有 test IDX 读取数据,沿用 pinned torchvision 的解析和 transform semantics."""

from pathlib import Path

from torchvision.datasets import MNIST

from mnist_assets import validate_assets


class PrivateMNIST(MNIST):
    """MNIST test-only reader;root 指向已验证的私有 assets directory.

    train 和 download 只能为 False,否则抛 ValueError.transform 原样交给 MNIST.
    不改变原图像,label,样本顺序或 __getitem__,只缩小 cache existence check 的 split.
    """

    resources = tuple(item for item in MNIST.resources if item[0].startswith("t10k-"))

    def __init__(self, root, train=False, download=False, transform=None):
        if train is not False or download is not False:
            raise ValueError("private verifier dataset requires train=False, download=False")
        validate_assets(Path(root))
        super().__init__(root=root, train=False, download=False, transform=transform)

    @property
    def raw_folder(self):
        """保持官方 MNIST/raw 路径,不因 subclass name 改变 asset layout."""
        return str(Path(self.root) / "MNIST/raw")
