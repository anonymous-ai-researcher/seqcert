"""Fig. 2: reset hazards of ABC retiming (RQ1).  python fig_hazard.py <results/full> <out.pdf>"""
import sys

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle, FancyBboxPatch

import figdata as F
from figstyle import *

setup()
D = F.Data(sys.argv[1])
H = D.hazard()
out = sys.argv[2]

W, HT = COL2, 3.92
fig = plt.figure(figsize=(W, HT))

# ------------------------------------------------------------------ geometry (inches)
LM = 0.55                        # row labels of the heat map
MARG_W, MARG_GAP = 0.66, 0.14    # marginal bars on the right
HM_W = W - LM - MARG_GAP - MARG_W - 0.04
ncol = len(H["circuits"])
GAP = 0.55                       # gap between suites, in cells
suites = H["suites"]
xpos, x = [], 0.0
for j, s in enumerate(suites):
    if j and s != suites[j - 1]:
        x += GAP
    xpos.append(x)
    x += 1
NX = x
CELL = HM_W / NX
NR = len(H["inits"])
HM_H = CELL * NR
HM_Y = HT - 0.25 - 0.19 - 0.22 - HM_H     # title, legend, suite brackets
axh = axes_in(fig, LM, HM_Y, HM_W, HM_H)
axh.set_xlim(0, NX)
axh.set_ylim(NR, 0)
axh.axis("off")

col = {0: SLATE_LIGHT, 1: BASE_LIGHT, 2: BASE}
for r in range(NR):
    for j in range(ncol):
        p = Rectangle((xpos[j] + 0.06, r + 0.06), 0.88, 0.88, facecolor=col[H["cell"][r, j]],
                      edgecolor="none", linewidth=0)
        axh.add_patch(p)
fr, fc = np.nonzero(H["fastest_bad"])
dotc = ["white" if H["cell"][r, c] == 2 else BASE for r, c in zip(fr, fc)]
axh.scatter([xpos[c] + 0.5 for c in fc], [r + 0.5 for r in fr], s=4.2, c=dotc, linewidths=0, zorder=3)

rowlab = ["all-zero"] + [f"random {i}" for i in range(1, 9)]
for r, s in enumerate(rowlab):
    axh.text(-0.35, r + 0.5, s, ha="right", va="center", fontsize=FS["small"], color=INK2)
for j, c in enumerate(H["circuits"]):
    axh.text(xpos[j] + 0.5, NR + 0.25, F.short(c), rotation=90, ha="center", va="top",
             fontsize=6.4, color=INK2)

# suite brackets
for s in ("ISCAS89", "ITC99", "IWLS 2005"):
    js = [j for j, t in enumerate(suites) if t == s]
    x0, x1 = xpos[js[0]] + 0.06, xpos[js[-1]] + 0.94
    yb = -0.42
    axh.plot([x0, x0, x1, x1], [yb + 0.22, yb, yb, yb + 0.22], color=INK3, lw=0.6, clip_on=False,
             solid_capstyle="butt")
    nbad = sum((H["cell"][:, j] > 0).any() for j in js)
    t = axh.text((x0 + x1) / 2, yb - 0.18, f"{s}   {nbad} of {len(js)} affected",
                 ha="center", va="bottom", fontsize=FS["small"], color=INK, fontweight="semibold")
    t._ok_text = False

# marginal: circuits hit per reset state
axm = axes_in(fig, LM + HM_W + MARG_GAP, HM_Y, MARG_W, HM_H)
axm.set_ylim(NR, 0)
hits = (H["cell"] > 0).sum(1)
axm.set_xlim(0, ncol)
for r in range(NR):
    axm.add_patch(Rectangle((0, r + 0.2), hits[r], 0.6, facecolor=BASE if r == 0 else BASE_MID,
                            edgecolor="none"))
    axm.text(hits[r] + 1.2, r + 0.5, f"{hits[r]}", va="center", ha="left", fontsize=FS["small"],
             color=INK, fontweight="semibold" if r == 0 else "medium")
axm.axis("off")
axm.plot([0, 0], [0, NR], color=INK3, lw=0.6)
axm.text(0, NR + 0.35, "circuits\naffected\n(of 60)", ha="left", va="top", fontsize=FS["small"], color=INK2,
         linespacing=1.1)

t1, t2 = panel(axh, "a", f"Not equivalent from reset after ABC retiming:  "
               f"{H['n_bad']} of {H['n_inst']} instances, {H['n_circ_bad']} of {H['n_circ']} circuits",
               x_in=0.04, dy=0.25 + 0.19)

# legend on the title line, right-aligned to the heat map
lx = LM + HM_W + MARG_GAP + MARG_W
ly = (HM_Y + HM_H + 0.25 + 0.01)
items = [("sq", BASE, "default retime"), ("sq", BASE_LIGHT, "another command or chain only"),
         ("sq", SLATE_LIGHT, "none"), ("dot", BASE, "fastest result is corrupted")]
fig.canvas.draw()
r_ = fig.canvas.get_renderer()
xs = lx
handles = []
for kind, c, lab in reversed(items):
    t = fig.text(xs / W, ly / HT, lab, ha="right", va="baseline", fontsize=FS["small"], color=INK2)
    w = t.get_window_extent(r_).width / fig.dpi
    sx = xs - w - 0.05 - 0.085
    if kind == "sq":
        fig.patches.append(Rectangle((sx / W, (ly - 0.005) / HT), 0.085 / W, 0.085 / HT, facecolor=c,
                                     edgecolor="none", transform=fig.transFigure, figure=fig))
    else:
        fig.patches.append(Rectangle((sx / W, (ly - 0.005) / HT), 0.085 / W, 0.085 / HT,
                                     facecolor=BASE_LIGHT, edgecolor="none", transform=fig.transFigure,
                                     figure=fig))
        fig.lines.append(Line2D([(sx + 0.0425) / W], [(ly + 0.0375) / HT], marker="o", ms=2.1,
                                color=BASE, mew=0, transform=fig.transFigure, figure=fig))
    xs = sx - 0.16

# ------------------------------------------------------------------ b: per command
BOT_H = 1.30
BY = 0.36
LB = 1.34
axb = axes_in(fig, LB, BY, 2.62, BOT_H)
cmd = H["cmd"]
rows = [("retime", "retime (default)", ""), ("retime_M2", "retime -M 2", "backward"),
        ("retime_M3", "retime -M 3", "min-area"), ("retime_M4", "retime -M 4", "min-delay"),
        ("retime_M6", "retime -M 6", ""), ("dretime", "dretime", ""), ("dretime_b", "dretime -b", ""),
        ("dretime_m", "dretime -m", ""), None,
        ("chain1", "chain, 1 round", ""), ("chain2", "chain, 2 rounds", ""),
        ("chain4", "chain, 4 rounds", ""), ("chain6", "chain, 6 rounds", "")]
axb.set_xlim(0, 320)
y = 0
ys, labels = [], []
for row in rows:
    if row is None:
        y += 0.40
        continue
    key, lab, desc = row
    n, c = int(cmd.loc[key, "neq"]), int(cmd.loc[key, "circuits"])
    if n:
        axb.barh(y, n, height=0.62, color=BASE, edgecolor="none", zorder=2)
        tb = axb.text(n + 5, y, f"{n}", va="center", ha="left", fontsize=FS["small"], color=INK,
                      fontweight="semibold")
        fig.canvas.draw()
        x1 = tb.get_window_extent(fig.canvas.get_renderer()).x1
        xr = axb.transData.inverted().transform((x1, 0))[0]
        axb.text(xr + 4, y, f"({c} circuit{'s' if c > 1 else ''})", va="center", ha="left",
                 fontsize=FS["small"], color=INK3)
    else:
        axb.text(4, y, "0", va="center", ha="left", fontsize=FS["small"], color=INK3)
    ys.append(y)
    labels.append((lab, desc))
    y += 1
axb.set_ylim(y - 0.22, -0.55)
axb.set_xlim(0, 320)
axb.set_yticks([])
clean(axb, "x")
axb.spines["left"].set_visible(False)
axb.tick_params(axis="x", pad=2)
axb.set_xticks([0, 100, 200, 300])
axb.set_xlabel("corrupted results (of 540 instances)", labelpad=2)
mono = {"family": "DejaVu Sans Mono", "size": 7.0}
for yy, (lab, desc) in zip(ys, labels):
    if "round" in lab:
        axb.text(-8, yy, lab, ha="right", va="center", fontsize=FS["small"], color=INK2)
    else:
        axb.text(-8, yy, lab + ("" if not desc else ""), ha="right", va="center", color=INK, **mono)
axb.axhline(ys[7] + 0.70, color=GRID, lw=0.6, xmin=-0.5, clip_on=False)
panel(axb, "b", "Corrupted results per command", x_in=0.04, dy=0.10)

# ------------------------------------------------------------------ c: corrupted results look good
d = H["deltas"]
CX = LB + 2.62 + 0.88
axc = axes_in(fig, CX, BY, W - CX - 0.06, BOT_H)
XMAX = 100
xd = np.clip(d.ddelay.values * 100, -60, XMAX)
ya = d.darea.values * 100
over = d.ddelay.values * 100 > XMAX
fast = d.ddelay.values < 0
bg = axc.axvspan(-60, 0, color=BASE_PALE, zorder=0, lw=0)
bg.set_gid("bg")
axc.axhline(0, color=INK3, lw=0.6, zorder=1)
axc.axvline(0, color=INK3, lw=0.6, zorder=1)
axc.scatter(xd[~fast & ~over], ya[~fast & ~over], s=7, facecolor="white", edgecolor=SLATE_MID,
            linewidths=0.6, zorder=2)
axc.scatter(xd[over], ya[over], s=9, marker=">", facecolor=SLATE_MID, edgecolor="none", zorder=2)
axc.scatter(xd[fast], ya[fast], s=9, facecolor=BASE, edgecolor="white", linewidths=0.35, zorder=3)
axc.set_xlim(-60, XMAX + 6)
axc.set_ylim(-100, 96)
axc.set_xticks([-50, 0, 50, 100])
axc.set_xticklabels(["−50", "0", "+50", "≥100"])
axc.set_yticks([-75, -50, -25, 0, 25, 50, 75])
axc.set_yticklabels(["−75", "−50", "−25", "0", "+25", "+50", "+75"])
clean(axc, None)
axc.set_xlabel("delay vs. best other result (%)", labelpad=2)
axc.set_ylabel("area (%)", labelpad=1)
nf, nb = int(fast.sum()), int((fast & (d.darea.values < 0)).sum())
axc.text(-57, 93, f"{nf} instances:\ncorrupted result\nis the fastest", ha="left", va="top",
         fontsize=FS["small"], color=INK, fontweight="semibold", linespacing=1.05)
axc.text(103, 93, f"{len(d) - nf} instances: corrupted\nresult is slower or tied", ha="right", va="top",
         fontsize=FS["small"], color=INK2, linespacing=1.05)
axc.text(-57, -97, f"{nb} of them\nalso smaller", ha="left", va="bottom", fontsize=FS["small"],
         color=INK2, linespacing=1.05)
panel(axc, "c", "Corrupted results can look better", x_in=CX - 0.42, dy=0.10)

issues = check(fig, pad_pt=float(sys.argv[3]) if len(sys.argv) > 3 else 0.3)
fig.savefig(out)
fig.savefig(out.replace(".pdf", ".png"), dpi=300)
print(H["n_bad"], H["n_circ_bad"], H["n_zero_bad"], H["n_fastest_bad"], nb)
