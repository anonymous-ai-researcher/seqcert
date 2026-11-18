"""Fig. 4: certificates (RQ3 audit, RQ5 checking and size).  python fig_cert.py <results/full> <out.pdf>"""
import sys

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.path import Path

import figdata as F
from figstyle import *

setup()
D = F.Data(sys.argv[1])
out = sys.argv[2]
C = D.certs()
A = D.audit()

W, HT = COL2, 1.88
fig = plt.figure(figsize=(W, HT))
B, PH = 0.40, 1.12
STRIP = 0.26                      # "no SEC verdict" strip above panel a


def binned_median(x, y, nb=9):
    lx = np.log10(x)
    edges = np.linspace(lx.min(), lx.max() + 1e-9, nb + 1)
    cx, cy = [], []
    for a, b in zip(edges[:-1], edges[1:]):
        m = (lx >= a) & (lx < b)
        if m.sum() >= 8:
            cx.append(10 ** np.median(lx[m]))
            cy.append(np.median(y[m]))
    return np.array(cx), np.array(cy)


# ------------------------------------------------------------------ a: checking time vs size
G = GRID3
AX, AW = G['x1'], G['w1']
ax = axes_in(fig, AX, B, AW, PH - STRIP)
axs = axes_in(fig, AX, B + PH - STRIP, AW, STRIP)
dec = C[~C.undecided]
und = C[C.undecided]
XL = (8, 3e5)
ax.scatter(dec["size"], dec.sec_best, s=5, facecolor=BASE_MID, edgecolor="none", alpha=0.55, zorder=2,
           label="fastest SEC verdict")
ax.scatter(C["size"], C.cert_check_time, s=5, facecolor=OURS_MID, edgecolor="none", alpha=0.55, zorder=3,
           label="certificate check")
for x_, y_, c in ((dec["size"].values, dec.sec_best.values, BASE),
                  (C["size"].values, C.cert_check_time.values, OURS)):
    bx, by = binned_median(x_, y_)
    ax.plot(bx, by, color="white", lw=3.2, zorder=4, solid_capstyle="round")
    ax.plot(bx, by, color=c, lw=1.6, zorder=5, solid_capstyle="round")
# undecided outputs: cross in the strip, ring on the certificate time, vertical link
ux = und["size"].values   # exact input size (no jitter)
ax.scatter(ux, und.cert_check_time, s=16, facecolor="white", edgecolor=OURS, linewidths=0.9, zorder=6)
axs.scatter(ux, np.full(len(ux), 0.5), s=13, marker="x", color=BASE, linewidths=0.9, zorder=3)
for xx, yy in zip(ux, und.cert_check_time):
    ax.plot([xx, xx], [yy * 1.25, 2e4], color=OURS, lw=0.4, alpha=0.35, zorder=1)
    axs.plot([xx, xx], [0, 0.32], color=OURS, lw=0.4, alpha=0.35, zorder=1)
ax.set_xscale("log")
ax.set_yscale("log")
axs.set_xscale("log")
for a_ in (ax, axs):
    a_.set_xlim(*XL)
ax.set_ylim(0.0018, 2e4)
ax.set_yticks([0.01, 0.1, 1, 10, 100, 1000, 10000])
ax.set_yticklabels(["0.01", "0.1", "1", "10", "100", "10³", "10⁴"])
ax.set_xticks([10, 100, 1000, 10000, 100000])
ax.set_xticklabels(["10", "100", "10³", "10⁴", "10⁵"])
clean(ax, "y")
ax.minorticks_off()
axs.set_ylim(0, 1)
axs.set_xticks([])
axs.set_yticks([])
axs.tick_params(which="both", length=0)
for s_ in axs.spines.values():
    s_.set_visible(False)
bg = axs.add_patch(Rectangle((XL[0], 0), XL[1] - XL[0], 1, facecolor=BASE_PALE, edgecolor="none", zorder=0))
bg.set_gid("bg")
axs.text(9.5, 0.5, f"{len(und)} results: no SEC\nverdict within 600 s", ha="left", va="center",
         fontsize=FS["small"], color=INK, fontweight="semibold", linespacing=1.05)
ax.set_xlabel("input size (registers + AND gates)", labelpad=2)
ax.set_ylabel("time (s)", labelpad=2)
# same label position as the panel above / below (a and d share the left edge)
ax.yaxis.set_label_coords((12.7 / 72 - AX) / AW, 0.5)
for (lx, ly, lab, c, va) in ((11, 20, "certificate\ncheck", OURS, "center"),
                             (11, 0.0068, "fastest SEC verdict", BASE, "center")):
    ax.plot([lx, lx * 1.55], [ly, ly], color=c, lw=1.6, solid_capstyle="round", zorder=5)
    ax.annotate(lab, (lx * 1.55, ly), xytext=(3, 0), textcoords="offset points", ha="left", va=va,
                fontsize=FS["small"], color=INK, linespacing=1.05)
panel(axs, "d", f"Certificate checking vs. SEC ({len(C)} results)", x_in=AX - G["tdx1"], dy=0.07)

# ------------------------------------------------------------------ b: certificate size vs size
BX, BW = G['x2'], G['w2']
bx_ = axes_in(fig, BX, B, BW, PH)
bx_.scatter(C["size"], C.cert_bytes / 1e6, s=5, facecolor=OURS_MID, edgecolor="none", alpha=0.55, zorder=2)
mx, my = binned_median(C["size"].values, C.cert_bytes.values / 1e6)
bx_.plot(mx, my, color="white", lw=3.2, zorder=4)
bx_.plot(mx, my, color=OURS, lw=1.6, zorder=5)
sl = np.polyfit(np.log10(C["size"]), np.log10(C.cert_bytes), 1)[0]
bx_.set_xscale("log")
bx_.set_yscale("log")
bx_.set_xlim(*XL)
bx_.set_ylim(1e-3, 400)
bx_.set_xticks([10, 1000, 100000])
bx_.set_xticklabels(["10", "10³", "10⁵"])
bx_.set_yticks([0.001, 0.01, 0.1, 1, 10, 100])
bx_.set_yticklabels(["0.001", "0.01", "0.1", "1", "10", "100"])
bx_.minorticks_off()
clean(bx_, "y")
bx_.set_xlabel("input size", labelpad=2)
bx_.set_ylabel("certificate (MB)", labelpad=2)
bx_.text(2.6e5, 1.3e-3, "ablation\nwithout\nsaturation", ha="right", va="bottom", fontsize=FS["small"],
         color=INK2, linespacing=1.05)
bx_.text(11, 330, f"median {np.median(C.cert_bytes) / 1e6:.1f} MB\nlog-log slope {sl:.2f}",
         ha="left", va="top", fontsize=FS["small"], color=INK, linespacing=1.1)
panel(bx_, "e", "Certificate size", x_in=BX - G["tdx"], dy=0.07)

# ------------------------------------------------------------------ c: reset-agnostic rules
CX = G['x3'] - G['tdx']
CW = W - CX - 0.02
cx = axes_in(fig, CX, B, CW, PH)
cx.set_xlim(0, 1)
cx.axis("off")
a = A["a"]
left = [("NEQ", "inequivalent", BASE), ("UND", "undecided", SLATE), ("EQ", "equivalent", OURS)]
right = [("REJECT", "rejected"), ("ACCEPT", "accepted")]
N = len(a)
GAPU = 4.0
tot = N + GAPU * (len(left) - 1)
cx.set_ylim(tot + 12.5, -24.0)
XLN, XRN, NW = 0.44, 0.64, 0.035
yl, y = {}, 0.0
for k, lab, c in left:
    n = int((a.out == k).sum())
    yl[k] = [y, y + n]
    cx.add_patch(Rectangle((XLN - NW, y), NW, n, facecolor=c, edgecolor="none", zorder=3))
    cx.text(XLN - NW - 0.03, y + n / 2, f"{lab}  {n}", ha="right", va="center", fontsize=FS["small"],
            color=INK, fontweight="semibold")
    y += n + GAPU
GAPR = tot - N
yr, y = {}, 0.0
for k, lab in right:
    n = int((a.cert_verdict == k).sum())
    yr[k] = [y, y + n]
    cx.add_patch(Rectangle((XRN, y), NW, n, facecolor=INK2, edgecolor="none", zorder=3))
    cx.text(XRN + NW + 0.03, y + n / 2, f"{lab}  {n}", ha="left", va="center", fontsize=FS["small"],
            color=INK, fontweight="semibold")
    y += n + GAPR
light = {"NEQ": BASE_LIGHT, "UND": SLATE_LIGHT, "EQ": OURS_LIGHT}
ol = {k: v[0] for k, v in yl.items()}
orr = {k: v[0] for k, v in yr.items()}
for kr, _ in right:
    for kl, _, _ in left:
        n = int(((a.out == kl) & (a.cert_verdict == kr)).sum())
        if not n:
            continue
        y0, y1 = ol[kl], orr[kr]
        x0, x1 = XLN, XRN
        xm = (x0 + x1) / 2
        verts = [(x0, y0), (xm, y0), (xm, y1), (x1, y1), (x1, y1 + n), (xm, y1 + n), (xm, y0 + n),
                 (x0, y0 + n), (x0, y0)]
        codes = [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4, Path.LINETO, Path.CURVE4,
                 Path.CURVE4, Path.CURVE4, Path.CLOSEPOLY]
        cx.add_patch(PathPatch(Path(verts, codes), facecolor=light[kl], edgecolor="white", lw=0.6,
                               zorder=2))
        ol[kl] += n
        orr[kr] += n
cx.text(XLN - NW / 2, -2.2, "extracted circuit", ha="right", va="bottom", fontsize=FS["small"], color=INK2)
cx.text(XRN + NW / 2, -2.2, "checker", ha="left", va="bottom", fontsize=FS["small"], color=INK2)
cx.text(0.5, tot + 12.0, f"(reset-aware rules: {A['aware_unsound']} of {A['aware_n']})", ha="center",
        va="bottom", fontsize=FS["small"], color=INK2)
panel(cx, "f", "Reset-agnostic rules", x_in=CX + 0.0, dy=0.07)
fig.text((CX + 0.17) / W, (B + PH + 0.0) / HT, f"e-graphs with false merges: {A['unsound']} of {A['n']}",
         ha="left", va="top", fontsize=FS["small"], color=INK2)

issues = check(fig, pad_pt=0.3)
fig.savefig(out)
fig.savefig(out.replace(".pdf", ".png"), dpi=300)
