#!/usr/bin/env python3
"""Synthesise a small manifest that matches the real schema.

The point is to let every analysis module run end to end without the measured
dataset: the *values* are meaningless, the *shapes* are not. Do not read any
number produced from this fixture as a result.

Usage:
    python tools/make_demo_manifest.py --out manifest_demo
    ICME_ROOT=. python analysis/a_variance.py   # reads ./manifest/*.csv
"""
import argparse
import csv
import json
import math
import os
import random

ARCHS = ["A", "B", "C", "D"]
CLASSES = ["assignment", "structure", "expression", "declaration",
           "instantiation", "condition", "width", "port", "timing"]
TARGETS = {"A": "ps_gaussian.v", "B": "jpeg_output.v",
           "C": "jpeg_dht.v", "D": "lcd_driver.v"}
SIG_COLS = ["id", "archetype", "cls", "target", "frac", "bbox", "spread",
            "worst", "mean_abs", "blockiness", "ring", "cdr", "cdg", "cdb",
            "rowdom", "coldom", "psnr", "ssim", "ssim_worst", "edge"]
OBS_COLS = ["id", "cls", "target", "sim_status", "pixels", "frac_alive",
            "frac_changed", "max_abs", "mean_abs", "observable"]


def signature_row(rng, iid, arch, cls):
    frac = rng.uniform(0.3, 1.0)
    mean_abs = rng.uniform(5, 90)
    visible = rng.random() < 0.6
    if not visible:                      # equivalent under the stimulus
        frac = mean_abs = 0.0
        return dict(id=iid, archetype=arch, cls=cls, target=TARGETS[arch],
                    frac=0.0, bbox=0.0, spread=0.0, worst=0.0, mean_abs=0.0,
                    blockiness=rng.uniform(0.5, 1.5), ring=rng.uniform(0.5, 1.5),
                    cdr=0.0, cdg=0.0, cdb=0.0, rowdom=0.0, coldom=0.0,
                    psnr=100.0, ssim=1.0, ssim_worst=1.0, edge=1.0)
    mse = max(mean_abs ** 2, 1e-6)
    psnr = 10.0 * math.log10(255.0 ** 2 / mse)
    return dict(id=iid, archetype=arch, cls=cls, target=TARGETS[arch],
                frac=frac, bbox=min(1.0, frac * rng.uniform(1.0, 1.4)),
                spread=rng.uniform(0.1, 0.5), worst=min(255.0, mean_abs * 2.5),
                mean_abs=mean_abs, blockiness=rng.uniform(0.8, 3.5),
                ring=rng.uniform(0.2, 2.0), cdr=mean_abs * rng.uniform(0.5, 1.2),
                cdg=mean_abs * rng.uniform(0.5, 1.2), cdb=mean_abs * rng.uniform(0.5, 1.2),
                rowdom=rng.uniform(0.0, 0.2), coldom=rng.uniform(0.0, 0.2),
                psnr=min(60.0, psnr), ssim=rng.uniform(-0.2, 1.0),
                ssim_worst=rng.uniform(-1.0, 0.9), edge=rng.uniform(-0.1, 1.0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="manifest_demo",
                    help="directory that will hold <arch>_sig.csv and <arch>_obs.csv")
    ap.add_argument("--per-arch", type=int, default=16)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--runs", default="runs_demo",
                    help="where to write minimal run dirs (for f_observability)")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.runs, exist_ok=True)

    for arch in ARCHS:
        sig_rows, obs_rows = [], []
        for k in range(args.per_arch):
            cls = CLASSES[k % len(CLASSES)]
            iid = "%s_%s_%03d" % (arch.lower(), cls, k)
            status = "complete" if rng.random() < 0.8 else rng.choice(
                ["deadlock", "partial", "build_fail"])
            if status == "build_fail":
                obs_rows.append(dict(id=iid, cls=cls, target=TARGETS[arch],
                                     sim_status=status, pixels=0, frac_alive=0.0,
                                     frac_changed=0.0, max_abs=0.0, mean_abs=0.0,
                                     observable=1))
                continue
            if status == "deadlock":
                obs_rows.append(dict(id=iid, cls=cls, target=TARGETS[arch],
                                     sim_status=status, pixels=0, frac_alive=0.0,
                                     frac_changed=0.0, max_abs=0.0, mean_abs=0.0,
                                     observable=1))
                continue
            row = signature_row(rng, iid, arch, cls)
            sig_rows.append(row)
            obs_rows.append(dict(id=iid, cls=cls, target=TARGETS[arch],
                                 sim_status=status,
                                 pixels=int(921600 * max(row["frac"], 0.01)),
                                 frac_alive=round(row["frac"], 4),
                                 frac_changed=round(row["frac"], 4),
                                 max_abs=round(row["worst"], 1),
                                 mean_abs=round(row["mean_abs"], 3),
                                 observable=1))
            rdir = os.path.join(args.runs, iid)
            os.makedirs(rdir, exist_ok=True)
            with open(os.path.join(rdir, "meta.json"), "w") as f:
                json.dump(dict(id=iid, archetype=arch, **{"class": cls},
                               target=TARGETS[arch], sim_status=status), f)
            open(os.path.join(rdir, "sim.log"), "w").close()

        with open(os.path.join(args.out, "%s_sig.csv" % arch.lower()), "w",
                  newline="") as f:
            w = csv.DictWriter(f, fieldnames=SIG_COLS)
            w.writeheader()
            w.writerows(sig_rows)
        with open(os.path.join(args.out, "%s_obs.csv" % arch.lower()), "w",
                  newline="") as f:
            w = csv.DictWriter(f, fieldnames=OBS_COLS)
            w.writeheader()
            w.writerows(obs_rows)

    print("wrote %d files to %s and run dirs to %s"
          % (2 * len(ARCHS), args.out, args.runs))


if __name__ == "__main__":
    main()
