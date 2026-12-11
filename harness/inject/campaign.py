#!/usr/bin/env python3
"""AST-based campaign driver for the four carriers.

Replaces the text-level drivers: mutants are produced by
:mod:`inject` (Mantra2 + our operators), then compiled and simulated exactly as
the paper describes, with a per-archetype wall-clock cap and a frame extracted
for every run.

    python -m inject.campaign --arch A --per-class 6 --seed 41
    python -m inject.campaign --arch BC --per-class 12 --seed 707
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from .frontend import ensure_patch, merged_patterns
from .taxonomy import all_schemas, class_of

from mantra2.mutate import generate_mutants
from mantra2.project import build_layout

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent
REPO = HARNESS.parent
ROOT = Path(os.environ.get("ICME_ROOT", Path.home() / "ICME" / "exp"))

ARCHS = {
    "A": {
        "carrier": "A_gaussian/rtl",
        "targets": ["ps_kernel_control.v", "ps_gaussian.v", "ps_linebuffer.v"],
        "tb": "tb_ps.v", "runner": "run_ps.sh",
        "extract": ("frame_from_run.py", 512, 384, "pgm"),
        "stim": "stimuli/a7.hex", "timeout": 240,
    },
    "B": {
        "carrier": "BC_jpeg", "targets": ["jpeg_output.v"],
        "tb": "tb_jpeg.v", "runner": "run_jpeg.sh",
        "extract": ("jpeg_frame.py", 1280, 720, "ppm"),
        "stim": "stimuli/jpeg_0001.hex", "timeout": 420,
    },
    "C": {
        "carrier": "BC_jpeg", "targets": ["jpeg_dht.v"],
        "tb": "tb_jpeg.v", "runner": "run_jpeg.sh",
        "extract": ("jpeg_frame.py", 1280, 720, "ppm"),
        "stim": "stimuli/jpeg_0001.hex", "timeout": 420,
    },
    "D": {
        "carrier": "D_lcd/rtl", "targets": ["lcd_driver.v"],
        "tb": "tb_lcd.v", "runner": None,
        "extract": ("lcd_frame.py", 800, 480, "ppm"),
        "stim": None, "timeout": 3600,
    },
}


def _run(cmd, cwd, timeout, env=None):
    """Run with a wall-clock cap; kill the whole process group on expiry."""
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True,
                            env=env, start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or ""
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()
        return -1, "TIMEOUT"


def run_one(cfg, rtl_dir: Path, run_dir: Path) -> tuple[str, str]:
    """Compile, simulate and extract one frame.  Returns (status, log)."""
    stim = (ROOT / cfg["stim"]) if cfg.get("stim") else None
    if cfg["runner"]:
        cmd = ["bash", str(HARNESS / cfg["runner"]), str(run_dir)]
        if cfg["runner"] == "run_ps.sh":
            cmd = ["bash", str(HARNESS / cfg["runner"]), str(rtl_dir), str(run_dir)]
        if stim:
            cmd.append(str(stim))
        env = dict(os.environ, RTL_DIR=str(rtl_dir))
        code, log = _run(cmd, run_dir.parent, cfg["timeout"], env)
    else:  # D: no shell wrappe
        code, log = _run(["iverilog", "-g2005-sv", "-o", "sim.vvp"]
                         + sorted(str(p) for p in rtl_dir.glob("*.v"))
                         + [str(HARNESS / cfg["tb"])], run_dir, 300)
        if code == 0:
            code, log = _run(["vvp", "sim.vvp"], run_dir, cfg["timeout"])

    script, w, h, ext = cfg["extract"]
    out_txt = run_dir / "out.txt"
    frame = run_dir / ("frame." + ext)
    if out_txt.exists() and out_txt.stat().st_size > 1000:
        _run([sys.executable, str(HARNESS / script), str(out_txt), str(frame),
              str(w), str(h)], run_dir, 300)
    status = "complete" if frame.exists() else (
        "deadlock" if log.strip().endswith("TIMEOUT") else "build_fail")
    return status, log


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arch", required=True, choices=sorted(ARCHS) + ["BC"])
    ap.add_argument("--per-class", type=int, default=1,
                    help="mutants per mutation schema")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--operator", action="append", default=None,
                    help="restrict to these schemas (repeatable)")
    args = ap.parse_args()

    ensure_patch(verbose=True)
    patterns_path, patterns = merged_patterns()
    wanted = args.operator or [s for s in all_schemas() if s in patterns]
    archs = ["B", "C"] if args.arch == "BC" else [args.arch]

    for arch in archs:
        cfg = ARCHS[arch]
        carrier = ROOT / "carriers" / cfg["carrier"]
        if not carrier.is_dir():
            sys.exit("missing carrier: %s (run tools/fetch_carriers.sh)" % carrier)
        for target in cfg["targets"]:
            source = carrier / target
            if not source.exists():
                print("[%s] skip %s (not found)" % (arch, target))
                continue
            layout = build_layout([source], root=carrier,
                                  testbench=None, output_filename="frame")
            records = generate_mutants(layout, out_dir=ROOT / "runs",
                                       patterns_path=patterns_path,
                                       operators=wanted,
                                       per_operator=args.per_class,
                                       seed=args.seed)
            print("[%s/%s] %d mutants" % (arch, target, len(records)))
            for idx, rec in enumerate(records, 1):
                run_dir = ROOT / "runs" / rec.instance_id
                rtl_dir = run_dir / "rtl"
                if not rtl_dir.exists():
                    rtl_dir.mkdir(parents=True)
                    for p in carrier.glob("*.v"):
                        if p.name != target:
                            (rtl_dir / p.name).write_bytes(p.read_bytes())
                # the mutated file replaces the target inside the run tree
                src = run_dir / (rec.instance_id + ".v")
                if src.exists():
                    (rtl_dir / target).write_bytes(src.read_bytes())
                status, log = run_one(cfg, rtl_dir, run_dir)
                meta = {"id": rec.instance_id, "archetype": arch,
                        "class": class_of(rec.schema), "target": target,
                        "schema": rec.schema, "line": rec.line,
                        "sim_status": status}
                (run_dir / "meta.json").write_text(json.dumps(meta, indent=1))
                (run_dir / "sim.log").write_text(log[-20000:])
                if idx % 5 == 0 or idx == len(records):
                    print("  %d/%d %s" % (idx, len(records), status), flush=True)


if __name__ == "__main__":
    main()
