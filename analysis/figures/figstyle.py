"""Design system and layout checker for all SeqCert paper figures.

One meaning per color across the whole paper:
  OURS  (cobalt)  SeqCert, correct / certified results
  BASE  (brick)   baselines; results that are wrong from reset
  SLATE           neutral data (undecided, references, "nothing happened")
Text is ink, never a series color. White background, no beige.
"""
import itertools

import matplotlib as mpl
import numpy as np
from matplotlib import font_manager
from matplotlib.collections import PathCollection, PolyCollection, LineCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle, FancyBboxPatch, PathPatch, Polygon, Patch
from matplotlib.text import Text

OURS, OURS_MID, OURS_LIGHT, OURS_PALE = "#1F4FA8", "#6C8FD6", "#C9D7F2", "#EAF0FA"
BASE, BASE_MID, BASE_LIGHT, BASE_PALE = "#B5402F", "#DE8C7C", "#F2CFC7", "#FBEDEA"
SLATE, SLATE_MID, SLATE_LIGHT = "#6B7385", "#A9B0BE", "#E9ECF1"
INK, INK2, INK3, GRID = "#161A22", "#3D4452", "#6B7385", "#E3E7ED"

COL1 = 3.5    # IEEE column width (in)
COL2 = 7.16   # IEEE text width (in)

# Inter has a large x-height (0.546 em): 8 pt Inter matches the x-height of the 10 pt Times body text,
# so no figure text is set larger than 8 pt.
FS = dict(tick=7.5, label=8, title=8, note=7.5, small=7, panel=8)


def setup():
    # Inter with TrueType outlines (fonts/, converted from the CFF release with fontTools):
    # matplotlib embeds fonts as Type 42, which must be TrueType for a well-formed PDF.
    import os
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
    fm = font_manager.fontManager
    fm.ttflist = [f for f in fm.ttflist if not (f.name == "Inter" and f.fname.endswith(".otf"))]
    for fn in sorted(os.listdir(here)) if os.path.isdir(here) else []:
        if fn.endswith(".ttf"):
            fm.addfont(os.path.join(here, fn))
    fams = {f.name for f in font_manager.fontManager.ttflist}
    family = "Inter" if "Inter" in fams else "DejaVu Sans"
    mpl.rcParams.update({
        "font.family": family, "font.size": FS["label"], "font.weight": "medium",
        "axes.labelsize": FS["label"], "axes.labelweight": "semibold", "axes.titlesize": FS["title"],
        "axes.titleweight": "bold", "axes.labelcolor": INK, "axes.edgecolor": INK2,
        "axes.linewidth": 0.7, "xtick.color": INK2, "ytick.color": INK2,
        "xtick.labelcolor": INK2, "ytick.labelcolor": INK2,
        "xtick.labelsize": FS["tick"], "ytick.labelsize": FS["tick"], "xtick.major.width": 0.7,
        "ytick.major.width": 0.7, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
        "xtick.minor.size": 1.5, "ytick.minor.size": 1.5, "xtick.minor.width": 0.5,
        "ytick.minor.width": 0.5, "xtick.major.pad": 2, "ytick.major.pad": 2,
        "text.color": INK, "legend.fontsize": FS["note"], "legend.frameon": False,
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
        "pdf.fonttype": 42, "ps.fonttype": 42, "savefig.dpi": 300,
        "mathtext.fontset": "custom", "mathtext.it": f"{family}:italic", "mathtext.rm": family,
        "mathtext.bf": f"{family}:bold",
    })


def axes_in(fig, x, y, w, h, **kw):
    """Axes at (x, y) inches from the bottom-left corner, size w x h inches."""
    W, H = fig.get_size_inches()
    return fig.add_axes([x / W, y / H, w / W, h / H], **kw)


def clean(ax, grid_axis="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    if grid_axis:
        ax.grid(axis=grid_axis, color=GRID, linewidth=0.6, zorder=0)
        ax.set_axisbelow(True)


def panel(ax, letter, title, x_in=None, fig=None, dy=0.06):
    """Panel letter and title on one baseline above the axes; x_in = left edge in inches."""
    fig = fig or ax.figure
    W, H = fig.get_size_inches()
    bb = ax.get_position()
    y = bb.y1 + dy / H
    x0 = (x_in / W) if x_in is not None else bb.x0
    t1 = fig.text(x0, y, letter, fontsize=FS["panel"], fontweight="bold", color=INK, va="baseline")
    t2 = fig.text(x0 + 0.145 / W, y, title, fontsize=FS["title"], fontweight="bold", color=INK, va="baseline")
    return t1, t2


# ---------------------------------------------------------------- layout check
def _texts(fig):
    out = []
    for t in fig.findobj(Text):
        if not t.get_visible() or not t.get_text().strip():
            continue
        if t.axes is not None and not t.axes.get_visible():
            continue
        out.append(t)
    return out


def _obstacles(fig, r):
    """(kind, owner, list of display-space boxes) of every data mark."""
    obs = []
    for ax in fig.axes:
        for a in ax.get_children():
            if not a.get_visible() or a.get_gid() == "bg":
                continue
            if isinstance(a, Line2D):
                xy = a.get_transform().transform(a.get_xydata()) if len(a.get_xydata()) else []
                if len(xy) == 0:
                    continue
                boxes = []
                lw = a.get_linewidth() * fig.dpi / 72 / 2
                ms = a.get_markersize() * fig.dpi / 72 / 2 if a.get_marker() not in (None, "None", "", " ") else 0
                pts = []
                for p, q in zip(xy[:-1], xy[1:]):
                    if a.get_linestyle() in ("None", "", " "):
                        break
                    n = int(max(2, np.hypot(*(q - p)) / 2))
                    pts.extend(np.linspace(p, q, n))
                for p in xy:
                    pts.append(p)
                rad = max(lw, ms)
                for p in pts:
                    if np.all(np.isfinite(p)):
                        boxes.append((p[0] - rad, p[1] - rad, p[0] + rad, p[1] + rad))
                obs.append(("line", a, boxes))
            elif isinstance(a, PathCollection):
                offs = a.get_offset_transform().transform(a.get_offsets())
                sz = a.get_sizes()
                boxes = []
                for k, p in enumerate(offs):
                    s = sz[k % len(sz)] if len(sz) else 20
                    rad = np.sqrt(s) / 2 * fig.dpi / 72
                    if np.all(np.isfinite(p)):
                        boxes.append((p[0] - rad, p[1] - rad, p[0] + rad, p[1] + rad))
                obs.append(("scatter", a, boxes))
            elif isinstance(a, (Patch, PolyCollection)):
                if a is ax.patch:
                    continue
                bb = a.get_window_extent(r)
                if bb.width <= 0 or bb.height <= 0:
                    continue
                obs.append(("patch", a, [(bb.x0, bb.y0, bb.x1, bb.y1)]))
    return obs


def _ink(fig, keep, dpi):
    """Boolean ink mask of the artists in `keep`, everything else hidden."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    state = {a: a.get_visible() for a in fig.findobj()}
    for a in fig.findobj():
        if a is fig or (a.get_children() and not isinstance(a, Text)):
            continue          # containers stay visible so that their children can be drawn alone
        a.set_visible(False)
    fig.patch.set_visible(False)
    for ax in fig.axes:
        ax.patch.set_visible(False)
    for k in keep:
        k.set_visible(True)
    old = fig.dpi
    fig.set_dpi(dpi)
    c = FigureCanvasAgg(fig)
    c.draw()
    m = np.asarray(c.buffer_rgba())[..., 3] > 40
    fig.set_dpi(old)
    for a, v in state.items():
        a.set_visible(v)
    return m


def check(fig, pad_pt=0.6, verbose=True, dpi=300):
    """Layout check.  Stage 1: bounding boxes of every text item against every other text
    item and every data mark.  Stage 2: for each candidate pair, both are rendered alone at
    `dpi` and reported only if their ink (dilated by pad_pt) actually touches.  Text may sit
    on artists listed in t._on."""
    from scipy.ndimage import binary_dilation
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    pad = pad_pt * fig.dpi / 72
    W, H = fig.bbox.width, fig.bbox.height
    texts = _texts(fig)
    tb = {t: t.get_window_extent(r) for t in texts}
    issues, cand = [], []
    for t, b in tb.items():
        if b.x0 < -0.5 or b.y0 < -0.5 or b.x1 > W + 0.5 or b.y1 > H + 0.5:
            issues.append(f"OUT  {t.get_text()!r}")
    for t1, t2 in itertools.combinations(texts, 2):
        a, b = tb[t1], tb[t2]
        if a.x0 - pad < b.x1 and b.x0 - pad < a.x1 and a.y0 - pad < b.y1 and b.y0 - pad < a.y1:
            cand.append(("TEXT", t1, t2, t2.get_text()))
    obs = _obstacles(fig, r)
    for t, b in tb.items():
        allowed = getattr(t, "_on", ())
        for kind, owner, boxes in obs:
            if owner in allowed:
                continue
            for (x0, y0, x1, y1) in boxes:
                if b.x0 - pad < x1 and x0 < b.x1 + pad and b.y0 - pad < y1 and y0 < b.y1 + pad:
                    cand.append(("MARK", t, owner, f"{kind} {owner.get_label() or type(owner).__name__}"))
                    break
    cache = {}
    st = np.ones((int(2 * pad_pt * dpi / 72) + 1,) * 2, bool)

    def ink(a):
        if a not in cache:
            cache[a] = binary_dilation(_ink(fig, [a], dpi), st)
        return cache[a]
    for kind, a, b, lab in cand:
        n = int((ink(a) & ink(b)).sum())
        if n:
            issues.append(f"{kind} {a.get_text()!r} x {lab!r}  ({n} px)")
    if verbose:
        print(f"layout check: {len(texts)} text items, {len(cand)} box candidates, "
              f"{len(issues)} ink overlaps (pad {pad_pt} pt, {dpi} dpi)")
        for i in issues:
            print("  ", i)
    return issues


def ocr(png, expected):
    """OCR the rendered figure and report expected words that tesseract cannot read."""
    import re
    import subprocess
    txt = subprocess.run(["tesseract", png, "-", "--psm", "11"], capture_output=True, text=True).stdout
    found = set(re.findall(r"[A-Za-z0-9]+", txt.lower()))
    miss = [w for w in expected if w.lower() not in found]
    print(f"OCR: {len(expected) - len(miss)}/{len(expected)} words read; missing {miss}")
    return miss


# Shared three-column grid for the two rows of Fig. 3 (inches): columns align across rows,
# panel titles start TITLE_DX left of each axes (room for the y label).
GRID3 = dict(x1=0.47, w1=2.50, x2=3.57, w2=1.48, x3=5.62, w3=1.50, tdx1=0.45, tdx=0.50)
