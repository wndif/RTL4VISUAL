"""Campaign driver for the display-timing carrier (D)."""
import json
import os
import random
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_text as MT
import mutate_case as MC

ROOT = os.environ.get("ICME_ROOT", os.path.expanduser("~/ICME/exp"))
CAR = os.path.join(ROOT, "carriers/D_lcd/gray/rtl")
HARNESS = os.path.join(ROOT, "harness")
RUNS = os.path.join(ROOT, "runs")
FILES = ["lcd_driver.v"]
W, H = 800, 480


def build_and_run(rdir):
    p = subprocess.run(["iverilog", "-g2005-sv", "-o", "sim.vvp"] +
                       [os.path.join(rdir, f) if os.path.exists(os.path.join(rdir, f))
                        else os.path.join(CAR, f) for f in FILES] +
                       [os.path.join(HARNESS, "tb_lcd.v")],
                       cwd=rdir, capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        open(os.path.join(rdir, "build.log"), "w").write(p.stdout + p.stderr)
        return False
    p = subprocess.run(["vvp", "sim.vvp"], cwd=rdir, capture_output=True, text=True, timeout=3600)
    open(os.path.join(rdir, "sim.log"), "w").write(p.stdout + p.stderr)
    if not os.path.exists(os.path.join(rdir, "out.txt")):
        return False
    subprocess.run([sys.executable, os.path.join(HARNESS, "lcd_frame.py"),
                    os.path.join(rdir, "out.txt"), os.path.join(rdir, "frame.ppm"),
                    str(W), str(H)], capture_output=True)
    return os.path.exists(os.path.join(rdir, "frame.ppm"))


def main():
    per_class = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    gold = os.path.join(RUNS, "d_gold")
    os.makedirs(gold, exist_ok=True)
    for f in FILES:
        shutil.copy(os.path.join(CAR, f), os.path.join(gold, f))
    if not os.path.exists(os.path.join(gold, "frame.ppm")):
        print("gold", build_and_run(gold), flush=True)
    else:
        print("gold cached", flush=True)

    rng = random.Random(seed)
    jobs = []
    src = open(os.path.join(CAR, FILES[0]), encoding="latin-1").read().split("\n")

    for bi, blk in enumerate(MC.case_blocks(src)):
        for k in range(per_class):
            lines, info = MC.mutate_case(src, blk, random.Random(seed * 7919 + bi * 131 + k))
            if lines is None:
                continue
            iid = "d_structure_b%d_%d" % (bi, k)
            rdir = os.path.join(RUNS, iid)
            os.makedirs(rdir, exist_ok=True)
            open(os.path.join(rdir, FILES[0]), "w", encoding="latin-1").write("\n".join(lines))
            rec = {"id": iid, "archetype": "D", "target": FILES[0], "class": "structure"}
            rec.update(info or {})
            json.dump(rec, open(os.path.join(rdir, "meta.json"), "w"), indent=1)
            jobs.append((iid, rdir))

    for cls in MT.CLASSES:
        if cls == "structure":
            continue
        pool = MT.candidates(src, cls)
        rng.shuffle(pool)
        made = 0
        for idx in pool:
            if made >= per_class:
                break
            lines, info = MT.mutate_text(src, cls, idx, seed=seed * 1000 + idx % 997)
            if lines is None:
                continue
            made += 1
            iid = "d_%s_%d" % (cls, idx)
            rdir = os.path.join(RUNS, iid)
            os.makedirs(rdir, exist_ok=True)
            open(os.path.join(rdir, FILES[0]), "w", encoding="latin-1").write("\n".join(lines))
            info.update(id=iid, archetype="D", target=FILES[0])
            json.dump(info, open(os.path.join(rdir, "meta.json"), "w"), indent=1)
            jobs.append((iid, rdir))
    print("mutants", len(jobs), flush=True)

    def work(job):
        iid, rdir = job
        return iid, build_and_run(rdir)

    ok = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for iid, good in ex.map(work, jobs):
            ok += bool(good)
            print("done", iid, good, flush=True)
    print("built", ok, "of", len(jobs))


if __name__ == "__main__":
    main()
