from PIL import Image
import numpy as np, sys
src = sys.argv[1]; dst = sys.argv[2]; W=int(sys.argv[3]); H=int(sys.argv[4])
im = Image.open(src).convert("L").resize((W,H), Image.LANCZOS)
a = (np.asarray(im, dtype=np.uint16) // 2).astype(np.uint8)   # 7-bit to avoid 11-bit accumulator overflow
open(dst,"w").write("\n".join("%02x" % v for v in a.ravel())+"\n")
print("stim7", a.min(), a.max(), a.mean())
