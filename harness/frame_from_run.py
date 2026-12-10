"""Post-process a raw pixel dump into a frame image.

The pixel-stream carrier emits one extra pixel per line (its line-buffer read
pointer advances with a one-cycle skew), which shears the captured raster by one
pixel per row.  The shear is a property of the unmutated kernel controller, so
it is identical for every mutant and is removed here, once, for all runs.
"""
import sys
import numpy as np

raw_path, out_path, W, H = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
vals = [int(x) for x in open(raw_path).read().split() if x.isdigit()]
a = np.array(vals, dtype=np.int64)
need = W * H
if a.size < need:
    a = np.concatenate([a, np.zeros(need - a.size, dtype=np.int64)])
fr = a[:need].reshape(H, W)
out = np.empty_like(fr)
for r in range(H):
    out[r] = np.roll(fr[r], r)
out = np.clip(out, 0, 255).astype(np.uint8)
hdr = ("P5\n%d %d\n255\n" % (W, H)).encode()
open(out_path, "wb").write(hdr + out.tobytes())
print("frame", out_path, "min", int(out.min()), "max", int(out.max()), "mean", round(float(out.mean()), 2))
