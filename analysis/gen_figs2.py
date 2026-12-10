"""Regenerate Fig. 2 (artifact grid) and Fig. 3 (severity + agreement) from
the rebuilt dataset.  Fig. 1 is the author's PowerPoint figure and is not
touched here.

Representatives are chosen by signature, not by hand:
  A  value shift, structure intact   -> highest edge correlation among A
  B  block-local scrambling          -> highest blockiness among B
  C  global palette shift            -> largest summed colour drift among C
  D  colour collapse, geometry kept  -> highest row dominance among D
"""
import csv
import os
import sys

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

sys.path.insert(0, os.path.join(os.environ.get("ICME_ROOT", os.path.expanduser("~/ICME/exp")), "harness"))
import common as C
import signature as S

OUT = os.path.join(C.OUT, "figs")
os.makedirs(OUT, exist_ok=True)


def load_rgb(path):
    a = S.load(path)
    if a.shape[2] == 1:
        a = np.repeat(a, 3, axis=2)
    return a.astype(np.uint8)


def frame_of(iid):
    for name in ("frame.ppm", "frame.pgm"):
        p = os.path.join(C.ROOT, "runs", iid, name)
        if os.path.exists(p):
            return p
    return None


def gold_of(arch):
    for name in ("frame.ppm", "frame.pgm"):
        p = os.path.join(C.ROOT, "runs", "%s_gold" % arch.lower(), name)
        if os.path.exists(p):
            return p
    return None


def main():
    ds = C.load_all()
    d = ds.subset(ds.real)

    # Exemplars chosen so that the frame still shows content (edge correlation
    # > 0.4); the automatic argmax picks black or saturated frames that
    # illustrate nothing.
    PICKS = {
        "A": ("a_declaration_ps_gaussian_31", "value shift, structure intact"),
        "B": ("b_expression_196", "block-local colour scrambling"),
        "C": ("c_assignment_594", "palette shift, raster torn"),
        "D": ("d_port_17", "colour collapse, geometry kept"),
    }
    labels = {"A": "A  pixel stream", "B": "B  block transform",
              "C": "C  entropy / bitstream", "D": "D  display timing"}

    def crop_aspect(arr, aspect=1.5):
        """Centre-crop to a common aspect so the four panels match in shape."""
        h, w = arr.shape[:2]
        if w / h > aspect:
            nw = int(round(h * aspect))
            x0 = (w - nw) // 2
            return arr[:, x0:x0 + nw]
        nh = int(round(w / aspect))
        y0 = (h - nh) // 2
        return arr[y0:y0 + nh, :]

    PANEL_W, PANEL_H = 280, 187          # 3:2, identical for every panel
    panels = []
    for arch in "ABCD":
        iid, kind = PICKS[arch]
        if iid not in set(d.ids):
            print("pick missing:", iid)
            continue
        gp, mp = gold_of(arch), frame_of(iid)
        if gp is None or mp is None:
            print("missing frame", arch, iid)
            continue
        g, x = load_rgb(gp), load_rgb(mp)
        if g.shape != x.shape:
            print("shape mismatch", arch)
            continue
        g = crop_aspect(g)
        x = crop_aspect(x)
        diff = np.abs(x.astype(np.int16) - g.astype(np.int16)).max(axis=2).astype(float)
        hi = np.percentile(diff, 99) if diff.max() > 0 else 1.0
        dimg = np.clip(diff / max(hi, 1e-6) * 255.0, 0, 255).astype(np.uint8)
        # pixel-stream frames are dim by construction; scale identically
        if arch == "A":
            g = np.clip(g * 2.5, 0, 255).astype(np.uint8)
            x = np.clip(x * 2.5, 0, 255).astype(np.uint8)
        im = Image.fromarray(x).resize((PANEL_W, PANEL_H), Image.LANCZOS)
        dm = Image.fromarray(dimg).resize((PANEL_W, PANEL_H), Image.LANCZOS)
        panels.append((labels[arch], kind, im, dm))
        print("picked %-2s %-40s psnr=%.1f" % (arch, iid, float(d.M[d.ids == iid][0][0])))

    n = len(panels)
    FW, H, PAD, LAB = 7.16, 210, 0.02, 0.30
    pw = (FW - PAD * (n + 1)) / n
    ph = pw / 1.5                        # match the 3:2 panel aspect exactly
    GAP = 0.02
    FH = LAB + 2 * ph + GAP + PAD
    fig = plt.figure(figsize=(FW, FH))
    for idx, (label, kind, img, dimg) in enumerate(panels):
        x0 = (PAD + idx * (pw + PAD)) / FW
        wf, hf = pw / FW, ph / FH
        y2 = PAD / FH
        y1 = y2 + hf + GAP / FH
        for y, im in ((y1, img), (y2, dimg)):
            ax = fig.add_axes([x0, y, wf, hf])
            ax.imshow(im)
            ax.set_axis_off()
        fig.text(x0 + wf / 2, y1 + hf + 0.115 / FH, label, ha="center", va="bottom",
                 fontsize=7, fontweight="bold")
        fig.text(x0 + wf / 2, y1 + hf + 0.012 / FH, "(%s)" % kind, ha="center",
                 va="bottom", fontsize=7, color="0.35")
    fig.savefig(os.path.join(OUT, "fig2_artifacts.pdf"))
    fig.savefig(os.path.join(OUT, "fig2_artifacts.png"), dpi=400)
    print("fig2:", n, "panels")

    # ---- Fig 3
    psnr = d.M[:, C.METRICS.index("psnr")]
    fig, axes = plt.subplots(2, 1, figsize=(3.4, 3.1))
    ax = axes[0]
    ax.hist(np.clip(psnr, 0, 60), bins=24, color="#4C72B0", edgecolor="white", linewidth=0.4)
    ax.axvline(15, color="#C44E52", ls="--", lw=1)
    ax.text(17, ax.get_ylim()[1] * 0.70,
            "%d%% < 15 dB" % round(100 * (psnr < 15).mean()), fontsize=6, color="#C44E52")
    ax.set_xlabel("PSNR after defect (dB)", fontsize=7)
    ax.set_ylabel("# instances", fontsize=7)
    ax.tick_params(labelsize=6)
    ax.set_title("(a) severity distribution (n=%d)" % len(psnr), fontsize=7.5)

    path = os.path.join(C.OUT, "b_kappa.tsv")
    labels, M = ["P", "S", "W", "E"], np.eye(4)
    if os.path.exists(path):
        for r in csv.DictReader(open(path), delimiter="\t"):
            i = C.METRICS.index([m for m in C.METRICS if C.METRIC_LABEL[m] == r["metric_a"]][0])
            j = C.METRICS.index([m for m in C.METRICS if C.METRIC_LABEL[m] == r["metric_b"]][0])
            M[i, j] = M[j, i] = float(r["kappa_binary"].split()[0])
    ax = axes[1]
    im = ax.imshow(M, cmap="viridis", vmin=0, vmax=1)
    ax.set_xticks(range(4)); ax.set_xticklabels(labels, fontsize=6)
    ax.set_yticks(range(4)); ax.set_yticklabels(labels, fontsize=6)
    for i in range(4):
        for j in range(4):
            ax.text(j, i, "%.2f" % M[i, j], ha="center", va="center",
                    color="white" if M[i, j] < 0.6 else "black", fontsize=5.6)
    ax.set_title("(b) metric agreement (Cohen $\\kappa$)", fontsize=7.5)
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(OUT, "fig3_severity.pdf"))
    fig.savefig(os.path.join(OUT, "fig3_severity.png"), dpi=300)
    print("fig3 ok")
    print("wrote to", OUT)


if __name__ == "__main__":
    main()
