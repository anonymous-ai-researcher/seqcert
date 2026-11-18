"""Overlap check for vector figures (TikZ PDFs): text spans against each other and against
every stroked segment (lines, curves, borders of stroked rectangles).  Fills are containers."""
import sys
import itertools
import numpy as np
import pymupdf


def segs(d):
    out = []
    for it in d["items"]:
        k = it[0]
        if k == "l":
            out.append((it[1], it[2]))
        elif k == "c":
            p = [it[1], it[2], it[3], it[4]]
            ts = np.linspace(0, 1, 12)
            pts = [((1-t)**3*p[0].x+3*(1-t)**2*t*p[1].x+3*(1-t)*t*t*p[2].x+t**3*p[3].x,
                    (1-t)**3*p[0].y+3*(1-t)**2*t*p[1].y+3*(1-t)*t*t*p[2].y+t**3*p[3].y) for t in ts]
            out += [(pymupdf.Point(*a), pymupdf.Point(*b)) for a, b in zip(pts[:-1], pts[1:])]
        elif k == "re":
            r = it[1]
            c = [r.tl, r.tr, r.br, r.bl]
            out += [(c[i], c[(i+1) % 4]) for i in range(4)]
        elif k == "qu":
            q = it[1]
            c = [q.ul, q.ur, q.lr, q.ll]
            out += [(c[i], c[(i+1) % 4]) for i in range(4)]
    return out


def hits(r, a, b):
    for t in np.linspace(0, 1, 40):
        x, y = a.x + t*(b.x-a.x), a.y + t*(b.y-a.y)
        if r.x0 < x < r.x1 and r.y0 < y < r.y1:
            return True
    return False


def main(path, shrink=0.6):
    page = pymupdf.open(path)[0]
    spans = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                if s["text"].strip():
                    r = pymupdf.Rect(s["bbox"])
                    # glyph box: drop leading below baseline/ascender slack
                    r = pymupdf.Rect(r.x0 + shrink, r.y0 + 0.18 * s["size"], r.x1 - shrink, r.y1 - 0.12 * s["size"])
                    spans.append((s["text"], r))
    issues = []
    for (t1, r1), (t2, r2) in itertools.combinations(spans, 2):
        if r1.intersects(r2):
            issues.append(f"TEXT {t1!r} x {t2!r}")
    strokes = [d for d in page.get_drawings() if d.get("color") is not None and d.get("width", 0)]
    for t, r in spans:
        for d in strokes:
            if any(hits(r, a, b) for a, b in segs(d)):
                issues.append(f"MARK {t!r} x stroke at {tuple(round(v) for v in d['rect'])}")
                break
    print(f"pdf check {path}: {len(spans)} text spans, {len(strokes)} stroked paths, {len(issues)} issues")
    for i in issues:
        print("  ", i)


if __name__ == "__main__":
    main(sys.argv[1])
