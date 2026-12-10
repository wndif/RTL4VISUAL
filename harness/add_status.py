"""Annotate run directories with simulation status (carrier-agnostic).

Derived from what is on disk rather than from the simulator output format:
a run is `deadlock` when it produced no pixels, `partial` when it produced some
but not a full frame, and `complete` otherwise.
"""
import glob
import json
import os
import sys

ROOT = os.environ.get("ICME_ROOT", os.path.expanduser("~/ICME/exp"))
SHAPE = {"a": (512, 384), "b": (1280, 720), "c": (1280, 720), "d": (800, 480)}


def count_lines(p):
    n = 0
    with open(p, "rb") as f:
        for _ in f:
            n += 1
    return n


def main():
    arch = sys.argv[1]
    W, H = SHAPE[arch]
    full = W * H
    out = []
    for d in sorted(glob.glob(os.path.join(ROOT, "runs/%s_*" % arch))):
        if d.endswith("_gold"):
            continue
        mp = os.path.join(d, "meta.json")
        if not os.path.exists(mp):
            continue
        m = json.load(open(mp))
        log = ""
        lp = os.path.join(d, "sim.log")
        if os.path.exists(lp):
            log = open(lp, errors="ignore").read()
        ot = os.path.join(d, "out.txt")
        npix = count_lines(ot) if os.path.exists(ot) else 0
        if os.path.exists(os.path.join(d, "build.log")) and not os.path.exists(os.path.join(d, "sim.vvp")):
            st, npix = "build_fail", 0
        elif npix <= 0:
            st = "deadlock"
        elif npix >= 0.99 * full:
            st = "complete"
        else:
            st = "partial"
        m["pixels"] = npix
        m["frac_alive"] = round(npix / full, 4)
        m["sim_status"] = st
        json.dump(m, open(mp, "w"), indent=1)
        out.append(st)
    from collections import Counter
    print(arch, len(out), dict(Counter(out)))


if __name__ == "__main__":
    main()
