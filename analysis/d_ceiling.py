"""Analysis (d): identifiability ceiling of the impact signature.

Algorithm 1 of the paper groups signatures by single linkage at resolution
eps and assigns each group its majority class; the resulting weighted
majority accuracy is the best any predictor can reach at that resolution.

Two estimators are reported:
  * in-sample  - cluster all points, score the same points (optimistic, the
    version the current manuscript uses),
  * leave-one-out - for every point, cluster the remaining n-1 points, then
    predict from the union of the clusters that its eps-neighbours belong to;
    a point with no neighbour inside eps abstains (counted as an error in the
    "all" column, excluded from the "covered" column).

The gap between the two is the optimism of the published bound.
"""
import numpy as np

import common as C


def cluster_labels(D, eps):
    n = D.shape[0]
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    ii, jj = np.where(np.triu(D <= eps, 1))
    for a, b in zip(ii, jj):
        ra, rb = find(int(a)), find(int(b))
        if ra != rb:
            parent[rb] = ra
    return np.array([find(i) for i in range(n)])


def ceiling_in_sample(D, y, eps):
    lab = cluster_labels(D, eps)
    correct = 0
    for c in np.unique(lab):
        m = lab == c
        vals, cnt = np.unique(np.asarray(y)[m], return_counts=True)
        correct += int(cnt.max())
    return correct / len(y), len(np.unique(lab))


def ceiling_loo(D, y, eps):
    n = len(y)
    y = np.asarray(y)
    covered = 0
    correct_cov = 0
    correct_all = 0
    nclust = 0
    idx = np.arange(n)
    for i in range(n):
        keep = idx != i
        Ds = D[np.ix_(keep, keep)]
        lab = cluster_labels(Ds, eps)
        ys = y[keep]
        nb = np.where(D[i, keep] <= eps)[0]
        if len(nb) == 0:
            continue                      # abstain
        covered += 1
        members = np.zeros(len(ys), bool)
        for c in np.unique(lab[nb]):
            members |= lab == c
        vals, cnt = np.unique(ys[members], return_counts=True)
        pred = vals[np.argmax(cnt)]
        if pred == y[i]:
            correct_cov += 1
            correct_all += 1
    nclust = len(np.unique(cluster_labels(D, eps)))
    return (correct_cov / covered if covered else float("nan"),
            correct_all / n,
            covered / n, nclust)


def main():
    ds = C.load_all()
    d = ds.subset(ds.real)
    d = d.subset(d.unique_mask())
    n = len(d)
    print("ceiling population: n=%d distinct artifacts" % n)

    for target, y in (("class", d.cls), ("archetype", d.arch)):
        Z = C.standardize(d.X)
        D = C.pairwise_dist(Z)
        iu = np.triu_indices(n, 1)
        scale = float(np.median(D[iu]))
        # resolution as a fraction of the median pairwise distance: eps=0 is
        # degenerate (it clusters exact duplicate signatures and drives the
        # in-sample bound to 1), so sweep relative resolutions instead.
        fr = [0.02, 0.05, 0.08, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35,
              0.40, 0.50, 0.60, 0.70, 0.80, 1.00, 1.50]
        eps_grid = np.array([f * scale for f in fr])
        K = len(set(y))
        maj = max(np.bincount(np.unique(y, return_inverse=True)[1])) / n
        print("\n%s: K=%d, majority baseline %.3f" % (target, K, maj))

        rows = []
        best = (-1, None)
        for eps in eps_grid:
            ci, nc = ceiling_in_sample(D, y, eps)
            clo, call, cov, _ = ceiling_loo(D, y, eps)
            rows.append(["%.2f" % eps, nc, "%.2f" % cov, "%.3f" % ci,
                         "%.3f" % clo if clo == clo else "-", "%.3f" % call])
            if ci > best[0]:
                best = (ci, eps)
        C.print_table("D1. identifiability ceiling, %s (n=%d)" % (target, n),
                      ["eps", "clusters", "coverage", "in-sample", "LOO(covered)", "LOO(all)"],
                      rows, aligns=["r"] * 6)
        C.save_table("d_ceiling_%s" % target,
                     ["eps", "clusters", "coverage", "in_sample", "loo_covered", "loo_all"], rows)
        print("best in-sample ceiling %.3f at eps=%.2f (chance %.3f)"
              % (best[0], best[1], maj))
        loo_vals = [float(r[5]) for r in rows]
        print("best LOO(all) ceiling %.3f;  median LOO(all) %.3f"
              % (max(loo_vals), float(np.median(loo_vals))))

    print("\nnote: eps is a Euclidean distance in z-scored 12-D descriptor space.")


if __name__ == "__main__":
    main()
