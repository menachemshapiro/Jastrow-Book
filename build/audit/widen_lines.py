#!/usr/bin/env python3
"""Lines whose picture is cut off on the left, made whole before the readers see them.

A headword line hangs out to the left of its column, and kraken's line cutter (McCATMuS) often starts it too far in:
the headword's last letters, or its asterisk, are outside the outline, and no reader can see them. On pp. 1-300 this
was so in 764 of 30,273 lines, and there kraken misread 41 headwords in 100, against 3 where the line was whole. The page image shows where the ink really ends, so the outline is taken out to
there, and the baseline with it. Nothing else changes: same lines, same ids, same right-hand ends.

  python3 build/audit/widen_lines.py --pages 301-600            changes kraken_mccatmus.xml in each page's folder
  python3 build/audit/widen_lines.py --pages 301-600 --dry      only counts

The cutter's own file is kept beside it as kraken_mccatmus.cut.xml, and a page that has one is left alone, so a second
run changes nothing. If a page was read before it was widened, its two r6 readings are taken away, to be read again.
Pages up to 300 are refused without --again: their marks and training lines were made on the old outlines.
"""
import argparse, json, os, re, shutil, sys
import xml.etree.ElementTree as ET
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
XML, KEPT = "kraken_mccatmus.xml", "kraken_mccatmus.cut.xml"
READINGS = ("kraken_r6.xml", "tess_line_r6.json")
REACH, LETTER_GAP, WORD_GAP = 340, 26, 46        # pixels at the pages' 400 dpi
RULE = 14                                        # the rule between the columns: taller than a line, not wider than this


def left_ink(ink, box, others):
    """how far a line's own ink goes on to the left of its box: (the ink's left edge, top, bottom), or None.
    ink: the page, True where black. others: the boxes of all other lines"""
    from scipy import ndimage
    x0, y0, x1, y1 = box; h = y1 - y0
    if h < 12: return None
    ox, oy = max(0, x0 - REACH), max(0, y0 - 14)
    a = ink[oy:y1 + 14, ox:x0 + 60]
    if not a.size: return None
    lab, n = ndimage.label(a, structure=np.ones((3, 3), int))
    area = np.bincount(lab.ravel())
    got, wall = [], ox
    for k, s in enumerate(ndimage.find_objects(lab), 1):
        X0, X1, Y0, Y1 = s[1].start + ox, s[1].stop + ox, s[0].start + oy, s[0].stop + oy
        w, t = X1 - X0, Y1 - Y0
        if w <= RULE and t > 0.8 * h and t > 5 * w:                       # the rule, or a piece of it
            if X1 < x0 - 3: wall = max(wall, X1)
            continue
        if area[k] < 25 or t < 9 or t > 1.25 * h: continue                # specks, and what is no letter
        cy = (Y0 + Y1) / 2
        if not y0 + (0.0 if w < 0.5 * h else 0.18) * h <= cy <= y1 - 0.12 * h: continue     # the lines above and below
        if any(o[0] - 2 <= (X0 + X1) / 2 <= o[2] + 2 and o[1] + 4 <= cy <= o[3] - 4 for o in others): continue
        got.append((X0, X1, Y0, Y1))
    edge, top, bot, tall = x0, y0, y1, 0
    for X0, X1, Y0, Y1 in sorted(got, key=lambda g: -g[1]):
        if X0 >= x0 - 3: continue
        if X0 < wall: break
        gap = edge - X1
        if gap > (WORD_GAP if Y1 - Y0 > 0.3 * h and tall else LETTER_GAP): break
        edge, top, bot = min(edge, X0), min(top, Y0), max(bot, Y1)
        tall = tall or Y1 - Y0 > 0.3 * h
    return (edge, top, bot) if edge < x0 - 5 else None


def widen(pts, edge, top, bot):
    """the outline with its left end taken out to edge: the points of the old left end give way to a straight one"""
    x0 = min(p[0] for p in pts); cut = x0 + 24
    n = len(pts); inner = [p[0] >= cut for p in pts]
    if not any(inner) or all(inner): return None
    # the points of the left end stand together in the outline; start from the first one after them
    runs = [i for i in range(n) if inner[i] and not inner[i - 1]]
    if len(runs) != 1: return None                                        # an odd shape: left as it is
    keep = [pts[(runs[0] + k) % n] for k in range(n) if inner[(runs[0] + k) % n]]
    first, last = keep[0], keep[-1]
    left = [(edge, top), (edge, bot)] if last[1] < first[1] else [(edge, bot), (edge, top)]
    near = [(cut - 1, top), (cut - 1, bot)]                               # keeps the old left end's height
    if left[0][1] == bot: near.reverse()
    return keep + [near[0]] + left + [near[1]]


def area2(p): return sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))


def simple(p):
    """no two sides of the outline cross"""
    def side(a, b, c): v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]); return (v > 0) - (v < 0)
    n = len(p); s = [(p[i], p[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1: continue
            (a, b), (c, d) = s[i], s[j]
            if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0: return False
    return True


def page(d, dry=False):
    """one page's folder: (lines, widened, left alone because of an odd shape)"""
    from PIL import Image
    f = os.path.join(d, XML)
    if os.path.exists(os.path.join(d, KEPT)): return None
    thr, sf = 128, os.path.join(d, "scan.json")
    if os.path.exists(sf): thr = json.load(open(sf, encoding="utf-8")).get("layout", {}).get("thr") or 128
    ink = np.asarray(Image.open(os.path.join(d, "page.png")).convert("L")) < thr
    root0 = ET.parse(f); root = root0.getroot(); ns = root.tag.split("}")[0] + "}" if root.tag[0] == "{" else ""
    num = lambda s: [tuple(int(float(v)) for v in p.split(",")) for p in s.split()]
    L = [(ln, num(ln.find(ns + "Coords").get("points"))) for ln in root.iter(ns + "TextLine") if ln.find(ns + "Coords") is not None]
    box = [(min(p[0] for p in c), min(p[1] for p in c), max(p[0] for p in c), max(p[1] for p in c)) for _, c in L]
    done = odd = 0
    for i, (ln, c) in enumerate(L):
        g = left_ink(ink, box[i], [b for j, b in enumerate(box) if j != i])
        if not g: continue
        edge = max(0, g[0] - 5); top, bot = max(0, min(g[1], box[i][1])), min(ink.shape[0] - 1, max(g[2], box[i][3]))
        new = widen(c, edge, top, bot)
        if not new or not simple(new) or abs(area2(new)) < abs(area2(c)): odd += 1; continue
        ln.find(ns + "Coords").set("points", " ".join("%d,%d" % p for p in new))
        b = ln.find(ns + "Baseline")
        if b is not None and b.get("points"):
            q = num(b.get("points")); k = 0 if q[0][0] <= q[-1][0] else -1
            if q[k][0] > edge + 2: q[k] = (edge + 2, q[k][1])
            b.set("points", " ".join("%d,%d" % p for p in q))
        done += 1
    if dry: return len(L), done, odd
    if ns: ET.register_namespace("", ns[1:-1])
    part = f + ".part"; root0.write(part, encoding="UTF-8", xml_declaration=True)
    shutil.copy2(f, os.path.join(d, KEPT)); os.replace(part, f)
    if done:
        for r in READINGS:
            if os.path.exists(os.path.join(d, r)): os.remove(os.path.join(d, r))
    return len(L), done, odd


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pages", required=True, help="301-600, or 301,305")
    ap.add_argument("--dry", action="store_true"); ap.add_argument("--again", action="store_true", help="allow pages up to 300")
    ap.add_argument("--dir", help="the folder with the pages' folders (default: work/audit/pages)")
    a = ap.parse_args()
    if not a.dir:
        sys.path.insert(0, os.path.dirname(HERE)); import paths
        a.dir = os.path.join(paths.WORK, "audit", "pages")
    P = []
    for s in a.pages.split(","):
        lo, _, hi = s.partition("-"); P += range(int(lo), int(hi or lo) + 1)
    if min(P) <= 300 and not a.again and not a.dry: sys.exit("pp. 1-300 have marks made on the old outlines: use --again if that is meant")
    n = w = o = kept = fail = 0
    for p in P:
        d = os.path.join(a.dir, "p%04d" % p)
        if not os.path.exists(os.path.join(d, XML)): continue
        try: r = page(d, a.dry)
        except Exception as e:                                            # this page goes on as it was cut
            fail += 1; print("p. %d: not widened (%s: %s)" % (p, type(e).__name__, e)); continue
        if r is None: kept += 1; continue
        n += r[0]; w += r[1]; o += r[2]
    print("%d lines, %d taken out to the left%s; %d of an odd shape and %d pages done before left as they were; %d pages failed"
          % (n, w, " (only counted)" if a.dry else "", o, kept, fail))


if __name__ == "__main__":
    main()
