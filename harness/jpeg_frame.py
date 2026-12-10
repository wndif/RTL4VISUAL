#!/usr/bin/env python3
"""Turn the decoder harness pixel dump (out.txt) into a PPM (P6) image.

out.txt holds one "%06x" RGB888 value per line, row-major, as written by
tb_jpeg.v.  Missing pixels (short capture / aborted decode) are black.

usage: jpeg_frame.py out.txt frame.ppm <width> <height>
"""
import sys
import numpy as np


def main() -> int:
    if len(sys.argv) != 5:
        print(__doc__)
        return 1
    src, dst, W, H = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])

    vals = []
    with open(src) as f:
        for line in f:
            line = line.strip()
            if line:
                vals.append(int(line, 16) & 0xFFFFFF)
    a = np.asarray(vals, dtype=np.uint32)

    need = W * H
    if a.size < need:
        a = np.concatenate([a, np.zeros(need - a.size, dtype=np.uint32)])
    rgb = a[:need].reshape(H, W)

    r = ((rgb >> 16) & 0xFF).astype(np.uint8)
    g = ((rgb >> 8) & 0xFF).astype(np.uint8)
    b = (rgb & 0xFF).astype(np.uint8)
    img = np.stack([r, g, b], axis=-1)          # H x W x 3

    hdr = ("P6\n%d %d\n255\n" % (W, H)).encode()
    with open(dst, "wb") as f:
        f.write(hdr)
        f.write(img.tobytes())

    print("frame %s  %dx%d  min=%d max=%d mean=%.2f  px=%d"
          % (dst, W, H, int(img.min()), int(img.max()),
             float(img.mean()), len(vals)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
