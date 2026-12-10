"""Assemble the captured 24-bit RGB stream into a PPM frame."""
import sys

src, dst, W, H = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
vals = []
with open(src) as f:
    for line in f:
        line = line.strip()
        if len(line) == 6:
            try:
                vals.append(int(line, 16))
            except ValueError:
                pass
need = W * H
vals = vals[:need] + [0] * max(0, need - len(vals))
buf = bytearray()
for v in vals:
    buf += bytes(((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF))
hdr = ("P6\n%d %d\n255\n" % (W, H)).encode()
open(dst, "wb").write(hdr + bytes(buf))
print("frame", dst, "n", len(vals))
