"""Analysis (b): severity distribution and agreement between quality metrics.

Population: real artifacts only (frac > 0).  Unobservable mutants carry
PSNR = 100 and must never enter a severity statistic.

Parts
  1. PSNR distribution overall and per archetype (quantiles, mass below the
     15 dB "severe" line, mass above 35 dB).
  2. Is the distribution bimodal?  Two-component 1D Gaussian mixture vs a
     single component (BIC), plus the bimodality coefficient.
  3. Cohen's kappa between the four metrics, on a common three-level severity
     scale and on the binary "severe" split, with bootstrap CIs, plus
     Spearman rank agreement as a threshold-free cross-check.
"""
import numpy as np

import common as C

# severity tiers: severe / moderate / mild.  Thresholds are stated in the
# table so the paper can report them verbatim.
THRESH = {
    "psnr": (15.0, 30.0, "lower"),
    "ssim": (0.50, 0.90, "lower"),
    "ssim_worst": (0.20, 0.70, "lower"),
    "edge": (0.20, 0.70, "lower"),
}
TIERS = ["severe", "moderate", "mild"]


def tier(v, metric):
    a, b, _ = THRESH[metric]
    if v < a:
        return 0
    if v < b:
        return 1
    return 2


def gmm1d(x, k=2, n_restart=8, iters=400, seed=0):
    """Tiny 1D Gaussian mixture by EM; returns (bic, params)."""
    x = np.asarray(x, float)
    n = len(x)
    rng = np.random.default_rng(seed)
    best = None
    for r in range(n_restart):
        mu = np.sort(rng.choice(x, k, replace=False)) if r == 0 else np.sort(
            rng.uniform(x.min(), x.max(), k))
        var = np.full(k, x.var() + 1e-6)
        w = np.full(k, 1.0 / k)
        ll_old = -np.inf
        for _ in range(iters):
            # responsibility
            logp = np.empty((n, k))
            for j in range(k):
                logp[:, j] = (np.log(w[j] + 1e-12)
                              - 0.5 * np.log(2 * np.pi * var[j])
                              - 0.5 * (x - mu[j]) ** 2 / var[j])
            m = logp.max(axis=1, keepdims=True)
            resp = np.exp(logp - m)
            resp /= resp.sum(axis=1, keepdims=True)
            ll = float((m[:, 0] + np.log(resp.sum(axis=1) + 1e-300)).sum())
            nk = resp.sum(axis=0) + 1e-12
            w = nk / n
            mu = (resp * x[:, None]).sum(axis=0) / nk
            var = ((resp * (x[:, None] - mu) ** 2).sum(axis=0) / nk) + 1e-9
            if abs(ll - ll_old) < 1e-9:
                break
            ll_old = ll
        if best is None or ll > best[0]:
            best = (ll, w.copy(), mu.copy(), var.copy())
    ll, w, mu, var = best
    k_par = 3 * k - 1
    bic = -2 * ll + k_par * np.log(n)
    order = np.argsort(mu)
    return bic, w[order], mu[order], var[order], ll


def bimodality_coef(x):
    x = np.asarray(x, float)
    n = len(x)
    m = x.mean()
    s = x.std(ddof=0)
    if s == 0:
        return float("nan")
    skew = float(((x - m) ** 3).mean() / s ** 3)
    kurt = float(((x - m) ** 4).mean() / s ** 4) - 3.0
    return float((skew ** 2 + 1) / (kurt + 3 * (n - 1) ** 2 / ((n - 2) * (n - 3))))


def weighted_kappa(a, b, K):
    """Linear-weighted kappa for ordinal labels 0..K-1."""
    a = np.asarray(a, int)
    b = np.asarray(b, int)
    O = np.zeros((K, K))
    for i, j in zip(a, b):
        O[i, j] += 1
    O /= O.sum()
    r, c = O.sum(axis=1), O.sum(axis=0)
    E = np.outer(r, c)
    W = np.abs(np.subtract.outer(np.arange(K), np.arange(K))) / (K - 1)
    den = (W * E).sum()
    return float(1 - (W * O).sum() / den) if den > 0 else float("nan")


def main():
    ds = C.load_all(verbose=True)
    d = ds.subset(ds.real)
    n = len(d)
    psnr = d.M[:, C.METRICS.index("psnr")]
    print("\nseverity population: n=%d real artifacts (PSNR<100: %d)"
          % (n, int((psnr < 99.9).sum())))

    # ---- 1. PSNR distribution
    qs = [0, 5, 25, 50, 75, 95, 100]
    rows = []
    for tag, v in [("all", psnr)] + [(a, psnr[d.arch == a]) for a in "ABCD"]:
        if len(v) == 0:
            rows.append([tag, 0] + ["-"] * 6)
            continue
        q = np.percentile(v, qs)
        rows.append([tag, len(v)] + ["%.1f" % x for x in q])
    C.print_table("B1. PSNR (dB) distribution, real artifacts only",
                  ["group", "n", "min", "p5", "p25", "med", "p75", "p95"], rows,
                  aligns=["l"] + ["r"] * 7)
    C.save_table("b_psnr_quantiles",
                 ["group", "n", "min", "p5", "p25", "med", "p75", "p95"], rows)

    print("\nPSNR mass: <15 dB %.1f%%  15-30 %.1f%%  >30 %.1f%%  >35 %.1f%%  (n=%d)"
          % (100 * (psnr < 15).mean(), 100 * ((psnr >= 15) & (psnr < 30)).mean(),
             100 * (psnr >= 30).mean(), 100 * (psnr > 35).mean(), n))
    for a in "ABCD":
        v = psnr[d.arch == a]
        if len(v):
            print("  %s n=%2d  <15 dB %5.1f%%  median %5.2f dB"
                  % (a, len(v), 100 * (v < 15).mean(), np.median(v)))

    # ---- 2. bimodality
    bic2, w, mu, var, ll = gmm1d(psnr, k=2, seed=3)
    mu0, sd0 = psnr.mean(), psnr.std(ddof=0)
    ll1 = float(np.sum(-0.5 * np.log(2 * np.pi * sd0 ** 2) - 0.5 * (psnr - mu0) ** 2 / sd0 ** 2))
    bic1 = -2 * ll1 + 2 * np.log(len(psnr))
    print("\nB2. bimodality of PSNR (dB)")
    print("  single Gaussian   BIC %8.2f  (mu %.2f, sd %.2f)" % (bic1, mu0, sd0))
    print("  two-component GMM BIC %8.2f  components: %s"
          % (bic2, ", ".join("%.0f%% @ %.1f dB (sd %.1f)" % (100 * wi, mi, np.sqrt(vi))
                             for wi, mi, vi in zip(w, mu, var))))
    print("  delta BIC (1 - 2) %8.2f  -> %s" % (bic1 - bic2,
          "two components preferred" if bic2 < bic1 else "one component preferred"))
    print("  bimodality coefficient %.3f (>0.555 suggests bimodality)" % bimodality_coef(psnr))

    # ---- 3. kappa
    print("\nB3. severity tiers and pairwise agreement (n=%d)" % n)
    labs3, labs2 = {}, {}
    for m in C.METRICS:
        v = d.M[:, C.METRICS.index(m)]
        labs3[m] = np.array([tier(x, m) for x in v])
        labs2[m] = (labs3[m] == 0).astype(int)
        cnt = [int((labs3[m] == t).sum()) for t in range(3)]
        print("  %-16s severe %3d  moderate %3d  mild %3d   thresholds %s"
              % (C.METRIC_LABEL[m], cnt[0], cnt[1], cnt[2], THRESH[m][:2]))

    rows = []
    for i, m1 in enumerate(C.METRICS):
        for m2 in C.METRICS[i + 1:]:
            k2 = C.cohen_kappa(labs2[m1], labs2[m2])
            k3 = weighted_kappa(labs3[m1], labs3[m2], 3)
            rho = C.spearman(d.M[:, C.METRICS.index(m1)], d.M[:, C.METRICS.index(m2)])
            lo, hi = C.kappa_ci(labs2[m1], labs2[m2], n_boot=1000, seed=7)
            rows.append([C.METRIC_LABEL[m1], C.METRIC_LABEL[m2],
                         "%.3f [%.2f,%.2f]" % (k2, lo, hi), "%.3f" % k3, "%.3f" % rho])
    C.print_table("B3. pairwise agreement between severity measures",
                  ["metric A", "metric B", "kappa(severe) [95% CI]", "kappa_w(3-tier)", "Spearman"],
                  rows, aligns=["l", "l", "r", "r", "r"])
    C.save_table("b_kappa", ["metric_a", "metric_b", "kappa_binary", "kappa_weighted",
                             "spearman"], rows)

    # ---- 4. per-class severity
    print()
    rows = []
    for c in sorted(set(d.cls)):
        v = psnr[d.cls == c]
        if len(v) < 3:
            continue
        rows.append([c, len(v), "%.1f" % np.median(v), "%.1f" % v.min(),
                     "%.0f%%" % (100 * (v < 15).mean())])
    C.print_table("B4. severity by defect class (classes with n>=3)",
                  ["class", "n", "median PSNR", "min", "% <15 dB"], rows,
                  aligns=["l", "r", "r", "r", "r"])
    C.save_table("b_severity_by_class", ["class", "n", "median_psnr", "min", "pct_below_15"], rows)

    rows = []
    for a in "ABCD":
        v = psnr[d.arch == a]
        if not len(v):
            continue
        rows.append([a, len(v), "%.1f" % np.median(v), "%.1f" % v.min(),
                     "%.0f%%" % (100 * (v < 15).mean())])
    C.print_table("B5. severity by archetype",
                  ["archetype", "n", "median PSNR", "min", "% <15 dB"], rows,
                  aligns=["l", "r", "r", "r", "r"])
    C.save_table("b_severity_by_arch", ["archetype", "n", "median_psnr", "min", "pct_below_15"], rows)


if __name__ == "__main__":
    main()
