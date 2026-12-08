"""Download pretrained weights into ./pretrained (gitignored).

Usage:
    python scripts/download_pretrained.py            # everything
    python scripts/download_pretrained.py yolo       # one group
    python scripts/download_pretrained.py --list

Files that already exist are skipped. Downloads go to a .part file first and are
renamed only after they complete, so an interrupted run never leaves a
half-written weight file behind.
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "pretrained"

KERAS = "https://storage.googleapis.com/tensorflow/keras-applications"
YOLO = "https://github.com/ultralytics/assets/releases/download/v8.2.0"

FILES: dict[str, dict[str, str]] = {
    "image": {
        "mobilenet_v2_weights_tf_dim_ordering_tf_kernels_1.0_224_no_top.h5": (
            f"{KERAS}/mobilenet_v2/mobilenet_v2_weights_tf_dim_ordering_tf_kernels_1.0_224_no_top.h5"
        ),
        "resnet50_weights_tf_dim_ordering_tf_kernels_notop.h5": (
            f"{KERAS}/resnet/resnet50_weights_tf_dim_ordering_tf_kernels_notop.h5"
        ),
    },
    "yolo": {
        "yolov8n.pt": f"{YOLO}/yolov8n.pt",
        "yolov8s.pt": f"{YOLO}/yolov8s.pt",
        "yolov8m.pt": f"{YOLO}/yolov8m.pt",
    },
}


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    print(f"  downloading {dest.name} ...", flush=True)
    with urllib.request.urlopen(url, timeout=60) as resp, part.open("wb") as fh:  # noqa: S310
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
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
        print(f"[{group}] -> {TARGET / group}")
        for name, url in FILES[group].items():
            dest = TARGET / group / name
            if args.list:
                print(f"  {'ok  ' if dest.exists() else 'miss'} {name}")
            elif dest.exists():
                print(f"  skip {name} (exists)")
            else:
                download(url, dest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
