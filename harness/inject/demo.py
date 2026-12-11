#!/usr/bin/env python3
"""End-to-end demo: inject, simulate, sign, and tabulate.

Runs the whole framework on a 32x32 design that is small enough to finish in a
few seconds, so a reviewer can see every stage — AST mutation, simulation,
frame extraction, impact signature, observability table — without downloading
the paper's dataset.

    PYTHONPATH=harness python -m inject.demo
"""
from __future__ import annotations

import argparse
import csv
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent
REPO = HARNESS.parent
sys.path.insert(0, str(HARNESS))

import signature as S                                  # noqa: E402
from inject.frontend import ensure_patch, merged_patterns  # noqa: E402
from inject.taxonomy import TAXONOMY, all_schemas, class_of  # noqa: E402

from mantra2.mutate import generate_mutants             # noqa: E402
from mantra2.project import build_layout                # noqa: E402

SIG_COLS = ["id", "archetype", "cls", "target", "frac", "bbox", "spread",
            "worst", "mean_abs", "blockiness", "ring", "cdr", "cdg", "cdb",
            "rowdom", "coldom", "psnr", "ssim", "ssim_worst", "edge"]
OBS_COLS = ["id", "cls", "target", "sim_status", "pixels", "frac_alive",
            "frac_changed", "max_abs", "mean_abs", "observable"]


def _run(cmd, cwd, timeout=120):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          timeout=timeout)


def compile_and_run(sources, tb, workdir: Path):
    """Compile ``sources`` + testbench and run one frame.  Returns (frame, log)."""
    workdir.mkdir(parents=True, exist_ok=True)
    p = _run(["iverilog", "-g2005-sv", "-o", "sim.vvp"] +
             [str(s) for s in sources] + [str(tb)], workdir)
    if p.returncode != 0:
        return None, (p.stderr or p.stdout)
    p = _run(["vvp", "sim.vvp"], workdir)
    frame = workdir / "frame.pgm"
    return (frame if frame.exists() else None), (p.stdout + p.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--per-schema", type=int, default=1,
                    help="mutants to keep per mutation schema (default 1)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="demo_out")
    args = ap.parse_args()

    repo = REPO
    demo = repo / "demo"
    rtl = sorted((demo / "rtl").glob("*.v"))
    tb = demo / "tb" / "tb_demo.v"
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    ensure_patch(verbose=True)
    layout = build_layout(rtl, root=demo / "rtl", testbench=tb,
                          output_filename="frame.pgm")
    patterns_path, patterns = merged_patterns()
    schemas = [s for s in all_schemas() if s in patterns]
    print("[demo] %d schemas across %d classes" % (len(schemas), len(TAXONOMY)))

    # ---- reference frame
    gold_frame, log = compile_and_run(rtl, tb, out / "gold")
    if gold_frame is None:
        sys.exit("reference simulation failed:\n" + log)
    gold = out / "gold" / "frame_gold.pgm"
    gold_frame.replace(gold)
    print("[demo] reference frame: %s" % gold.name)

    # ---- mutation
    records = generate_mutants(layout, out_dir=out / "mutants",
                               patterns_path=patterns_path,
                               operators=schemas,
                               per_operator=args.per_schema, seed=args.seed)
    print("[demo] %d mutants generated" % len(records))

    # ---- simulate and sign
    sig_rows, obs_rows = [], []
    framed = visible = 0
    per_class = {c: 0 for c in TAXONOMY}
    for idx, rec in enumerate(records):
        mdir = out / "mutants" / rec.instance_id
        cls = class_of(rec.schema)
        per_class[cls] = per_class.get(cls, 0) + 1
        # Mantra keeps a canonical copy of the original next to each mutant as
        # <name>_origin.v; compiling both would declare the module twice.
        sources = [p for p in sorted(mdir.glob("*.v"))
                   if not p.name.endswith("_origin.v")]
        frame, log = compile_and_run(sources, tb, mdir)
        status = "complete" if frame is not None else "build_fail"
        obs = {"id": rec.instance_id, "cls": cls, "target": "demo_top.v",
               "sim_status": status, "pixels": 0, "frac_alive": 0.0,
               "frac_changed": 0.0, "max_abs": 0.0, "mean_abs": 0.0,
               "observable": 0 if status == "build_fail" else 1}
        if frame is not None:
            framed += 1
            sig = S.signature(str(gold), str(frame))
            if sig is not None:
                sig.update(id=rec.instance_id, archetype="A", cls=cls,
                           target="demo_top.v")
                sig_rows.append(sig)
                obs["pixels"] = 1024
                obs["frac_alive"] = round(sig["frac"], 4)
                obs["frac_changed"] = round(sig["frac"], 4)
                obs["max_abs"] = round(sig["worst"], 1)
                obs["mean_abs"] = round(sig["mean_abs"], 3)
                if sig["frac"] > 0:
                    visible += 1
        obs_rows.append(obs)
        if (idx + 1) % 10 == 0:
            print("  simulated %d/%d" % (idx + 1, len(records)))

    manifest = out / "manifest"
    manifest.mkdir(exist_ok=True)
    with open(manifest / "a_sig.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SIG_COLS)
        w.writeheader()
        w.writerows(sig_rows)
    with open(manifest / "a_obs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OBS_COLS)
        w.writeheader()
        w.writerows(obs_rows)

    # ---- coverage table
    print("\n%-13s %-7s %-4s %-9s %s" % ("class", "origin", "ops", "mutants", "paper operator family"))
    print("-" * 104)
    for cls, entry in TAXONOMY.items():
        print("%-13s %-7s %-4d %-9d %s" % (cls, entry["origin"],
                                          len(entry["schemas"]),
                                          per_class.get(cls, 0),
                                          entry["paper"]))
    print("-" * 104)
    print("schemas reached: %d/%d   mutants: %d   compiled: %d   frames: %d   visible: %d"
          % (len({r.schema for r in records}), len(schemas), len(records),
             framed, framed, visible))
    if sig_rows:
        psnr = [r["psnr"] for r in sig_rows]
        print("PSNR over %d signed mutants: median %.2f dB, min %.2f, max %.2f"
              % (len(psnr), statistics.median(psnr), min(psnr), max(psnr)))
    print("\nmanifest written to %s" % manifest)


if __name__ == "__main__":
    main()
