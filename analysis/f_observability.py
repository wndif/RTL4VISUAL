"""Observability: what each (class, archetype) cell does to the frame.

Replaces the stale Table 2 / RQ2 numbers.  For every run directory we read
meta.json (class, archetype, sim_status) and join with the signature table:

  injected  = run dirs that reached simulation (all of them; build failures
              are counted separately, as the paper does)
  valid     = builds that produced a simulator output (not build_fail)
  visible   = at least one pixel differs from gold (frac > 0)

Deadlocked or truncated runs are *not* visible: they emit no frame, so they
cannot contribute an artifact.  They are reported separately because the old
numbers conflated the two.
"""
import glob
import json
import os

import numpy as np

import common as C

STATUSES = ["complete", "partial", "deadlock", "build_fail"]


def scan():
    rows = []
    for d in sorted(glob.glob(os.path.join(C.ROOT, "runs", "*"))):
        if d.endswith("_gold"):
            continue
        mp = os.path.join(d, "meta.json")
        if not os.path.exists(mp):
            continue
        # directories queued by the running campaign create meta.json before
        # the simulator is invoked; only attempted runs carry sim.log
        if not os.path.exists(os.path.join(d, "sim.log")):
            continue
        m = json.load(open(mp))
        rows.append({
            "id": os.path.basename(d),
            "arch": m.get("archetype", "?"),
            "cls": m.get("class", "?"),
            "status": m.get("sim_status", "unknown"),
        })
    return rows


def main():
    runs = scan()
    ds = C.load_all()
    real = {iid for iid, r in zip(ds.ids, ds.real) if r}
    print("run dirs scanned: %d" % len(runs))

    # ---- status per archetype (the new Table 2)
    rows = []
    tot = [0] * 7
    for a in "ABCD":
        sub = [r for r in runs if r["arch"] == a]
        cnt = [sum(1 for r in sub if r["status"] == s) for s in STATUSES]
        vis = sum(1 for r in sub if r["id"] in real)
        valid = len(sub) - cnt[3]
        rows.append([a, len(sub), cnt[0], cnt[1], cnt[2], cnt[3], valid, vis,
                     "%.0f%%" % (100.0 * vis / valid if valid else 0)])
        tot = [x + y for x, y in zip(tot, [len(sub), cnt[0], cnt[1], cnt[2], cnt[3],
                                           valid, vis])]
    rows.append(["all", tot[0], tot[1], tot[2], tot[3], tot[4], tot[5], tot[6],
                 "%.0f%%" % (100.0 * tot[6] / tot[5] if tot[5] else 0)])
    C.print_table("F1. campaign outcome per archetype",
                  ["arch", "runs", "complete", "partial", "deadlock", "build_fail",
                   "valid", "visible", "rate"], rows,
                  aligns=["l"] + ["r"] * 8)
    C.save_table("f_status", ["arch", "runs", "complete", "partial", "deadlock",
                              "build_fail", "valid", "visible", "rate"], rows)

    # ---- observability per class x archetype
    classes = sorted(set(r["cls"] for r in runs))
    rows = []
    for c in classes:
        line = [c]
        for a in "ABCD":
            sub = [r for r in runs if r["cls"] == c and r["arch"] == a]
            vis = sum(1 for r in sub if r["id"] in real)
            line.append("%d/%d" % (vis, len(sub)) if sub else "-")
        sub = [r for r in runs if r["cls"] == c]
        vis = sum(1 for r in sub if r["id"] in real)
        line += [len(sub), vis, "%.0f%%" % (100.0 * vis / len(sub) if sub else 0)]
        rows.append(line)
    C.print_table("F2. visible artifacts per (class, archetype): visible/runs",
                  ["class", "A", "B", "C", "D", "runs", "visible", "rate"], rows,
                  aligns=["l", "r", "r", "r", "r", "r", "r", "r"])
    C.save_table("f_class_observability",
                 ["class", "A", "B", "C", "D", "runs", "visible", "rate"], rows)

    # ---- control-structure vs dataflow reading
    def rate(sel):
        sub = [r for r in runs if sel(r)]
        return len(sub), sum(1 for r in sub if r["id"] in real)
    for name, sel in [("structure", lambda r: r["cls"] == "structure"),
                      ("condition", lambda r: r["cls"] == "condition"),
                      ("declaration", lambda r: r["cls"] == "declaration"),
                      ("timing", lambda r: r["cls"] == "timing")]:
        n, v = rate(sel)
        print("  %-12s %d/%d visible (%.0f%%)" % (name, v, n, 100.0 * v / n if n else 0))
    for a in "ABCD":
        n, v = rate(lambda r, a=a: r["cls"] == "timing" and r["arch"] == a)
        if n:
            print("  timing in %s: %d/%d visible" % (a, v, n))


if __name__ == "__main__":
    main()
