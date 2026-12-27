#!/usr/bin/env python3
"""What train_r7.sh needs besides ketos: the training files, and the scores.

  python3 build/audit/r7_sets.py sets    --labels L --out DIR [--points] [--weight 2] [--hold greek.json]
  python3 build/audit/r7_sets.py pages   --labels L --n 12              page numbers for the letters test
  python3 build/audit/r7_sets.py letters --labels L --read r6=DIR1,DIR2 --read r7=DIR3,DIR4
  python3 build/audit/r7_sets.py points  --labels L --read even=DIR1 --read odd=DIR2

sets     work/kraken/r7_cut/pNNNN: copies of pp. 1-300's line cuts, with the lines cut off on the left made whole
         (widen_lines.py; the pages' own files are not touched); then kraken's PAGE XML from the labels:
         DIR/even, DIR/odd to train on (a line of weight 3 stands --weight times), DIR/val_even, DIR/val_odd once each.
         Pp. 151-160, the lines of --hold and the book's own misprints (misprints.py) are left out. With --points the outlines reach 10 pixels lower, so that
         the points under the letters are whole, and pp. 151-160 get such a file too, kraken_r7p_in.xml, to be read in the test.
letters  a model's reading of pages of the other half against the labels: letters wrong, and the confusions of
         dalet / resh and the other look-alikes. Pages it was not trained on, so the numbers of two models compare.
points   both halves' models on pp. 151-160, which neither has seen, against the site's points:
         A  both read a word's points as the site has them: a wrong point planted there would be caught
         B  both read the same other points: a mistake of the site, or a false alarm
         Worth using on the whole book if B is under 2 in 100 and A over 70 in 100 (HANDOFF_LINE_ENDS.md, 6 D)."""
import argparse, collections, copy, gzip, json, os, re, shutil, sys, unicodedata
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
HELD, NS = set(range(151, 161)), "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"
POINT = re.compile("[\u0591-\u05bd\u05bf\u05c1\u05c2\u05c7]")


def labels(f): return json.load(gzip.open(os.path.expanduser(f), "rt", encoding="utf-8"))


def cuts(pages, work):
    """the pages' line cuts, copied and widened"""
    import widen_lines as WL
    P, C, n = os.path.join(work, "audit", "pages"), os.path.join(work, "kraken", "r7_cut"), collections.Counter()
    for p in pages:
        s, d = os.path.join(P, "p%04d" % p), os.path.join(C, "p%04d" % p)
        if os.path.exists(os.path.join(d, WL.KEPT)): n["pages done before"] += 1; continue
        os.makedirs(d, exist_ok=True)
        for f in ("page.png", "scan.json"):
            if os.path.exists(os.path.join(s, f)) and not os.path.lexists(os.path.join(d, f)): os.symlink(os.path.realpath(os.path.join(s, f)), os.path.join(d, f))
        # a page already widened in place keeps its first cut beside it: start from that
        src = os.path.join(s, WL.KEPT) if os.path.exists(os.path.join(s, WL.KEPT)) else os.path.join(s, WL.XML)
        shutil.copy2(src, os.path.join(d, WL.XML)); r = WL.page(d)
        n["lines"] += r[0]; n["made whole"] += r[1]
    print("line cuts:", dict(n)); return C


def lower(ln, q, by):
    """the outline's lower edge taken down"""
    c, b = ln.find(q("Coords")), ln.find(q("Baseline"))
    if c is None or b is None: return
    num = lambda s: [tuple(int(float(v)) for v in p.split(",")) for p in s.split()]
    base = num(b.get("points")); y = sum(p[1] for p in base) / len(base)
    c.set("points", " ".join("%d,%d" % (px, py + by if py > y + 4 else py) for px, py in num(c.get("points"))))


def sets(a):
    import paths
    import misprints
    L = labels(a.labels); hold = set(json.load(open(a.hold))) if a.hold else set()
    never = misprints.lines(); print("left out now, though they have a label: %d (misprints of the book, or left out by hand)" % sum(v["id"] in never for x in L.values() for v in x.values()))
    hold |= {x.replace("-", ":") for x in never}       # also when the labels were made before a misprint was found
    pages = sorted(int(p) for p in L if int(p) <= 300); C = cuts(pages, paths.WORK); n = collections.Counter()
    ET.register_namespace("", NS)
    for p in pages:
        f = os.path.join(C, "p%04d" % p, "kraken_mccatmus.xml")
        if p in HELD:
            if a.points:        # these pages are read for the test on outlines of the same kind as those learned from
                t = ET.parse(f); root = t.getroot(); ns = root.tag.split("}")[0] + "}"; q = lambda x: ns + x
                for ln in root.iter(q("TextLine")): lower(ln, q, 10)
                t.write(os.path.join(paths.WORK, "audit", "pages", "p%04d" % p, "kraken_r7p_in.xml"), encoding="UTF-8", xml_declaration=True)
            continue
        half = "even" if p % 2 == 0 else "odd"
        want = {k: v for k, v in L[str(p)].items() if v["id"].replace("-", ":") not in hold}
        for sub, dup in ((half, True), ("val_" + half, False)):
            t = ET.parse(f); root = t.getroot(); ns = root.tag.split("}")[0] + "}"; q = lambda x: ns + x
            for pe in root.iter(q("Page")): pe.set("imageFilename", os.path.realpath(os.path.join(C, "p%04d" % p, "page.png")))
            for par in list(root.iter()):
                for ln in [c for c in par if c.tag == q("TextLine")]:
                    v = want.get(ln.get("id"))
                    if not v: par.remove(ln); continue
                    for c in [c for c in ln if c.tag in (q("Word"), q("TextEquiv"))]: ln.remove(c)
                    ET.SubElement(ET.SubElement(ln, q("TextEquiv")), q("Unicode")).text = v["p" if a.points else "t"]
                    if a.points: lower(ln, q, 10)
                    n[sub] += 1
                    for i in range((a.weight - 1) if dup and v["w"] > 1 else 0):
                        c = copy.deepcopy(ln); c.set("id", "%s_%d" % (ln.get("id"), i + 2)); par.insert(list(par).index(ln) + 1, c); n[sub] += 1
            o = os.path.join(a.out, sub, "p%04d.xml" % p); os.makedirs(os.path.dirname(o), exist_ok=True); t.write(o, encoding="UTF-8", xml_declaration=True)
    print("training lines:", dict(n))
    if min(n["even"], n["odd"]) < a.least: sys.exit("too few lines: something is wrong with the labels or the pages")


def reading(d):
    """{(page, line id): text} of a folder of PAGE XML in display order (kraken_eval.py read)"""
    import linereview as LR
    out = {}
    for f in sorted(os.listdir(d)):
        m = re.fullmatch(r"p(\d+)\.xml", f)
        if m:
            for l in LR.kraken_lines(os.path.join(d, f)): out[str(int(m[1])), l["id"]] = unicodedata.normalize("NFD", re.sub(r"\s+", " ", l["kraken"]).strip())
    return out


def letters(a):
    L = labels(a.labels); al = [set(x) for x in "דר הח וז בכ גנ וי סם טמ נכ חת".split()]
    for r in a.read:
        name, ds = r.split("="); n = err = heb = lines = right = 0; C = collections.Counter()
        for d in ds.split(","):
            for (p, k), t in reading(d).items():
                v = L.get(p, {}).get(k)
                if not v: continue
                g, h = v["t"], POINT.sub("", t); n += len(g); lines += 1; right += g == h; heb += len(re.findall("[א-ת]", g))
                for op, i, j, x, y in SequenceMatcher(None, g, h, autojunk=False).get_opcodes():
                    if op == "equal": continue
                    err += max(j - i, y - x)
                    if j - i == y - x:
                        for u, w in zip(g[i:j], h[x:y]):
                            if {u, w} in al: C["".join(sorted(u + w))] += 1
        print("%-6s %5d lines: characters wrong %.2f%%, lines without a mistake %.1f%%, look-alikes taken for each other: %d in %d Hebrew letters %s"
              % (name, lines, 100 * err / max(1, n), 100 * right / max(1, lines), sum(C.values()), heb, dict(C.most_common(5))))


def points(a):
    L = labels(a.labels); R = [reading(r.split("=")[1]) for r in a.read]; C = collections.Counter(); ex = []
    W = re.compile("(?:[\u0591-\u05bd\u05bf\u05c1\u05c2\u05c7]*[א-ת])+"); bare = lambda w: POINT.sub("", w)
    norm = lambda w: re.sub("([\u0591-\u05bd\u05bf\u05c1\u05c2\u05c7]+)", lambda m: "".join(sorted(m[1])), w)
    for p in L:
        if int(p) not in HELD: continue
        for k, v in L[p].items():
            G = [norm(w) for w in W.findall(v["p"])]; H = [[norm(w) for w in W.findall(r.get((p, k), ""))] for r in R]
            if any([bare(w) for w in G] != [bare(w) for w in h] for h in H): C["lines with other letters, left out"] += 1; continue
            for g, x, y in zip(G, *H):
                if not POINT.search(g) and not POINT.search(x + y): continue
                C["pointed words"] += 1
                if x == y == g: C["A"] += 1
                elif x == y: C["B"] += 1; ex.append((v["id"], g[::-1], x[::-1]))
                else: C["the two differ"] += 1
    n = max(1, C["pointed words"]); print(dict(C))
    print("A  both read the site's points: %.1f in 100     B  both read the same others: %.1f in 100" % (100 * C["A"] / n, 100 * C["B"] / n))
    print("Worth using" if C["B"] / n < .02 and C["A"] / n > .7 else "NOT good enough yet: keep to point_checks.py and check_pages.py")
    for e in ex[:60]: print("  %s  site %s  both %s" % e)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("sets", "pages", "letters", "points")); ap.add_argument("--labels", required=True); ap.add_argument("--out")
    ap.add_argument("--points", action="store_true"); ap.add_argument("--weight", type=int, default=2); ap.add_argument("--hold"); ap.add_argument("--read", action="append", default=[])
    ap.add_argument("--n", type=int, default=12); ap.add_argument("--least", type=int, default=8000)
    a = ap.parse_args()
    if a.cmd == "sets": sets(a)
    elif a.cmd == "letters": letters(a)
    elif a.cmd == "points": points(a)
    else:       # the pages with the most lines a reader stumbled over, half of them even: the hardest test
        L = labels(a.labels); w = lambda p: -sum(v["w"] > 1 for v in L[p].values()); ok = [p for p in L if int(p) <= 300 and int(p) not in HELD]
        print(",".join(sorted([p for h in (0, 1) for p in sorted((p for p in ok if int(p) % 2 == h), key=w)[:a.n // 2]], key=int)))


if __name__ == "__main__": main()
