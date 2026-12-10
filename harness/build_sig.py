"""Build the signature table for one archetype from the run directories."""
import csv
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import signature as S

ROOT = os.environ.get("ICME_ROOT", os.path.expanduser("~/ICME/exp"))


def main():
    arch = sys.argv[1]
    gold = None
    for name in ("frame.ppm", "frame.pgm"):
        p = os.path.join(ROOT, "runs/%s_gold" % arch, name)
        if os.path.exists(p):
            gold = p
            break
    if gold is None:
        print("no gold")
        return
    rows = []
    for d in sorted(glob.glob(os.path.join(ROOT, "runs/%s_*" % arch))):
        if d.endswith("_gold"):
            continue
        fp = None
        for name in ("frame.ppm", "frame.pgm"):
            if os.path.exists(os.path.join(d, name)):
                fp = os.path.join(d, name)
        mp = os.path.join(d, "meta.json")
        if fp is None or not os.path.exists(mp):
            continue
        m = json.load(open(mp))
        sig = S.signature(gold, fp)
        if sig is None:
            continue
        sig.update(id=os.path.basename(d), archetype=arch.upper(),
                   cls=m.get("class", ""), target=m.get("target", ""))
        rows.append(sig)
    out = os.path.join(ROOT, "manifest/%s_sig.csv" % arch)
    keys = ["id", "archetype", "cls", "target", "frac", "bbox", "spread", "worst", "mean_abs",
            "blockiness", "ring", "cdr", "cdg", "cdb", "rowdom", "coldom",
            "psnr", "ssim", "ssim_worst", "edge"]
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})
    print(arch, "signatures", len(rows))


if __name__ == "__main__":
    main()
