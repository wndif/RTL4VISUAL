"""Analysis (e): frozen CLIP (ViT-B/32) features as a localisation baseline.

The reviewer asked whether the failure to recover the defect class is an
artefact of our hand-crafted 12-D signature.  We therefore repeat the exact
protocol on the same defective frames with a frozen, pretrained visual encoder:

  * one embedding per defective frame (the frame itself, not the difference
    map), L2-normalised,
  * k-NN with k=5, leave-one-out, for archetype / class / B-vs-C / LODO,
  * Algorithm 1 (single-link clustering + majority vote) in CLIP space to get
    the identifiability ceiling for comparison with the descriptor space.

Features are cached in analysis/out/clip_feats.npz so the analysis can be
re-run without the encoder.
"""
import os

import numpy as np

import common as C

FEAT = os.path.join(C.OUT, "clip_feats.npz")
CACHE = os.path.join(os.environ.get("ICME_ROOT", os.path.expanduser("~/ICME/exp")), ".cache_hf")


def frame_path(iid):
    for name in ("frame.ppm", "frame.pgm"):
        p = os.path.join(C.ROOT, "runs", iid, name)
        if os.path.exists(p):
            return p
    return None


def extract(ds):
    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    os.makedirs(CACHE, exist_ok=True)
    import torch
    import open_clip
    from PIL import Image

    torch.set_num_threads(6)
    # the released OpenAI ViT-B/32 weights were trained with QuickGELU; without
    # force_quick_gelu open_clip builds the GELU variant and silently warns
    model, _, preprocess = open_clip.create_model_and_transforms(
        "ViT-B-32", pretrained="openai", cache_dir=CACHE, force_quick_gelu=True)
    model.eval()
    feats = []
    with torch.no_grad():
        for i, iid in enumerate(ds.ids):
            p = frame_path(iid)
            if p is None:
                feats.append(np.zeros(512, np.float32))
                continue
            img = Image.open(p).convert("RGB")
            x = preprocess(img).unsqueeze(0)
            f = model.encode_image(x)
            f = f / f.norm(dim=-1, keepdim=True)
            feats.append(f.cpu().numpy()[0])
            if (i + 1) % 20 == 0:
                print("  encoded %d/%d" % (i + 1, len(ds.ids)), flush=True)
    X = np.asarray(feats, np.float32)
    np.savez(FEAT, ids=np.array(ds.ids), X=X)
    print("saved %d x %d CLIP features to %s" % (X.shape[0], X.shape[1], FEAT))
    return X


def main():
    ds = C.load_all(verbose=True)
    d = ds.subset(ds.real)
    d = d.subset(d.unique_mask())
    if os.path.exists(FEAT):
        z = np.load(FEAT, allow_pickle=True)
        cached = list(z["ids"])
        if cached == list(d.ids):
            X = z["X"]
            print("loaded cached CLIP features", X.shape)
        else:
            print("cache mismatch (%d vs %d rows), re-extracting" % (len(cached), len(d.ids)))
            X = extract(d)
    else:
        X = extract(d)

    if not np.any(X):
        print("no CLIP features available")
        return

    import c_knn as CK
    import d_ceiling as DC

    X = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    own = C.standardize(d.X)

    rows = []

    def add(name, Xa, ya, ncls):
        a1, a3, f1, _ = CK.eval_loo(Xa, ya)
        rows.append([name, len(ya), ncls, "%.3f" % a1, "%.3f" % a3, "%.3f" % f1])

    add("archetype 4-way (descriptor)", own, d.arch, 4)
    add("archetype 4-way (CLIP)", X, d.arch, 4)
    m = (d.arch == "B") | (d.arch == "C")
    add("B vs C (descriptor)", own[m], d.arch[m], 2)
    add("B vs C (CLIP)", X[m], d.arch[m], 2)
    add("class 9-way (descriptor)", own, d.cls, 9)
    add("class 9-way (CLIP)", X, d.cls, 9)
    add("class within B/C (descriptor)", own[m], d.cls[m], len(set(d.cls[m])))
    add("class within B/C (CLIP)", X[m], d.cls[m], len(set(d.cls[m])))

    C.print_table("E1. frozen CLIP ViT-B/32 vs the 12-D descriptor signature (k=5, LOO)",
                  ["task", "n", "K", "top-1", "top-3", "macro-F1"], rows,
                  aligns=["l", "r", "r", "r", "r", "r"])
    C.save_table("e_clip_knn", ["task", "n", "K", "top1", "top3", "macro_f1"], rows)

    # LODO on class in CLIP space
    rows = []
    for a in "ABCD":
        te = d.arch == a
        tr = ~te
        p1, p3 = CK.fit_predict(X[tr], d.cls[tr], X[te])
        rows.append([a, int(te.sum()), "%.3f" % float((p1 == d.cls[te]).mean()),
                     "%.3f" % CK.topk_acc(p3, d.cls[te]),
                     "%.3f" % CK.macro_f1(d.cls[te], p1)])
    C.print_table("E2. CLIP, leave-one-design-out on defect class",
                  ["held out", "n", "top-1", "top-3", "macro-F1"], rows,
                  aligns=["l", "r", "r", "r", "r"])
    C.save_table("e_clip_lodo", ["held_out", "n", "top1", "top3", "macro_f1"], rows)

    # ceiling in CLIP space
    D = C.pairwise_dist(X)
    n = len(X)
    scale = float(np.median(D[np.triu_indices(n, 1)]))
    fr = [0.02, 0.05, 0.08, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50, 0.70, 1.00]
    rows = []
    for f in fr:
        eps = f * scale
        ci, nc = DC.ceiling_in_sample(D, d.cls, eps)
        clo, call, cov, _ = DC.ceiling_loo(D, d.cls, eps)
        rows.append(["%.2f" % f, nc, "%.2f" % cov, "%.3f" % ci,
                     "%.3f" % clo if clo == clo else "-", "%.3f" % call])
    C.print_table("E3. identifiability ceiling in CLIP space, defect class (n=%d)" % n,
                  ["eps/med", "clusters", "coverage", "in-sample", "LOO(covered)", "LOO(all)"],
                  rows, aligns=["r"] * 6)
    C.save_table("e_clip_ceiling",
                 ["eps_rel", "clusters", "coverage", "in_sample", "loo_covered", "loo_all"], rows)


if __name__ == "__main__":
    main()
