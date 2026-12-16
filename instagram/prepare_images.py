#!/usr/bin/env python3
"""Make Instagram-ready JPEGs from page images.

Instagram feed images must be JPEG, under 8 MB, with aspect ratio between 4:5 and 1.91:1.
Portrait book pages are usually narrower than 4:5, so each page is centered on a
1080x1350 (4:5) canvas filled with the paper colour.

Usage: python3 prepare_images.py INPUT_DIR OUTPUT_DIR [--bg "#ffffff"]
Input files can be png/jpg/webp; output is page-001.jpg style names in sorted order.
Requires Pillow (pip install pillow).
"""
import argparse
import os
import re
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("dst")
ap.add_argument("--bg", default="#ffffff")
ap.add_argument("--size", default="1080x1350")
args = ap.parse_args()

W, H = map(int, args.size.split("x"))
os.makedirs(args.dst, exist_ok=True)


def key(name):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


files = sorted((f for f in os.listdir(args.src) if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))), key=key)
for i, f in enumerate(files, 1):
    im = Image.open(os.path.join(args.src, f)).convert("RGB")
    im.thumbnail((W, H), Image.LANCZOS)
    canvas = Image.new("RGB", (W, H), args.bg)
    canvas.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
    canvas.save(os.path.join(args.dst, f"page-{i:03d}.jpg"), quality=92, optimize=True)
print(f"Wrote {len(files)} images to {args.dst}")
