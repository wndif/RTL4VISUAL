"""Impact signature and quality metrics for a (gold, mutant) frame pair."""
import numpy as np

EPS = 1e-9


def load(p):
    with open(p, "rb") as f:
        m = f.readline().strip()
        w, h = map(int, f.readline().split())
        mx = int(f.readline())
        d = f.read()
    if m == b"P6":
        a = np.frombuffer(d, np.uint8).reshape(h, w, 3).astype(np.float64)
    else:
        a = np.frombuffer(d, np.uint8).reshape(h, w).astype(np.float64)[:, :, None]
    return a


def to3(a):
    return np.repeat(a, 3, axis=2) if a.shape[2] == 1 else a


def luma(a):
    if a.shape[2] == 1:
        return a[:, :, 0]
    return 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]


def psnr(g, m):
    mse = float(np.mean((g - m) ** 2))
    return 100.0 if mse <= EPS else 10.0 * np.log10(255.0 ** 2 / mse)


def ssim_map(x, y):
    x = luma(x); y = luma(y)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    k = np.ones((8, 8)) / 64.0
    from numpy.lib.stride_tricks import sliding_window_view
    wx = sliding_window_view(x, (8, 8)) * k
    wy = sliding_window_view(y, (8, 8)) * k
    mx, my = wx.sum(axis=(2, 3)), wy.sum(axis=(2, 3))
    # wx/wy are window means (kernel normalised by 1/64), so the window's
    # second moment is 64x the sum of squares of wx/wy. The 64.0 factors
    # recover E[x^2] - E[x]^2; without them the variance is negative for any
    # non-flat patch, gets clipped to zero, and SSIM collapses to -1 even for
    # identical frames.
    vx = np.maximum((wx ** 2).sum(axis=(2, 3)) * 64.0 - mx ** 2, 0.0)
    vy = np.maximum((wy ** 2).sum(axis=(2, 3)) * 64.0 - my ** 2, 0.0)
    cxy = (wx * wy).sum(axis=(2, 3)) * 64.0 - mx * my
    s = ((2 * mx * my + c1) * (2 * cxy + c2)) / ((mx ** 2 + my ** 2 + c1) * (vx + vy + c2))
    return np.clip(s, -1.0, 1.0)


def sobel(a):
    x = luma(a)
    gx = np.zeros_like(x); gy = np.zeros_like(x)
    gx[:, 1:-1] = x[:, 2:] - x[:, :-2]
    gy[1:-1, :] = x[2:, :] - x[:-2, :]
    return np.sqrt(gx ** 2 + gy ** 2)


def blockiness(a):
    x = luma(a)
    dh = np.abs(np.diff(x, axis=1))
    dv = np.abs(np.diff(x, axis=0))
    hb = dh[:, 7::8].mean() if dh.shape[1] > 8 else 0.0
    vb = dv[7::8, :].mean() if dv.shape[0] > 8 else 0.0
    hall = dh.mean() + EPS
    vall = dv.mean() + EPS
    return float((hb / hall + vb / vall) / 2.0)


def edge_corr(g, m):
    ge, me = sobel(g).ravel(), sobel(m).ravel()
    if ge.std() < 1e-6 or me.std() < 1e-6:
        return 0.0
    return float(np.corrcoef(ge, me)[0, 1])


def signature(gold_path, mut_path):
    g = load(gold_path); m = load(mut_path)
    if g.shape != m.shape:
        return None
    g3, m3 = to3(g), to3(m)
    d = np.abs(m3 - g3)
    dm = d.max(axis=2)
    changed = dm > 0
    H, W = dm.shape
    frac = float(changed.mean())
    ys, xs = np.nonzero(changed)
    if ys.size:
        bbox = float((ys.max() - ys.min() + 1) * (xs.max() - xs.min() + 1)) / (H * W)
        spread = float(np.sqrt(ys.var() + xs.var()) / np.sqrt(H * H + W * W))
    else:
        bbox = 0.0; spread = 0.0
    worst = float(np.percentile(dm, 99)) if ys.size else 0.0
    mean_abs = float(dm.mean())
    cd = [float(d[:, :, c].mean()) for c in range(3)]
    rows = dm.sum(axis=1); cols = dm.sum(axis=0)
    rowdom = float(rows.max() / (rows.sum() + EPS)) if rows.sum() > 0 else 0.0
    coldom = float(cols.max() / (cols.sum() + EPS)) if cols.sum() > 0 else 0.0
    sm = ssim_map(g3, m3)
    return {
        "frac": frac, "bbox": bbox, "spread": spread, "worst": worst, "mean_abs": mean_abs,
        "blockiness": blockiness(m3), "ring": float(np.mean(sobel(m3)) / (np.mean(sobel(g3)) + EPS)),
        "cdr": cd[0], "cdg": cd[1], "cdb": cd[2], "rowdom": rowdom, "coldom": coldom,
        "psnr": psnr(g3, m3), "ssim": float(sm.mean()), "ssim_worst": float(sm.min()),
        "edge": edge_corr(g3, m3),
    }
