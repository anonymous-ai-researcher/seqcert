"""Fig. 5: quality of results (RQ4).  python fig_qor.py <results/full> <out.pdf>"""
import sys

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle, FancyArrowPatch

import figdata as F
from figstyle import *

setup()
D = F.Data(sys.argv[1])
out = sys.argv[2]

W, HT = COL2, 1.68
fig = plt.figure(figsize=(W, HT))
B, PH = 0.40, 1.00

# ------------------------------------------------------------------ a: per-instance area vs ABC ceiling
r = D.qor_vs_ceiling()
q = D.qor
seqf = ["scorr", "scorr_dretime", "vss_like", "mindelay_ret", "iter3"]
v = q[q.flow.isin(seqf) & q.verify.eq("EQ")].groupby(["circuit", "init"]).size()
r["seqv"] = [(c, i) in v.index for c, i in zip(r.circuit, r.init)]
r["pct"] = (r.ratio - 1) * 100
r = r.sort_values("pct").reset_index(drop=True)
main = r[r.seqv]
gm_main = F.gm(main.ratio) * 100
n_below = int((main.pct < -1e-9).sum())

G = GRID3
AX, AW = G['x1'], G['w1']
ax = axes_in(fig, AX, B, AW, PH)
YLO, YHI = -14, 11
side = r[~r.seqv].reset_index(drop=True)
GAPX = 3.0
xpos = list(range(len(side))) + [len(side) + GAPX + k for k in range(len(main))]
rows = list(side.itertuples()) + list(main.reset_index(drop=True).itertuples())
for x0, row in zip(xpos, rows):
    p = row.pct
    if not row.seqv:
        c = SLATE
    else:
        c = OURS if p < -1e-9 else (SLATE_MID if abs(p) < 1e-9 else BASE_MID)
    rect = Rectangle((x0 + 0.1, 0), 0.8, max(p, YLO + 0.3), facecolor=c, edgecolor="none",
                     lw=0, zorder=2)
    ax.add_patch(rect)
    if p < YLO:   # clipped bar: white break mark
        for yy in (YLO + 1.2, YLO + 2.0):
            ax.plot([x0 - 0.25, x0 + 1.25], [yy, yy + 0.5], color="white", lw=1.0, zorder=3,
                    solid_capstyle="butt")
XEND = xpos[-1] + 1
ax.set_xlim(-0.6, XEND + 0.6)
ax.set_ylim(YLO, YHI)
ax.axhline(0, color=INK2, lw=0.7, zorder=3)
x_m0 = len(side) + GAPX
ax.plot([x_m0 - 0.3, XEND + 0.3], [gm_main, gm_main], color=INK, lw=0.9, ls=(0, (3, 2)), zorder=3)
ax.set_xticks([])
ax.set_yticks([-10, -5, 0, 5, 10])
ax.set_yticklabels(["\u221210", "\u22125", "0", "+5", "+10"])
clean(ax, "y")
ax.spines["bottom"].set_visible(False)
ax.set_ylabel("area vs. ceiling (%)", labelpad=2)
# same label position as the panel above / below (a and d share the left edge)
ax.yaxis.set_label_coords((12.7 / 72 - AX) / AW, 0.5)
ax.set_xlabel(f"{len(r)} instances, sorted", labelpad=3)
nb_left = int((main.pct < -1e-9).sum())
ax.text(x_m0 + nb_left + 3, -2.2, f"{n_below} of {len(main)} instances\nbelow the ceiling", ha="left", va="top",
        fontsize=FS["small"], color=INK, fontweight="semibold", linespacing=1.05)
ax.text(XEND, -8.9, f"geometric mean {gm_main:+.1f}%\n(dashed line)", ha="right", va="top",
        fontsize=FS["small"], color=INK, linespacing=1.05)
nu = len(side)
cl = ", ".join(f"\u2212{abs(p):.0f}%" for p in side.pct if p < YLO)
ax.text(1.5, 1.2, f"dark gray, left: {nu} of the {120 - len(main)} instances without\na verified ABC sequential result\n(clipped bars: {cl})",
        ha="left", va="bottom", fontsize=FS["small"], color=INK2, linespacing=1.05)
panel(ax, "a", "Mapped area vs. the best verified ABC flow", x_in=AX - G["tdx1"], dy=0.07)

# ------------------------------------------------------------------ b: delay/area under a period bound
P = D.period()
BX, BW = G['x2'], G['w2']
bx = axes_in(fig, BX, B, BW, PH)
ours = [(-100 * row.ours_d, -100 * row.ours_a) for row in P.itertuples()]
abc = [(-100 * row.abc_d, -100 * row.abc_a) for row in P.itertuples()]
for (od, oa), (ad, aa) in zip(ours, abc):
    bx.add_patch(FancyArrowPatch((ad, aa), (od, oa), arrowstyle="-|>,head_length=3,head_width=1.6",
                                 color=SLATE_MID, lw=0.7, shrinkA=3.5, shrinkB=3.8, zorder=2))
bx.plot([o[0] for o in ours], [o[1] for o in ours], color=OURS, lw=1.0, zorder=3, alpha=0.5)
bx.scatter([a[0] for a in abc], [a[1] for a in abc], s=22, facecolor="white", edgecolor=BASE,
           linewidths=1.1, zorder=4)
bx.scatter([o[0] for o in ours], [o[1] for o in ours], s=24, facecolor=OURS, edgecolor="white",
           linewidths=0.6, zorder=5)
lab_off = {1.0: (-4, 3, "right", "bottom"), 0.85: (0, 5, "center", "bottom"), 0.7: (4, 3, "left", "bottom")}
for row, (od, oa) in zip(P.itertuples(), ours):
    dx, dy, ha, va = lab_off[row.f]
    bx.annotate(f"{row.f:g}× ({row.n_pair})", (od, oa), xytext=(dx, dy), textcoords="offset points",
                ha=ha, va=va, fontsize=FS["small"], color=INK, fontweight="semibold")
bx.set_xlim(13, 35)
bx.set_ylim(28.9, 38.5)
bx.set_xticks([15, 20, 25, 30, 35])
bx.set_yticks([30, 32, 34, 36, 38])
clean(bx, "both")
bx.set_xlabel("delay reduction (%)", labelpad=2)
bx.set_ylabel("area reduction (%)", labelpad=2)
for (lx, ly, txt, fc, ec) in ((14.0, 31.15, "SeqCert", OURS, "white"),
                              (14.0, 29.75, "ABC min-delay", "white", BASE)):
    bx.scatter([lx], [ly], s=20, facecolor=fc, edgecolor=ec, linewidths=1.0, zorder=5)
    bx.annotate(txt, (lx, ly), xytext=(5, 0), textcoords="offset points", ha="left", va="center",
                fontsize=FS["small"], color=INK)
panel(bx, "b", "Clock-period bound", x_in=BX - G["tdx"], dy=0.07)

# ------------------------------------------------------------------ c: retiming rules under a bound
A = D.period_ablation().sort_values("f", ascending=False)
CX, CW = G['x3'], G['w3']
cx = axes_in(fig, CX, B, CW, PH)
xs = np.arange(len(A))
wdt = 0.36
for k, row in enumerate(A.itertuples()):
    for off, n, c, lab in ((-wdt / 2 - 0.02, row.with_n, OURS, "with"), (wdt / 2 + 0.02, row.without_n,
                                                                           SLATE_MID, "without")):
        cx.bar(k + off, n, width=wdt, color=c, edgecolor="none", zorder=2)
        cx.text(k + off, n + 1.5, f"{n}", ha="center", va="bottom", fontsize=FS["small"], color=INK,
                fontweight="semibold")
cx.set_xticks(xs)
cx.set_xticklabels([f"{f:g}×" for f in A.f])
cx.set_xlim(-0.6, len(A) - 0.4)
cx.set_ylim(0, 106)
cx.set_yticks([0, 20, 40, 60, 80])
clean(cx, "y")
cx.set_ylabel("feasible instances", labelpad=2)
cx.set_xlabel("clock-period bound", labelpad=2)
for (ly, txt, c) in ((101.0, "with retiming rules", OURS), (90.5, "without", SLATE_MID)):
    cx.add_patch(Rectangle((-0.52, ly - 2.4), 0.14, 4.8, facecolor=c, edgecolor="none"))
    cx.text(-0.32, ly, txt, ha="left", va="center", fontsize=FS["small"], color=INK)
panel(cx, "c", "Retiming rules", x_in=CX - G["tdx"], dy=0.07)

issues = check(fig, pad_pt=0.3)
fig.savefig(out)
fig.savefig(out.replace(".pdf", ".png"), dpi=300)
print(P.round(4).to_string())
print(len(main), gm_main, n_below, nu)
