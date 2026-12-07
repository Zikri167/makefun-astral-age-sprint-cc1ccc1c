#!/usr/bin/env python3
"""Entrypoint make.fun untuk ASTRAL AGE.

Menyalin keyframes.jpg (sheet 8 stills dari video.mp4) yang berada di
sebelah berkas ini ke entry.png di direktori keluaran, lalu mencetak
path tujuannya. Hanya memakai pustaka standar Python.
"""

import os
import shutil
import sys


def check_sheet(path):
    """Validasi ringan: berkas harus JPEG dan tidak melebihi 1 MiB,
    sesuai batas gate make.fun untuk entry.png."""
    with open(path, "rb") as fh:
        magic = fh.read(3)
    if magic != b"\xff\xd8\xff":
        sys.exit(f"{path} bukan berkas JPEG yang valid")
    size = os.path.getsize(path)
    if size > 1_048_576:
        sys.exit(f"{path} berukuran {size} byte, melebihi batas 1 MiB")
    return size


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "keyframes.jpg")
    if not os.path.isfile(src):
        sys.exit(f"keyframes.jpg tidak ditemukan di {here}")
    check_sheet(src)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "entry.png")
    shutil.copyfile(src, dst)
    print(dst)


if __name__ == "__main__":
    main()
