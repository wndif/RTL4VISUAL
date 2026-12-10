"""Observability across carriers, with run status taken into account."""
import glob
import json
import os
import sys

import numpy as np

ROOT = os.environ.get("ICME_ROOT", os.path.expanduser("~/ICME/exp"))


def load(p):
    with open(p, "rb") as f:
        m = f.readline().strip()
        w, h = map(int, f.readline().split())
        f.readline()
        d = f.read()
    if m == b"P6":
        return np.frombuffer(d, np.uint8).reshape(h, w, 3).astype(np.int16)
    return np.frombuffer(d, np.uint8).reshape(h, w).astype(np.int16)[:, :, None]


def main():
    arch = sys.argv[1]
    gold = None
    for name in ("frame.ppm", "frame.pgm"):
        p = os.path.join(ROOT, "runs/%s_gold" % arch, name)
        if os.path.exists(p):
            gold = load(p)
            break
    rows = []
    for d in sorted(glob.glob(os.path.join(ROOT, "runs/%s_*" % arch))):
        if d.endswith("_gold"):
            continue
        mp = os.path.join(d, "meta.json")
        if not os.path.exists(mp):
            continue
        m = json.load(open(mp))
        st = m.get("sim_status", "unknown")
        npix = int(m.get("pixels", 0))
        frac_alive = float(m.get("frac_alive", 0.0))
        fp = None
        for name in ("frame.ppm", "frame.pgm"):
            if os.path.exists(os.path.join(d, name)):
                fp = os.path.join(d, name)
        diff_frac = 0.0
        max_abs = 0.0
        mean_abs = 0.0
        if fp is not None and gold is not None:
            fr = load(fp)
            if fr.shape == gold.shape:
                diff = np.abs(fr - gold).astype(np.float64)
                diff_frac = float((diff.max(axis=2) > 0).mean())
                max_abs = float(diff.max())
                mean_abs = float(diff.mean())
        if st == "deadlock":
            observable = 1
        elif st == "partial":
            observable = 1
        elif st == "complete":
            observable = int(diff_frac > 0.0)
        else:
            observable = 0
        rows.append(dict(id=os.path.basename(d), cls=m.get("class", ""), target=m.get("target", ""),
                         sim_status=st, pixels=npix, frac_alive=frac_alive,
                         frac_changed=diff_frac, max_abs=max_abs, mean_abs=mean_abs,
                         observable=observable))
    out = os.path.join(ROOT, "manifest/%s_obs.csv" % arch)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    keys = ["id", "cls", "target", "sim_status", "pixels", "frac_alive",
            "frac_changed", "max_abs", "mean_abs", "observable"]
    with open(out, "w") as f:
        f.write(",".join(keys) + "\n")
        for r in rows:
            f.write(",".join(str(r[k]) for k in keys) + "\n")
    from collections import Counter
    print(arch, "rows", len(rows), "observable", sum(r["observable"] for r in rows),
          dict(Counter(r["sim_status"] for r in rows)))


if __name__ == "__main__":
    main()
