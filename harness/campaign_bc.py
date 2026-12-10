"""Campaign driver for the JPEG carrier: B (block transform) and C (entropy)."""
import json
import os
import random
import shutil
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_text as MT
import mutate_case as MC

ROOT = os.environ.get("ICME_ROOT", os.path.expanduser("~/ICME/exp"))
SRC = os.path.join(ROOT, "harness/rtl/bc_jpeg")
HARNESS = os.path.join(ROOT, "harness")
RUNS = os.path.join(ROOT, "runs")
STIM = os.path.join(ROOT, "stimuli/jpeg_0001.hex")
W, H = 1280, 720

TARGETS = {
    "B": "jpeg_output.v",
    "C": "jpeg_dht.v",
}


def build_and_run(rdir, target):
    rtl = os.path.join(rdir, "rtl")
    env = dict(os.environ, RTL_DIR=rtl)
    # The simulator runs inside its own session so a timeout can kill the whole
    # group. subprocess.run(timeout=...) only kills the bash wrapper and leaves
    # vvp spinning forever, which is what drove the machine load to 16-24.
    proc = subprocess.Popen(
        ["bash", os.path.join(HARNESS, "run_jpeg.sh"), rdir, STIM],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, env=env, start_new_session=True)
    try:
        log, _ = proc.communicate(timeout=420)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()
        try:
            log, _ = proc.communicate(timeout=30)
        except Exception:
            log = ""
        log = (log or "") + "\nTIMEOUT"
    open(os.path.join(rdir, "sim.log"), "w").write(log or "")
    out = os.path.join(rdir, "out.txt")
    if not os.path.exists(out) or os.path.getsize(out) < 1000:
        return False
    subprocess.run([sys.executable, os.path.join(HARNESS, "jpeg_frame.py"), out,
                    os.path.join(rdir, "frame.ppm"), str(W), str(H)], capture_output=True)
    return os.path.exists(os.path.join(rdir, "frame.ppm"))


def main():
    per_class = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    rng = random.Random(seed)

    jobs = []
    for arch, target in TARGETS.items():
        src_path = os.path.join(SRC, target)
        src = open(src_path, encoding="latin-1").read().split("\n")
        picked = []

        # structure mutants come from a handful of case blocks, so cap them:
        # per_class of them per block would swamp the other eight classes
        for bi, blk in enumerate(MC.case_blocks(src)):
            for k in range(min(per_class, 3)):
                lines, info = MC.mutate_case(src, blk, random.Random(seed * 7919 + bi * 131 + k))
                if lines is None:
                    continue
                # the batch seed belongs in the id, otherwise every batch
                # rewrites the same run directories instead of adding mutants
                iid = "%s_structure_s%d_b%d_%d" % (arch.lower(), seed, bi, k)
                if os.path.exists(os.path.join(RUNS, iid)):
                    continue
                picked.append((iid, lines, {"class": "structure", **(info or {})}))

        for cls in MT.CLASSES:
            if cls == "structure":
                continue
            pool = MT.candidates(src, cls)
            rng.shuffle(pool)
            made = 0
            for idx in pool:
                if made >= per_class:
                    break
                iid = "%s_%s_%d" % (arch.lower(), cls, idx)
                if os.path.exists(os.path.join(RUNS, iid)):
                    # already measured by an earlier batch: keep it untouched
                    continue
                lines, info = MT.mutate_text(src, cls, idx, seed=seed * 1000 + idx % 997)
                if lines is None:
                    continue
                made += 1
                picked.append((iid, lines, info))

        arch_jobs = []
        for iid, lines, info in picked:
            rdir = os.path.join(RUNS, iid)
            os.makedirs(rdir, exist_ok=True)
            rtl = os.path.join(rdir, "rtl")
            if os.path.exists(rtl):
                shutil.rmtree(rtl)
            shutil.copytree(SRC, rtl)
            open(os.path.join(rtl, target), "w", encoding="latin-1").write("\n".join(lines))
            rec = {"id": iid, "archetype": arch, "target": target}
            rec.update(info or {})
            json.dump(rec, open(os.path.join(rdir, "meta.json"), "w"), indent=1)
            arch_jobs.append((iid, rdir, target))
        jobs.append(arch_jobs)

    # interleave the archetypes: the thread pool consumes the queue in order,
    # so a fixed time budget would otherwise expand B completely and never
    # reach C
    flat = []
    for i in range(max(len(j) for j in jobs)):
        for j in jobs:
            if i < len(j):
                flat.append(j[i])
    jobs = flat
    print("mutants", len(jobs), flush=True)

    def work(job):
        iid, rdir, target = job
        return iid, build_and_run(rdir, target)

    ok = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for iid, good in ex.map(work, jobs):
            ok += bool(good)
            print("done", iid, good, flush=True)
    print("built", ok, "of", len(jobs))


if __name__ == "__main__":
    main()
