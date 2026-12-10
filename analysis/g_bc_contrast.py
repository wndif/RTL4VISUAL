"""Controlled B-vs-C contrast: which descriptors separate the two archetypes.

B and C share one decoder and one stimulus, so a difference here cannot be
attributed to content or design.  Two-sided Mann-Whitney U with tie-corrected
normal approximation, rank-biserial effect size, and a Bonferroni threshold
over the 12 descriptors.  This is the evidence for an architecture-indexed
test set: the descriptors that separate B from C are exactly the ones a
syntax-only test set would not look at.
"""
import numpy as np

import common as C


def rankdata(x):
    x = np.asarray(x, float)
    order = np.argsort(x, kind="mergesort")
    r = np.empty(len(x))
    r[order] = np.arange(len(x), dtype=float)
    xs = x[order]
    i = 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and xs[j + 1] == xs[i]:
            j += 1
        if j > i:
            r[order[i:j + 1]] = (i + j) / 2.0
        i = j + 1
    return r


def mannwhitney(x, y):
    """Two-sided p (normal approximation, tie-corrected) and rank-biserial r."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    n1, n2 = len(x), len(y)
    allv = np.concatenate([x, y])
    r = rankdata(allv)
    U1 = r[:n1].sum() - n1 * (n1 + 1) / 2.0
    r_rb = 2.0 * U1 / (n1 * n2) - 1.0
    # tie correction for the variance
    _, counts = np.unique(allv, return_counts=True)
    tie = (counts ** 3 - counts).sum() / ((n1 + n2) * (n1 + n2 - 1))
    mu = n1 * n2 / 2.0
    sd = np.sqrt(n1 * n2 / 12.0 * ((n1 + n2 + 1) - tie))
    if sd <= 0:
        return 1.0, r_rb
    z = (U1 - mu + 0.5 * np.sign(U1 - mu)) / sd
    # two-sided normal tail (numpy has no erfc)
    import math
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return float(min(p, 1.0)), float(r_rb)


def main():
    ds = C.load_all()
    d = ds.subset(ds.real)
    b = d.subset(d.arch == "B")
    c = d.subset(d.arch == "C")
    print("B n=%d, C n=%d (controlled: same decoder, same stimulus)" % (len(b), len(c)))

    rows = []
    for j, key in enumerate(C.DESCRIPTORS):
        x, y = b.X[:, j], c.X[:, j]
        p, r = mannwhitney(x, y)
        rows.append([C.DESC_LABEL[key], "%.3f" % np.median(x), "%.3f" % np.median(y),
                     "%.4f" % p, "%+.2f" % r,
                     "**" if p < 0.05 / len(C.DESCRIPTORS) else ("*" if p < 0.05 else "")])
    C.print_table("G1. B vs C descriptor contrast (Mann-Whitney, effect size r)",
                  ["descriptor", "median B", "median C", "p", "r", ""], rows,
                  aligns=["l", "r", "r", "r", "r", "l"])
    C.save_table("g_bc_contrast", ["descriptor", "median_B", "median_C", "p", "r", "sig"], rows)

    strict = [r[0] for r in rows if r[5] == "**"]
    sig = [r[0] for r in rows if r[5]]
    print("\n%d/%d descriptors differ at uncorrected p<0.05; %d survive Bonferroni"
          " p<%.4f: %s" % (len(sig), len(C.DESCRIPTORS), len(strict),
                           0.05 / len(C.DESCRIPTORS), ", ".join(strict)))

    # quality metrics for completeness
    rows = []
    for j, m in enumerate(C.METRICS):
        p, r = mannwhitney(b.M[:, j], c.M[:, j])
        rows.append([C.METRIC_LABEL[m], "%.2f" % np.median(b.M[:, j]),
                     "%.2f" % np.median(c.M[:, j]), "%.4f" % p, "%+.2f" % r])
    C.print_table("G2. B vs C quality metrics", ["metric", "median B", "median C", "p", "r"],
                  rows, aligns=["l", "r", "r", "r", "r"])


if __name__ == "__main__":
    main()
