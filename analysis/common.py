"""Shared utilities for the RTL4VISUAL analysis modules.

Reads $ICME_ROOT/manifest/<arch>_{sig,obs}.csv, writes every table to
$ICME_ROOT/analysis/out/ (never /tmp).

Conventions
-----------
* DESCRIPTORS: the 12-dimensional impact signature phi (no quality metric).
* METRICS: the four quality measures (PSNR, SSIM, worst-block SSIM, edge corr).
* ``observable`` comes from the obs table (1 = frame differs from gold).
  Unobservable mutants carry PSNR = 100 and an all-zero signature, so every
  analysis must filter on ``observable == 1`` unless it explicitly says
  otherwise.
"""
import csv
import os

import numpy as np

ROOT = os.environ.get("ICME_ROOT", os.path.expanduser("~/ICME/exp"))
MANIFEST = os.path.join(ROOT, "manifest")
OUT = os.path.join(ROOT, "analysis", "out")
os.makedirs(OUT, exist_ok=True)

ARCHS = ["a", "b", "c", "d"]

DESCRIPTORS = ["frac", "bbox", "spread", "worst", "mean_abs", "blockiness",
               "ring", "cdr", "cdg", "cdb", "rowdom", "coldom"]

DESC_LABEL = {
    "frac": "affected area",
    "bbox": "bbox area",
    "spread": "spatial spread",
    "worst": "worst-1% magnitude",
    "mean_abs": "mean magnitude",
    "blockiness": "blockiness",
    "ring": "ringing ratio",
    "cdr": "colour drift (R)",
    "cdg": "colour drift (G)",
    "cdb": "colour drift (B)",
    "rowdom": "row dominance",
    "coldom": "column dominance",
}

METRICS = ["psnr", "ssim", "ssim_worst", "edge"]
METRIC_LABEL = {"psnr": "PSNR", "ssim": "SSIM",
                "ssim_worst": "worst-block SSIM", "edge": "edge structure"}


class Dataset:
    """Rows of the four signature tables joined with their observability flags."""

    def __init__(self, ids, arch, cls, target, X, M, obs):
        self.ids = np.asarray(ids)
        self.arch = np.asarray(arch)
        self.cls = np.asarray(cls)
        self.target = np.asarray(target)
        self.X = np.asarray(X, float)      # n x 12 descriptors
        self.M = np.asarray(M, float)      # n x 4 metrics
        self.obs = np.asarray(obs, int)
        # obs.py flags deadlocks/truncations as observable even though they
        # emit no frame; a row is a real artifact only if at least one pixel
        # differs (paper eq. 2, ||Delta||_inf >= 1 <=> frac > 0).
        self.real = (self.obs == 1) & (self.X[:, 0] > 0)

    def __len__(self):
        return len(self.ids)

    def unique_mask(self, decimals=6):
        """First occurrence of each distinct signature vector.

        25 of 104 artifacts repeat another artifact's signature exactly (e.g.
        several mutants all yield a black frame).  For localisation and for
        the identifiability bound those duplicates are leakage: a held-out
        point would be scored against an identical twin.  Variance and
        severity analyses keep every mutant, because each is a real sample.
        """
        X = np.round(self.X, decimals)
        _, first = np.unique(X, axis=0, return_index=True)
        mask = np.zeros(len(self), bool)
        mask[np.sort(first)] = True
        return mask

    def cols(self, names, table="X"):
        src = self.X if table == "X" else self.M
        names = list(names)
        return src[:, [DESCRIPTORS.index(c) for c in names]] if table == "X" \
            else src[:, [METRICS.index(c) for c in names]]

    def subset(self, mask):
        mask = np.asarray(mask, bool)
        return Dataset(self.ids[mask], self.arch[mask], self.cls[mask],
                       self.target[mask], self.X[mask], self.M[mask], self.obs[mask])


def _read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_all(verbose=False):
    ids, arch, cls, target, X, M, obs = [], [], [], [], [], [], []
    for a in ARCHS:
        sigp = os.path.join(MANIFEST, "%s_sig.csv" % a)
        obsp = os.path.join(MANIFEST, "%s_obs.csv" % a)
        if not os.path.exists(sigp):
            continue
        omap = {}
        if os.path.exists(obsp):
            for r in _read_csv(obsp):
                omap[r["id"]] = int(float(r.get("observable", 0) or 0))
        for r in _read_csv(sigp):
            ids.append(r["id"])
            arch.append(r["archetype"])
            cls.append(r["cls"])
            target.append(r["target"])
            X.append([float(r[d]) for d in DESCRIPTORS])
            M.append([float(r[m]) for m in METRICS])
            obs.append(omap.get(r["id"], 0))
    ds = Dataset(ids, arch, cls, target, X, M, obs)
    if verbose:
        report_coverage(ds)
    return ds


def report_coverage(ds):
    print("coverage: %d signature rows | %d flagged observable by obs.py | "
          "%d real artifacts (frac>0)" % (len(ds), int(ds.obs.sum()), int(ds.real.sum())))
    for a in "ABCD":
        m = ds.arch == a
        print("  %s  rows %3d  flagged %3d  real %3d  classes %2d"
              % (a, m.sum(), int(ds.obs[m].sum()), int(ds.real[m].sum()),
                 len(set(ds.cls[m]))))


# --------------------------------------------------------------------------
# variance decomposition
# --------------------------------------------------------------------------

def eta2(y, labels):
    """One-way eta^2 = SS_between / SS_total."""
    y = np.asarray(y, float)
    labels = np.asarray(labels)
    gm = y.mean()
    sst = float(((y - gm) ** 2).sum())
    if sst <= 1e-12:
        return float("nan")
    ssb = 0.0
    for g in np.unique(labels):
        m = labels == g
        ssb += m.sum() * (y[m].mean() - gm) ** 2
    return ssb / sst


def omega2(y, labels):
    """Unbiased effect size omega^2 = (SSB - dfB*MSW) / (SST + MSW)."""
    y = np.asarray(y, float)
    labels = np.asarray(labels)
    n = len(y)
    gm = y.mean()
    sst = float(((y - gm) ** 2).sum())
    groups = [y[labels == g] for g in np.unique(labels)]
    k = len(groups)
    if n <= k or sst <= 1e-12:
        return float("nan")
    ssb = sum(len(g) * (g.mean() - gm) ** 2 for g in groups)
    ssw = sst - ssb
    msb, msw = ssb / (k - 1), ssw / (n - k)
    return float((ssb - (k - 1) * msw) / (sst + msw))


def _perm_eta2(y, labels, n_perm=10000, seed=0):
    """Permutation p-value for eta^2 (labels exchangeable under H0)."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y, float)
    labels = np.asarray(labels)
    obs = eta2(y, labels)
    codes = np.unique(labels)
    inv = np.searchsorted(codes, labels)
    yc = y - y.mean()
    sst = float((yc ** 2).sum())
    if sst <= 1e-12:
        return obs, float("nan")
    count_mat = np.bincount(inv, minlength=len(codes)).astype(float)
    hits = 0
    batch = 1000
    done = 0
    while done < n_perm:
        b = min(batch, n_perm - done)
        perm = np.argsort(rng.random((b, len(y))), axis=1)
        lab = inv[perm]                     # b x n: permuted labels only;
        # the values stay in place, otherwise the (value, label) pairing is
        # merely reordered and every permutation reproduces the observed SSB.
        sums = np.zeros((b, len(codes)))
        for j in range(len(codes)):
            sums[:, j] = (yc[None, :] * (lab == j)).sum(axis=1)
        ssb = (sums ** 2 / count_mat[None, :]).sum(axis=1)
        hits += int((ssb / sst >= obs - 1e-12).sum())
        done += b
    return obs, (hits + 1) / (n_perm + 1)


def _design(labels):
    labels = np.asarray(labels)
    levels = np.unique(labels)
    D = np.zeros((len(labels), len(levels) - 1))
    for j, lev in enumerate(levels[1:]):
        D[:, j] = (labels == lev).astype(float)
    return D


def _sse(y, *factors):
    cols = [np.ones((len(y), 1))]
    for f in factors:
        cols.append(_design(f))
    A = np.hstack(cols)
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    resid = y - A @ coef
    return float((resid ** 2).sum())


def partial_eta2(y, cls, arch):
    """Partial eta^2 of each factor in the two-way (unbalanced) model.

    class is partially nested in archetype, so the marginal eta^2 of class
    partly reflects the archetype; the partial values isolate what each
    factor adds given the other.
    """
    y = np.asarray(y, float)
    sse_full = _sse(y, cls, arch)
    sse_no_cls = _sse(y, arch)
    sse_no_arch = _sse(y, cls)
    p_cls = (sse_no_cls - sse_full) / sse_no_cls if sse_no_cls > 0 else float("nan")
    p_arch = (sse_no_arch - sse_full) / sse_no_arch if sse_no_arch > 0 else float("nan")
    return p_cls, p_arch


# --------------------------------------------------------------------------
# agreement
# --------------------------------------------------------------------------

def cohen_kappa(a, b):
    """Cohen's kappa for two label vectors (nominal)."""
    a = np.asarray(a)
    b = np.asarray(b)
    n = len(a)
    labels = np.unique(np.concatenate([a, b]))
    po = float((a == b).mean())
    pe = 0.0
    for lab in labels:
        pe += (a == lab).mean() * (b == lab).mean()
    if pe >= 1.0:
        return float("nan")
    return (po - pe) / (1.0 - pe)


def kappa_ci(a, b, n_boot=2000, seed=0):
    """Bootstrap 95% CI of Cohen's kappa."""
    rng = np.random.default_rng(seed)
    a = np.asarray(a)
    b = np.asarray(b)
    n = len(a)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        vals.append(cohen_kappa(a[idx], b[idx]))
    vals = np.array([v for v in vals if not np.isnan(v)])
    if vals.size == 0:
        return float("nan"), float("nan")
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def spearman(x, y):
    """Spearman rank correlation (ties averaged)."""
    def rank(v):
        order = np.argsort(v, kind="mergesort")
        r = np.empty(len(v), float)
        r[order] = np.arange(len(v), dtype=float)
        # average ties
        sv = np.asarray(v)[order]
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and sv[j + 1] == sv[i]:
                j += 1
            if j > i:
                r[order[i:j + 1]] = (i + j) / 2.0
            i = j + 1
        return r
    rx, ry = rank(np.asarray(x, float)), rank(np.asarray(y, float))
    rx = rx - rx.mean()
    ry = ry - ry.mean()
    den = np.sqrt((rx ** 2).sum() * (ry ** 2).sum())
    return float((rx * ry).sum() / den) if den > 0 else float("nan")


# --------------------------------------------------------------------------
# k-NN and clustering
# --------------------------------------------------------------------------

def standardize(X, ref=None):
    """Z-score with statistics taken from ``ref`` (row-wise LODO-safe)."""
    X = np.asarray(X, float)
    ref = X if ref is None else np.asarray(ref, float)
    mu = ref.mean(axis=0)
    sd = ref.std(axis=0)
    sd[sd < 1e-9] = 1.0
    return (X - mu) / sd


def pairwise_dist(X):
    X = np.asarray(X, float)
    sq = (X ** 2).sum(axis=1)
    D = sq[:, None] + sq[None, :] - 2 * X @ X.T
    np.maximum(D, 0, out=D)
    return np.sqrt(D)


def knn_predict(D, y, train_idx, test_idx, k=5):
    """Majority vote over the k nearest training rows (ties -> nearest first).

    Returns (top1, top3) label arrays. Voting ties are broken by the summed
    inverse-distance rank of the tied labels, so the result is deterministic.
    """
    y = np.asarray(y)
    top1, top3 = [], []
    for i in test_idx:
        d = D[i, train_idx]
        order = np.argsort(d, kind="mergesort")[:k]
        dist = d[order]
        labs = y[np.asarray(train_idx)[order]]
        counts = {}
        first = {}
        for rank, (lab, di) in enumerate(zip(labs, dist)):
            counts[lab] = counts.get(lab, 0) + 1
            first.setdefault(lab, (di, rank))
        ranked = sorted(counts.items(), key=lambda kv: (-kv[1], first[kv[0]]))
        top1.append(ranked[0][0])
        top3.append([lab for lab, _ in ranked[:3]])
    return np.array(top1), top3


def loo_knn(D, y, k=5):
    idx = np.arange(len(y))
    return knn_predict(D, y, idx, idx, k=k)


def single_link(D, eps):
    """Single-linkage clusters: union-find over pairs with distance <= eps."""
    n = D.shape[0]
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    ii, jj = np.where(np.triu(D <= eps, 1))
    for a, b in zip(ii, jj):
        union(int(a), int(b))
    return np.array([find(i) for i in range(n)])


def majority_label(labels):
    """Deterministic majority vote with sorted tie-break."""
    vals, counts = np.unique(np.asarray(labels), return_counts=True)
    if not len(vals):
        return None
    top = counts.max()
    return sorted(vals[counts == top])[0]


# --------------------------------------------------------------------------
# printing
# --------------------------------------------------------------------------

def print_table(title, header, rows, aligns=None):
    rows = [[("" if v is None else (("%.3f" % v) if isinstance(v, float) else str(v)))
             for v in r] for r in rows]
    widths = [max(len(str(header[i])), *(len(r[i]) for r in rows)) if rows
              else len(str(header[i])) for i in range(len(header))]
    line = "  ".join(str(h).ljust(w) for h, w in zip(header, widths))
    print("\n" + title)
    print("-" * len(line))
    print(line)
    print("-" * len(line))
    for r in rows:
        cells = []
        for i, (v, w) in enumerate(zip(r, widths)):
            cells.append(v.rjust(w) if (aligns and aligns[i] == "r") else v.ljust(w))
        print("  ".join(cells))
    print("-" * len(line))


def save_table(name, header, rows):
    """Persist a table as TSV in analysis/out for the paper-writing step."""
    path = os.path.join(OUT, name + ".tsv")
    with open(path, "w", newline="") as f:
        f.write("\t".join(str(h) for h in header) + "\n")
        for r in rows:
            f.write("\t".join(str(v) for v in r) + "\n")
    return path
