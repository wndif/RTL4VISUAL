#!/usr/bin/env python3
"""Make a small test JPEG (crop + subsampling choice) for fast harness checks."""
import sys
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
W = int(sys.argv[3]) if len(sys.argv) > 3 else 160
H = int(sys.argv[4]) if len(sys.argv) > 4 else 90
sub = int(sys.argv[5]) if len(sys.argv) > 5 else 0   # 0=4:4:4, 2=4:2:0

im = Image.open(src).convert("RGB")
im = im.crop((0, 0, min(W, im.width), min(H, im.height)))
im.save(dst, "JPEG", quality=95, subsampling=sub)
print("wrote", dst, im.size, "subsampling", sub)
