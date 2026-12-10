"""Analysis (c): localisation with k-NN (k=5) on the impact signature.

Protocols
  * leave-one-out (LOO) over all real artifacts,
  * leave-one-design-out (LODO): train on three designs, test on the fourth,
  * the controlled B-vs-C setting (same decoder, same stimulus).

Every fold standardises the 12 descriptors with the training statistics only.
Chance is reported both as uniform 1/K and as the majority-class rate of the
test fold, because with 9 classes the two differ a lot.
"""
import numpy as np

import common as C

K = 5
DESIGNS = ["A", "B", "C", "D"]


def dist(A, B):
    A = np.asarray(A, float)
    B = np.asarray(B, float)
    d = (A ** 2).sum(1)[:, None] + (B ** 2).sum(1)[None, :] - 2 * A @ B.T
    np.maximum(d, 0, out=d)
    return np.sqrt(d)


def fit_predict(Xtr, ytr, Xte, k=K):
    mu, sd = Xtr.mean(0), Xtr.std(0)
    sd[sd < 1e-9] = 1.0
    A = (Xtr - mu) / sd
    B = (Xte - mu) / sd
    D = dist(B, A)
    ytr = np.asarray(ytr)
    top1, top3 = [], []
    for i in range(len(B)):
        order = np.argsort(D[i], kind="mergesort")[:k]
        labs = ytr[order]
        dists = D[i][order]
        counts, first = {}, {}
        for r, (lab, di) in enumerate(zip(labs, dists)):
            counts[lab] = counts.get(lab, 0) + 1
            first.setdefault(lab, (di, r))
        ranked = sorted(counts.items(), key=lambda kv: (-kv[1], first[kv[0]]))
        top1.append(ranked[0][0])
        top3.append([l for l, _ in ranked[:3]])
    return np.array(top1), top3


def macro_f1(y_true, y_pred):
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    labels = set(y_true) | set(y_pred)
    scores = []
    for lab in labels:
        tp = float(((y_true == lab) & (y_pred == lab)).sum())
        fp = float(((y_true != lab) & (y_pred == lab)).sum())
        fn = float(((y_true == lab) & (y_pred != lab)).sum())
        denom = 2 * tp + fp + fn
        if denom > 0:
            scores.append(2 * tp / denom)
    return float(np.mean(scores)) if scores else float("nan")


def topk_acc(top3, y_true):
    y_true = np.asarray(y_true)
    hit = np.array([t in list(p) for t, p in zip(y_true, top3)])
    return float(hit.mean())


def eval_loo(X, y):
    y = np.asarray(y)
    pred = np.empty(len(y), dtype=object)
    top3 = [None] * len(y)
    for i in range(len(y)):
        tr = np.array([j for j in range(len(y)) if j != i])
        p1, p3 = fit_predict(X[tr], y[tr], X[[i]])
        pred[i] = p1[0]
        top3[i] = p3[0]
    return float((pred == y).mean()), topk_acc(top3, y), macro_f1(y, pred), top3


def main():
    ds = C.load_all(verbose=True)
    d = ds.subset(ds.real)
    d = d.subset(d.unique_mask())
    X, y_arch, y_cls = d.X, d.arch, d.cls
    n = len(d)
    print("\nlocalisation population: n=%d real artifacts" % n)

    tasks = []
    # 1. archetype, 4-way
    acc, acc3, f1, _ = eval_loo(X, y_arch)
    tasks.append(["archetype (4-way)", 4, n, acc, acc3, f1, 0.25])
    # 2. controlled B vs C
    m = (d.arch == "B") | (d.arch == "C")
    sub = d.subset(m)
    acc, acc3, f1, _ = eval_loo(sub.X, sub.arch)
    tasks.append(["archetype B vs C", 2, m.sum(), acc, acc3, f1, 0.5])
    # 3. class, all
    acc, acc3, f1, _ = eval_loo(X, y_cls)
    tasks.append(["class (all, 9-way)", 9, n, acc, acc3, f1, 1.0 / 9])
    # 4. class within B/C
    acc, acc3, f1, _ = eval_loo(sub.X, sub.cls)
    tasks.append(["class within B/C", len(set(sub.cls)), m.sum(), acc, acc3, f1,
                  1.0 / len(set(sub.cls))])
    # 5. class within A only, D only (single-design, cleaner)
    for a in ("A", "D"):
        s = d.subset(d.arch == a)
        acc, acc3, f1, _ = eval_loo(s.X, s.cls)
        tasks.append(["class within %s" % a, len(set(s.cls)), len(s), acc, acc3, f1,
                      1.0 / len(set(s.cls))])

    rows = []
    for name, k, nn, acc, acc3, f1, ch in tasks:
        rows.append([name, k, nn, "%.3f" % ch, "%.3f" % acc, "%.3f" % acc3, "%.3f" % f1])
    C.print_table("C1. k-NN localisation, k=5, leave-one-out (descriptors z-scored per fold)",
                  ["task", "K", "n", "chance", "top-1", "top-3", "macro-F1"], rows,
                  aligns=["l", "r", "r", "r", "r", "r", "r"])
    C.save_table("c_knn_loo", ["task", "K", "n", "chance", "top1", "top3", "macro_f1"], rows)

    # LODO on class
    print()
    rows = []
    for a in DESIGNS:
        te = d.arch == a
        tr = ~te
        if te.sum() == 0:
            continue
        p1, p3 = fit_predict(X[tr], y_cls[tr], X[te])
        acc = float((p1 == y_cls[te]).mean())
        rows.append([a, int(te.sum()), len(set(y_cls[te])),
                     "%.3f" % (1.0 / len(set(y_cls[tr]))), "%.3f" % acc,
                     "%.3f" % topk_acc(p3, y_cls[te]),
                     "%.3f" % macro_f1(y_cls[te], p1)])
    C.print_table("C2. leave-one-design-out, defect class (train on 3 designs, test on the 4th)",
                  ["held out", "n test", "K test", "chance", "top-1", "top-3", "macro-F1"],
                  rows, aligns=["l", "r", "r", "r", "r", "r", "r"])
    C.save_table("c_knn_lodo", ["held_out", "n_test", "K_test", "chance", "top1", "top3", "macro_f1"], rows)

    # per-class recall in the pooled LOO run (for the RQ4 narrative)
    _, _, _, top3 = eval_loo(X, y_cls)
    pred = np.array([t[0] for t in top3])
    rows = []
    for c in sorted(set(y_cls)):
        m = y_cls == c
        rows.append([c, int(m.sum()), "%.2f" % float((pred[m] == c).mean())])
    C.print_table("C3. per-class recall, pooled LOO",
                  ["class", "n", "recall"], rows, aligns=["l", "r", "r"])
    C.save_table("c_knn_recall", ["class", "n", "recall"], rows)

    print("\nnote: with n=%d and 9 classes, per-class recall rests on very few"
          " instances; read it as a trend, not an estimate." % n)


if __name__ == "__main__":
    main()
