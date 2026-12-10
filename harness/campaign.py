"""Campaign driver: mutants across all RTL files of a carrier, with run status."""
import json
import os
import random
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_text as MT
import mutate_case as MC

ROOT = os.environ.get("ICME_ROOT", os.path.expanduser("~/ICME/exp"))
HARNESS = os.path.join(ROOT, "harness")
RUNS = os.path.join(ROOT, "runs")

CARRIERS = {
    "A": {
        "rtl": os.path.join(ROOT, "carriers/A_gaussian/rtl"),
        "files": ["ps_kernel_control.v", "ps_gaussian.v", "ps_linebuffer.v"],
        "tb": "tb_ps.v",
        "stim": os.path.join(ROOT, "stimuli/a7.hex"),
        "w": 512, "h": 384,
    },
}


def status_from(n, full):
    if n is None or n <= 0:
        return "deadlock"
    if n >= 0.99 * full:
        return "complete"
    return "partial"


def build_and_run(car, rdir, target):
    full = car["w"] * car["h"]
    p = subprocess.run(
        ["iverilog", "-g2005-sv", "-o", "sim.vvp"] +
        [os.path.join(car["rtl"], f) if (f != target or not os.path.exists(os.path.join(rdir, f)))
         else os.path.join(rdir, f) for f in car["files"]] +
        [os.path.join(HARNESS, car["tb"])],
        cwd=rdir, capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        open(os.path.join(rdir, "build.log"), "w").write(p.stdout + p.stderr)
        return "build_fail", None
    shutil.copy(car["stim"], os.path.join(rdir, "stim.hex"))
    try:
        p = subprocess.run(["vvp", "sim.vvp"], cwd=rdir, capture_output=True, text=True, timeout=240)
        log = p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        log = "TIMEOUT"
    open(os.path.join(rdir, "sim.log"), "w").write(log)
    m = re.search(r"OUTPUT_PIXELS (\d+)", log)
    npix = int(m.group(1)) if m else None
    st = "deadlock" if log.strip() == "TIMEOUT" else status_from(npix, full)
    if npix is not None and npix > 0:
        subprocess.run([sys.executable, os.path.join(HARNESS, "frame_from_run.py"),
                        os.path.join(rdir, "out.txt"), os.path.join(rdir, "frame.pgm"),
                        str(car["w"]), str(car["h"])], capture_output=True)
    mp = os.path.join(rdir, "meta.json")
    if os.path.exists(mp):
        d = json.load(open(mp))
        d["pixels"] = npix if npix is not None else 0
        d["frac_alive"] = round((npix or 0) / full, 4)
        d["sim_status"] = st
        json.dump(d, open(mp, "w"), indent=1)
    return st, npix


def main():
    arch = sys.argv[1] if len(sys.argv) > 1 else "A"
    per_class = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    car = CARRIERS[arch]

    gold = os.path.join(RUNS, "%s_gold" % arch.lower())
    os.makedirs(gold, exist_ok=True)
    for f in car["files"]:
        shutil.copy(os.path.join(car["rtl"], f), os.path.join(gold, f))
    if not os.path.exists(os.path.join(gold, "frame.pgm")):
        st, n = build_and_run(car, gold, "__none__")
        print("gold", st, n, flush=True)
    else:
        print("gold cached", flush=True)

    rng = random.Random(seed)
    jobs = []

    for f in car["files"]:
        src = open(os.path.join(car["rtl"], f)).read().split("\n")
        for bi, blk in enumerate(MC.case_blocks(src)):
            for k in range(per_class):
                lines, info = MC.mutate_case(src, blk, random.Random(seed * 7919 + bi * 131 + k))
                if lines is None:
                    continue
                iid = "%s_structure_%s_b%d_%d" % (arch.lower(), f.replace(".v", ""), bi, k)
                rdir = os.path.join(RUNS, iid)
                os.makedirs(rdir, exist_ok=True)
                open(os.path.join(rdir, f), "w").write("\n".join(lines))
                rec = {"id": iid, "archetype": arch, "target": f, "class": "structure"}
                rec.update(info or {})
                json.dump(rec, open(os.path.join(rdir, "meta.json"), "w"), indent=1)
                jobs.append((iid, rdir, f))

    for cls in MT.CLASSES:
        if cls == "structure":
            continue
        pool = []
        for f in car["files"]:
            src = open(os.path.join(car["rtl"], f)).read().split("\n")
            for idx in MT.candidates(src, cls):
                pool.append((f, idx))
        rng.shuffle(pool)
        made = 0
        for f, idx in pool:
            if made >= per_class:
                break
            src = open(os.path.join(car["rtl"], f)).read().split("\n")
            lines, info = MT.mutate_text(src, cls, idx, seed=seed * 1000 + (idx * 7 + len(f)) % 997)
            if lines is None:
                continue
            made += 1
            iid = "%s_%s_%s_%d" % (arch.lower(), cls, f.replace(".v", ""), idx)
            rdir = os.path.join(RUNS, iid)
            os.makedirs(rdir, exist_ok=True)
            open(os.path.join(rdir, f), "w").write("\n".join(lines))
            info.update(id=iid, archetype=arch, target=f)
            json.dump(info, open(os.path.join(rdir, "meta.json"), "w"), indent=1)
            jobs.append((iid, rdir, f))
    print("mutants", len(jobs), flush=True)

    def work(job):
        iid, rdir, f = job
        st, n = build_and_run(car, rdir, f)
        return iid, st, n

    from collections import Counter
    cnt = Counter()
    with ThreadPoolExecutor(max_workers=6) as ex:
        for iid, st, n in ex.map(work, jobs):
            cnt[st] += 1
            print("done", iid, st, n, flush=True)
    print("status", dict(cnt), flush=True)


if __name__ == "__main__":
    main()
