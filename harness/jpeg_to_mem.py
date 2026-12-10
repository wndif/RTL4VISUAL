#!/usr/bin/env python3
"""Convert a baseline JPEG file into a 32-bit-word hex memory image for the
core_jpeg / BC_jpeg decoder testbench.

The decoder's input port is 32 bits wide and `jpeg_input.v` consumes byte 0
from bits [7:0], byte 1 from bits [15:8], etc.  So each word is the
little-endian packing of up to four consecutive JPEG bytes:

    word = b0 | b1<<8 | b2<<16 | b3<<24

Output: one "%08x" word per line (compatible with $readmemh).

usage: jpeg_to_mem.py input.jpg output.hex [--words N]
"""
import sys


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    src, dst = sys.argv[1], sys.argv[2]
    nwords = None
    if len(sys.argv) >= 5 and sys.argv[3] == "--words":
        nwords = int(sys.argv[4])

    data = open(src, "rb").read()
    words = []
    for i in range(0, len(data), 4):
        chunk = data[i:i + 4]
        w = 0
        for k, byte in enumerate(chunk):
            w |= byte << (8 * k)
        words.append(w)
    if nwords is not None:
        words = words[:nwords]

    with open(dst, "w") as f:
        for w in words:
            f.write("%08x\n" % w)
    print("jpeg_to_mem: %s (%d bytes) -> %s (%d words)"
          % (src, len(data), dst, len(words)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
