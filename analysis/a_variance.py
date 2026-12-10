"""Analysis (a): variance decomposition of the 12 descriptors.

For every descriptor of the impact signature we estimate the share of
variance explained by the syntactic class (eta^2) and by the dataflow
archetype (eta^2), with

  * a permutation test for each eta^2 (labels exchangeable under H0),
  * unbiased omega^2, and
  * partial eta^2 from the two-way model, which matters because class is
    only partially crossed with archetype (some classes never appear in
    some archetypes).

Primary table: observable mutants only (unobservable rows are all-zero
signatures with PSNR pinned at 100 and would fabricate archetype structure).
The all-rows table is printed for reference only.
"""
import numpy as np

import common as C

N_PERM = 10000


def decompose(ds, label):
    rows = []
    for d in C.DESCRIPTORS:
        j = C.DESCRIPTORS.index(d)
        y = ds.X[:, j]
        if np.nanstd(y) < 1e-12:
            rows.append([C.DESC_LABEL[d], d] + [float("nan")] * 8)
            continue
        e_cls = C.eta2(y, ds.cls)
        e_arch = C.eta2(y, ds.arch)
        o_cls, o_arch = C.omega2(y, ds.cls), C.omega2(y, ds.arch)
        _, p_cls = C._perm_eta2(y, ds.cls, n_perm=N_PERM, seed=11)
        _, p_arch = C._perm_eta2(y, ds.arch, n_perm=N_PERM, seed=12)
        pe_cls, pe_arch = C.partial_eta2(y, ds.cls, ds.arch)
        rows.append([C.DESC_LABEL[d], d, e_cls, e_arch, o_cls, o_arch,
                     p_cls, p_arch, pe_cls, pe_arch])
    return rows


HEADER = ["descriptor", "key", "eta2(cls)", "eta2(arch)", "omega2(cls)",
          "omega2(arch)", "p(cls)", "p(arch)", "partial(cls)", "partial(arch)"]
ALIGN = ["l", "l"] + ["r"] * 8


def starred(p):
    if p != p:
        return "n/a"
    return "**" if p < 0.05 / 24 else ("*" if p < 0.05 else "")


def show(rows, title, n, k_cls, k_arch):
    out = []
    for r in rows:
        (lab, key, e_cls, e_arch, o_cls, o_arch, p_cls, p_arch,
         pe_cls, pe_arch) = r
        dom = ""
        if e_cls == e_cls and e_arch == e_arch:
            dom = "class" if e_cls > e_arch else "archetype"
        out.append([lab, key,
                    "%.3f%s" % (e_cls, starred(p_cls)),
                    "%.3f%s" % (e_arch, starred(p_arch)),
                    "%.3f" % o_cls, "%.3f" % o_arch,
                    "%.4f" % p_cls if p_cls == p_cls else "n/a",
                    "%.4f" % p_arch if p_arch == p_arch else "n/a",
                    "%.3f" % pe_cls, "%.3f" % pe_arch, dom])
    C.print_table("%s   (n=%d, %d classes, %d archetypes)" % (title, n, k_cls, k_arch),
                  HEADER + ["dominant"], out,
                  aligns=ALIGN + ["l"])
    return out


def main():
    ds = C.load_all(verbose=True)
    print("\nclass x archetype counts (real artifacts only):")
    obs = ds.subset(ds.real)
    classes = sorted(set(obs.cls))
    arches = ["A", "B", "C", "D"]
    hdr = ["class"] + arches + ["total"]
    rows = []
    for c in classes:
        counts = [int(((obs.cls == c) & (obs.arch == a)).sum()) for a in arches]
        rows.append([c] + counts + [sum(counts)])
    rows.append(["total"] + [int((obs.arch == a).sum()) for a in arches] + [len(obs)])
    C.print_table("real artifacts per cell (frac>0 = at least one pixel differs)", hdr, rows,
                  aligns=["l"] + ["r"] * 5)

    rows_obs = decompose(obs, "observable")
    out1 = show(rows_obs, "A1. variance decomposition, all archetypes, real artifacts only",
                len(obs), len(classes), 4)
    C.save_table("a_variance_observable", HEADER + ["dominant"], out1)

    bc = obs.subset((obs.arch == "B") | (obs.arch == "C"))
    rows_bc = decompose(bc, "B/C")
    out2 = show(rows_bc, "A2. variance decomposition, controlled B/C subset, observable",
                len(bc), len(set(bc.cls)), 2)
    C.save_table("a_variance_bc", HEADER + ["dominant"], out2)

    allrows = ds
    rows_all = decompose(allrows, "all")
    out3 = show(rows_all, "A3. reference only: all rows incl. unobservable (contaminated)",
                len(allrows), len(set(allrows.cls)), 4)
    C.save_table("a_variance_allrows", HEADER + ["dominant"], out3)

    # short verdicts
    def verdict(rows, tag):
        c_win = [r[0] for r in rows if r[2] == r[2] and r[3] == r[3] and r[2] > r[3]]
        a_win = [r[0] for r in rows if r[2] == r[2] and r[3] == r[3] and r[3] >= r[2]]
        print("\n%s: class-dominant descriptors (%d): %s" % (tag, len(c_win), ", ".join(c_win)))
        print("%s: archetype-dominant descriptors (%d): %s" % (tag, len(a_win), ", ".join(a_win)))
        mc = np.nanmean([[r[2] for r in rows]])
        ma = np.nanmean([[r[3] for r in rows]])
        print("%s: mean eta2 class %.3f | mean eta2 archetype %.3f" % (tag, mc, ma))

    verdict(rows_obs, "all observable")
    verdict(rows_bc, "B/C controlled")

    print("\nsignificance: ** Bonferroni p<0.0021 (24 tests), * p<0.05")


if __name__ == "__main__":
    main()
