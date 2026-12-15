"""Download pretrained weights into ./pretrained (gitignored).

Usage:
    python scripts/download_pretrained.py            # everything
    python scripts/download_pretrained.py yolo       # one group
    python scripts/download_pretrained.py image-torch  # PyTorch image models (pretrained/torch/)
    python scripts/download_pretrained.py --list

Files that already exist are skipped. Downloads go to a .part file first and are
renamed only after they complete, so an interrupted run never leaves a
half-written weight file behind. PyTorch weights are also checked against the
sha256 prefix that torchvision puts in the file name, before the rename.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "pretrained"

KERAS = "https://storage.googleapis.com/tensorflow/keras-applications"
YOLO = "https://github.com/ultralytics/assets/releases/download/v8.2.0"
TORCH = "https://download.pytorch.org/models"

FILES: dict[str, dict[str, str]] = {
    "image": {
        "mobilenet_v2_weights_tf_dim_ordering_tf_kernels_1.0_224_no_top.h5": (
            f"{KERAS}/mobilenet_v2/mobilenet_v2_weights_tf_dim_ordering_tf_kernels_1.0_224_no_top.h5"
        ),
        "resnet50_weights_tf_dim_ordering_tf_kernels_notop.h5": (
            f"{KERAS}/resnet/resnet50_weights_tf_dim_ordering_tf_kernels_notop.h5"
        ),
    },
    # URLs of torchvision MobileNet_V2_Weights.IMAGENET1K_V1, ResNet18_Weights.IMAGENET1K_V1,
    # ResNet50_Weights.IMAGENET1K_V2 and EfficientNet_B0_Weights.IMAGENET1K_V1. The hex digits
    # before ".pth" are the start of the file's sha256, which is checked after the download.
    "image-torch": {
        "mobilenet_v2.pth": f"{TORCH}/mobilenet_v2-b0353104.pth",
        "resnet18.pth": f"{TORCH}/resnet18-f37072fd.pth",
        "resnet50.pth": f"{TORCH}/resnet50-11ad3fa6.pth",
        "efficientnet_b0.pth": f"{TORCH}/efficientnet_b0_rwightman-7f5810bc.pth",
    },
    "yolo": {
        "yolov8n.pt": f"{YOLO}/yolov8n.pt",
        "yolov8s.pt": f"{YOLO}/yolov8s.pt",
        "yolov8m.pt": f"{YOLO}/yolov8m.pt",
    },
}

# Groups whose files go into a folder other than the group name.
SUBDIR = {"image-torch": "torch"}


def expected_prefix(url: str) -> str | None:
    """The sha256 prefix torchvision puts in a file name (``resnet18-f37072fd.pth``), if any."""
    found = re.search(r"-([0-9a-f]{6,64})\.[A-Za-z0-9]+$", url.rsplit("/", 1)[-1])
    return found.group(1) if found else None


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def verify_prefix(path: Path, prefix: str | None) -> bool:
    """Whether the file's sha256 starts with ``prefix`` (always true when there is none)."""
    return prefix is None or sha256_of(path).startswith(prefix.lower())


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    print(f"  downloading {dest.name} ...", flush=True)
    with urllib.request.urlopen(url, timeout=60) as resp, part.open("wb") as fh:  # noqa: S310
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
    if not verify_prefix(part, expected_prefix(url)):
        part.unlink(missing_ok=True)
        raise SystemExit(f"{dest.name}: checksum does not match {url}; file discarded")
    part.replace(dest)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("groups", nargs="*", metavar="GROUP", help=f"one of: {', '.join(FILES)}")
    parser.add_argument("--list", action="store_true", help="show files and exit")
    args = parser.parse_args(argv)

    unknown = [g for g in args.groups if g not in FILES]
    if unknown:
        parser.error(f"unknown group(s): {', '.join(unknown)}")
    groups = args.groups or list(FILES)
    for group in groups:
        folder = TARGET / SUBDIR.get(group, group)
        print(f"[{group}] -> {folder}")
        for name, url in FILES[group].items():
            dest = folder / name
            if args.list:
                print(f"  {'ok  ' if dest.exists() else 'miss'} {name}")
            elif dest.exists():
                print(f"  skip {name} (exists)")
            else:
                download(url, dest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
