#!/usr/bin/env python3
"""Every check on a stretch of pages in one command: where the site differs from the book, by the two r6 readers and the scan.

  python3 build/audit/check_pages.py --lines lines-301-600.json.gz --site DIR --pages 301-600 --out findings.json
                                     [--scans DIR] [--order] [--sheets DIR] [--truth truth.json]

--lines  the lines as read (send_to_notes.sh puts them on the branch "scans" of Jastrow-Notes)
--site   a checkout holding data/: with the last round in it, or its errors come up again
--scans  the folder with the pages' zips; without it the dots and the points are left out
--order  the order of the Hebrew too: lays every page out in a browser (needs playwright and Chrome), some minutes
--sheets a folder for pictures of the findings, 50 to a sheet, scan and text together, to be looked over (--kinds)
--truth  {line: anything}: lines known to be wrong, to measure the checks with

A whole page is compared at once, not line by line. Both readings of the page are laid beside the site's words, and a
place is a finding only where both readers miss the site's word there. So a word that only stands on another line than
expected is never one. Kinds, the surest first (measured on pp. 1-300, 25 Dec 2026, see Jastrow-Notes):
  resh      a dot in a resh: always a dalet misread
  word      both readers read the same other word
  missing   both readers read a word the site lacks
  extra     neither reader sees a word of the site, inside a line
  gap       four words or more of the site that no line holds: a line that was not cut out, or words the book lacks
  cut       up to three such words where one line ends and the next begins: mostly cut off at the line's end
  alike     one reader reads another word one look-alike letter away, and the dictionary knows that word better
  twice     words standing twice on the site in a row
  order     both readers give the Hebrew of a line another order (--order)
  dots      a row of dots whose number the scan shows otherwise (--scans)
  points    a reference pointed otherwise than the entry it points to; look at it on the scan
  unclear   both readers miss the site's word, each reading something else
  worn      both readers read the same thing, but it is no word of the book: worn type; skip these
  marks     two marks side by side, a bracket without its other half
Changes nothing. Every finding is to be looked at on the scan before it goes to the user."""
import argparse, bisect, collections, glob, gzip, html, io, json, os, re, sys, unicodedata, zipfile
from difflib import SequenceMatcher

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import sitetext as ST  # noqa: E402

READERS = ("kraken_r6", "tess_r6")
PT = "\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4-\u05c7"
FOLD = str.maketrans("\u1d43\u1d47\u1d9c\u1d48\u02be\u02bf\u0142", "abcd  l")
TOK = re.compile(r"[a-z]+|[א-ת]+|\d+[abcd]{1,2}(?![a-z])|\d+|[α-ω]+")
LIKE = [set(x) for x in "הח דר וז בכ גנ מס סמ יו חת רי נו כנ סט עצ גו טמ חה תח פכ לז ce co eo il ij nu hb vy rt fs ao ae "
        "38 56 35 17 69 68 89 23 12 14 47 58 98 90 60 80 25 71".split()]


def tokens(s):
    s = re.sub("[%s]" % PT, "", s).lower().translate(FOLD).replace("œ", "ae").replace("æ", "ae").replace("oe", "ae")
    s = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFD", s))
    s = re.sub(r"(\d+)ab(?![a-z])", r"\1a \1b", s)
    return [(m.group(), m.start(), m.end()) for m in TOK.finditer(s)]


def plain_tokens(t):
    """the page's words with their places in its text; the folding is done word by word, so the places stay true"""
    out = []
    for m in re.finditer(r"\S+", t):
        for w, a, b in tokens(m.group()): out.append((w, m.start(), m.end()))
    return out


def in_order(ls):
    """the lines as one reads them: the left column from the top, then the right one (the rank goes across on some pages)"""
    x = sorted(l["box"][0] for l in ls); lo, hi = x[0], max(l["box"][2] for l in ls); mid = (lo + hi) / 2
    return sorted(ls, key=lambda l: ((l["box"][0] + min(l["box"][2], l["box"][0] + 400)) / 2 > mid, (l["box"][1] + l["box"][3]) / 2))


def best_order(ls, S):
    """in_order, but on a page where a new letter begins half-way down the columns run twice, above and below: of the
    ways to read such a page take the one that fits the site's words best"""
    want = [w[0] for w in S]
    fit = lambda o: sum(m.size for m in SequenceMatcher(None, want, [w for w, _ in stream(o, READERS[0])], autojunk=False).get_matching_blocks())
    a = in_order(ls); n = fit(a)
    if n > .93 * len(want): return a
    ys = sorted({l["box"][1] for l in ls}); best = (n, a)
    for y in ys[2:-2:2] + ys[3:-2:2]:
        o = in_order([l for l in ls if l["box"][1] < y - 8]) + in_order([l for l in ls if l["box"][1] >= y - 8]); k = fit(o)
        if k > best[0]: best = (k, o)
    r = sorted(ls, key=lambda l: int(l["rank"])); k = fit(r)
    return r if k > best[0] else best[1]


def stream(lines, reader):
    """what a reader read on the page, word by word, each with its line; a word broken at a line's end is joined"""
    out, tail = [], False
    for l in lines:
        s = (l["readers"].get(reader) or "").strip(); i = "%s-%s" % (l["page"], l["rank"]); ws = [w for w, _, _ in tokens(s)]
        if tail and ws and out and re.match("[a-z]+$", ws[0]): out[-1] = (out[-1][0] + ws[0], out[-1][1]); ws = ws[1:]
        out += [(w, i) for w in ws]
        tail = bool(re.search(r"[a-zA-Z]-$", s))
    return out


def compare(site, read):
    """for each word of the site what the reader has there: None = the same, "" = nothing, else its word; and the
    reader's words the site lacks, by the place of the site's word before them; and the line of each site word"""
    S, R = [w[0] for w in site], [w[0] for w in read]
    got, extra, line = {}, collections.defaultdict(list), {}
    ops = SequenceMatcher(None, S, R, autojunk=False).get_opcodes()
    for op, a, b, c, d in ops:
        if op == "equal":
            for k in range(b - a): line[a + k] = read[c + k][1]
            continue
        for k in range(a, b): line[k] = read[min(len(read) - 1, c + (k - a) * max(1, d - c) // max(1, b - a))][1] if read else None
    # words that only stand in another order near by are the same words; so are words only run together or cut apart
    miss = [k for op, a, b, _, _ in ops if op != "equal" for k in range(a, b)]
    plus = [(q, a) for op, a, b, c, d in ops if op != "equal" for q in range(c, d)]
    used = set()
    for k in miss:
        for q, at in plus:
            if q not in used and R[q] == S[k] and abs(at - k) <= 14: used.add(q); break
        else: got[k] = ""
    for op, a, b, c, d in ops:
        if op == "equal": continue
        ks, qs = [k for k in range(a, b) if k in got], [q for q in range(c, d) if q not in used]
        js, jr = "".join(S[max(0, a - 1):b + 1]), "".join(R[max(0, c - 1):d + 1])
        ks2, qs2 = [k for k in ks if S[k] not in jr], [q for q in qs if R[q] not in js]
        for k in ks:
            if k not in ks2: del got[k]
        # pair what is left, the likest first
        pairs = sorted(((SequenceMatcher(None, S[k], R[q], autojunk=False).ratio(), k, q) for k in ks2 for q in qs2), reverse=True)
        dk, dq = set(), set()
        for r, k, q in pairs:
            if k in dk or q in dq or (r < .34 and not (len(ks2) == len(qs2) == 1)): continue
            got[k] = R[q]; dk.add(k); dq.add(q)
        for q in qs2:
            if q not in dq: extra[a].append((R[q], read[q][1]))
    return got, extra, line


def alike(a, b):
    if len(a) != len(b): return False
    d = [(x, y) for x, y in zip(a, b) if x != y]
    return len(d) == 1 and set(d[0]) in LIKE


def vocabulary(book):
    V = collections.Counter()
    for p in book.body_pages(): V.update(w for w, _, _ in plain_tokens(book.page(str(p)).plain))
    return V


def words_check(book, lines, pages, V):
    out, by = [], collections.defaultdict(list)
    for l in lines: by[str(l["page"])].append(l)
    for pg in pages:
        ls = by.get(pg, [])
        if not ls: print("p.", pg, "has no lines"); continue
        T = book.page(pg).plain; S = plain_tokens(T)
        ls = best_order(ls, S); ORDER[pg] = ls
        res = [compare(S, stream(ls, r)) for r in READERS]
        (g1, x1, l1), (g2, x2, l2) = res
        far = lambda k: T[max(0, S[k][1] - 45):S[k][2] + 45].replace("\n", " ")
        none = lambda k: k in g1 and k in g2 and not g1[k] and not g2[k]
        k = -1
        while k + 1 < len(S):
            k += 1; w = S[k][0]
            if none(k):         # neighbours missed together are one finding
                e = k
                while e + 1 < len(S) and none(e + 1): e += 1
                li = lambda q: l1.get(q) if 0 <= q < len(S) else None
                kind = "extra" if li(k - 1) == li(e + 1) else "cut" if e - k < 3 else "gap"
                out.append(dict(kind=kind, id=li(k - 1) or li(k), page=pg, at=S[k][1], site=T[S[k][1]:S[e][2]][:400], read=["", ""], text=T[max(0, S[k][1] - 45):S[e][2] + 45].replace("\n", " ")[:500]))
                k = e; continue
            if k in g1 and k in g2:
                a, b = g1[k], g2[k]
                if a == b and a:
                    # a printed word the readers garble alike (worn type) is no word of this book, and the site's is
                    lat = re.match("[a-z]", a); kind = "worn" if lat and (V[a] == 0 or len(a) < 3 and alike(w, a)) and V[w] >= 2 else "word"
                else: kind = "unclear"
            elif k in g1 or k in g2:
                a = g1.get(k) or g2.get(k)
                if not a or not alike(w, a) or V[a] <= V[w] or (len(w) < 2): continue
                kind = "alike"
            else: continue
            out.append(dict(kind=kind, id=l1.get(k) or l2.get(k), page=pg, at=S[k][1], site=T[S[k][1]:S[k][2]], read=[g1.get(k), g2.get(k)], text=far(k)))
        for a in sorted(set(x1) | set(x2)):
            near = [w for d in range(-6, 7) for w, _ in x2.get(a + d, [])]
            here = [w for q in range(max(0, a - 9), min(len(S), a + 9)) for w in (S[q][0],)]
            ws, i0, k = [], None, min(a, len(S) - 1)
            for w, i in x1.get(a, []):
                if w in near and w not in here: ws.append(w); i0 = i0 or i; near.remove(w)
            if ws: out.append(dict(kind="missing", id=i0, page=pg, at=S[k][1], site="", read=[" ".join(ws)] * 2, text=far(k)))
    return out


ORDER = {}


def twice_seen(out, book, lines):
    """of the words standing twice, keep those a reader does not see twice"""
    by = collections.defaultdict(list)
    for l in lines: by[str(l["page"])].append(l)
    txt, keep = {}, []
    for x in out:
        if x["kind"] == "twice":
            pg = x["page"]
            if pg not in txt: txt[pg] = [" ".join(w for w, _ in stream(ORDER.get(pg) or in_order(by[pg]), r)) if by.get(pg) else "" for r in READERS]
            w = " ".join(k for k, _, _ in tokens(x["site"]))
            if all(w in t for t in txt[pg]): continue
            x["read"] = [w in t for t in txt[pg]]
        keep.append(x)
    return keep


def text_checks(book, pages):
    """faults to be seen in the site's text alone"""
    out = []
    nz = lambda s: re.sub(r"\W", "", re.sub("[%s]" % PT, "", s))
    for pg in pages:
        T = book.page(pg).plain; near = lambda a, b: T[max(0, a - 40):b + 40].replace("\n", " ")
        for m in re.finditer("[א-ת%s]*ר[%s]*\u05bc[א-ת%s]*" % (PT, PT, PT), T):
            out.append(dict(kind="resh", page=pg, at=m.start(), site=m.group(), text=near(m.start(), m.end())))
        for m in re.finditer(r",\s*,|;\s*;|(?<!\.)\.\s+\.(?!\s?\.)|\(\s*\)|\[\s*\]", T):
            out.append(dict(kind="marks", page=pg, at=m.start(), site=m.group(), text=near(m.start(), m.end())))
        ws = [(nz(m.group()), m.start(), m.end()) for m in re.finditer(r"\S+", T)]; ws = [w for w in ws if w[0]]
        x, i = [w[0] for w in ws], 0
        while i < len(x):
            best = 0
            for n in range(1, 140):
                if i + 2 * n > len(x): break
                if x[i] == x[i + n] and x[i:i + n] == x[i + n:i + 2 * n] and (len("".join(x[i:i + n])) >= 7 or n == 1 and len(x[i]) > 2 and re.search("[א-ת]", x[i])): best = n
            if best:
                a, b = ws[i][1], ws[i + 2 * best - 1][2]
                out.append(dict(kind="twice", page=pg, at=a, site=T[a:b][:300], text=near(a, b)[:400])); i += 2 * best
            else: i += 1
    return out


def points_check(book, pages):
    """references whose word is pointed otherwise than in the entry they point to. On pp. 1-300 the book itself did so in
    all but 10 of 526; of those after "v.", "=" or "cmp." about 1 in 20 was an error of the site, of the others none"""
    norm = lambda w: re.sub("([א-ת])([%s]+)" % PT, lambda m: m[1] + "".join(sorted(m[2])), w)
    bare = lambda w: re.sub("[%s]" % PT, "", w)
    W = re.compile("[א-ת%s][א-ת%s'׳\"״]*" % (PT, PT)); n = lambda w: len(re.findall("[%s]" % PT, w))
    ent, links = collections.defaultdict(list), []; want = set(pages)
    for p in book.body_pages():
        parts = re.split(r'(<div class="e(?: cont)?" id="([^"]+)")', book.html(str(p)))
        for k in range(1, len(parts), 3):
            e, t = parts[k + 1], parts[k + 2]
            ent[e] += [norm(w) for w in W.findall(html.unescape(re.sub("<[^>]+>", "", re.sub("<sup>.*?</sup>", "", t))))]
            if str(p) not in want: continue
            for m in re.finditer(r'<a class="x" href="#([^"]+)">(.*?)</a>', t):
                w = W.findall(html.unescape(re.sub("<[^>]+>", "", m[2])))
                before = html.unescape(re.sub("<[^>]+>", "", t[max(0, m.start() - 200):m.start()]))
                if len(w) == 1 and n(w[0]) >= 2: links.append((str(p), e, m[1], norm(w[0]), bool(re.search(r"([vV]\.|[cC]mp\.|=|Var\.|\ba\.)\s*$", before))))
    out = []
    for p, e, t, w, sure in links:
        same = [x for x in ent.get(t, []) if bare(x) == bare(w) and n(x) >= 2]
        if same and w not in same and sure:
            T = book.page(p).plain; at = next((m.start() for m in W.finditer(T) if norm(m[0]) == w), 0)
            out.append(dict(kind="points", page=p, at=at, entry=e, to=t, site=w, read=sorted(set(same)), text=T[max(0, at - 40):at + 50].replace("\n", " ")))
    return out


def dots_check(book, lines, pages, scans, W, spans):
    """rows of dots: how many the scan has, against the site"""
    import cv2, numpy as np
    Z = [(int(z[-13:-9]), int(z[-8:-4]), zipfile.ZipFile(z)) for z in glob.glob(os.path.join(scans, "*.zip"))]
    def image(p): return next((cv2.imdecode(np.frombuffer(z.read("p%04d.png" % p), np.uint8), 0) for a, b, z in Z if a <= p <= b), None)
    def rows(img, box):
        x0, y0, x1, y1 = box; x0 = max(0, x0 - 6); x1 = min(img.shape[1], x1 + 40)
        a = (img[max(0, y0 - 4):y1 + 6, x0:x1] < 128).astype(np.uint8); st = cv2.connectedComponentsWithStats(a, connectivity=8)[2][1:]
        big = [y + h for x, y, w, h, _ in st if h > 18 and w > 10]
        if not big: return []
        base = int(np.median(big))
        d = sorted((x, y, w, h) for x, y, w, h, ar in st if 4 <= w <= 13 and 4 <= h <= 13 and ar >= 14 and abs(w - h) <= 4 and abs(y + h - base) <= 8
                   and not a[max(0, base - 34):max(0, y - 1), x:x + w].any())
        out = []
        for q in d:
            if out and q[0] - out[-1][-1][0] <= 34 and not a[max(0, base - 30):max(0, base - 9), out[-1][-1][0] + out[-1][-1][2]:q[0]].any(): out[-1].append(q)
            else: out.append([q])
        return [len(r) for r in out if len(r) >= 2]
    def count(t, stop=True):
        """the rows of dots in a text; a word's own stop before a row ("R. …") is one dot of the row, as on the page"""
        o = []
        for m in re.finditer(r"(?:(?<=[A-Za-z\u05d0-\u05ea])\.\s?)?(?:…|\.(?:\s?\.)+)", t or ""):
            g = m.group(); p = g.startswith(".") and (g.endswith("…") or re.match(r"\.\s\.\.", g))
            o.append((3 if "…" in g else g.count(".") - bool(p)) + bool(p and stop))
        return o
    L, out = {"%s-%s" % (l["page"], l["rank"]): l for l in lines}, []
    for pg in pages:
        img, pl = None, W.pages.get(pg)
        if not pl: continue
        T = pl.p.plain
        for i, sp in spans.get(pg, []):
            a, e = pl.w[sp[0]]["a"], pl.w[sp[1]]["b"]; n0 = pl.w[sp[0] - 1]["b"] if sp[0] else 0; n1 = pl.w[sp[1] + 1]["a"] if sp[1] + 1 < len(pl.w) else len(T)
            # a row at the line's end may belong to this line or to the next one: any of the four is taken as right
            sites = [count(t, q) for t in (T[a:e], T[n0:e], T[a:n1], T[n0:n1]) for q in (True, False)]; read = [count(L[i]["readers"].get(r)) for r in READERS]
            if not any(sites) and not all(read): continue
            if img is None: img = image(int(pg))
            if img is None: return out
            n = rows(img, L[i]["box"])
            # the scan alone takes specks for dots: one of the readers must see the same rows
            if n and n not in sites and n[::-1] not in sites and sorted(n) in [sorted(x) for x in read]:
                out.append(dict(kind="dots", id=i, page=pg, at=a, site=T[a:n1].strip(), read=[n] + read, text=T[max(0, n0 - 20):n1 + 20].replace("\n", " ")))
    return out


def order_check(book, lines, pages, spans, limit=None):
    """the Hebrew words of each line from left to right: on the site, laid out by a browser, and as both readers read them"""
    import line_ends as LE
    from playwright.sync_api import sync_playwright
    HB = re.compile("[א-ת]"); css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", open(os.path.join(book.root if hasattr(book, "root") else ST.REPO, "index.html"), encoding="utf-8").read(), re.S))
    JS = """()=>{const a=document.getElementById('a'),w=document.createTreeWalker(a,NodeFilter.SHOW_TEXT);let n,o=0;const out=[],r=document.createRange();
while(n=w.nextNode()){for(const m of n.data.matchAll(/[\\u05D0-\\u05EA]+/g)){r.setStart(n,m.index);r.setEnd(n,m.index+1);const q=r.getClientRects();if(q.length)out.push([o+m.index,q[0].left])}o+=n.data.length}return out}"""
    def shown(s):
        """the Hebrew words of a reading from left to right as printed (the bidi rules, base left to right, brackets in pairs)"""
        s = re.sub("[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", s or ""); d, last = [], "L"
        for c in s:
            b = unicodedata.bidirectional(c)
            if b in ("L", "R", "AL"): last = "L" if b == "L" else "R"; d.append(last)
            elif b == "EN": d.append(last)
            elif b == "NSM": d.append(d[-1] if d else "L")
            else: d.append("N")
        st, prs = [], []
        for i, c in enumerate(s):
            if c in "([": st.append(i)
            elif c in ")]":
                for k in range(len(st) - 1, -1, -1):
                    if s[st[k]] == {")": "(", "]": "["}[c]: prs.append((st[k], i)); del st[k:]; break
        for o, c in sorted(prs):
            ins = [x for x in d[o + 1:c] if x != "N"]
            if ins: d[o] = d[c] = "L" if "L" in ins else next((x for x in reversed(d[:o]) if x != "N"), "L")
        i = 0
        while i < len(d):
            if d[i] != "N": i += 1; continue
            j = i
            while j < len(d) and d[j] == "N": j += 1
            d[i:j] = ["R" if i and d[i - 1] == "R" and j < len(d) and d[j] == "R" else "L"] * (j - i); i = j
        out, i = [], 0
        while i < len(s):
            j = i
            while j < len(s) and d[j] == d[i]: j += 1
            if d[i] == "R": out += [k for k in LE.words(s[i:j]) if HB.search(k)][::-1]
            i = j
        return out
    def match(site, rd):
        used, pos = set(), [None] * len(site)
        for exact in (True, False):
            for a, k in enumerate(site):
                if pos[a] is None:
                    c = [b for b, r in enumerate(rd) if b not in used and (r == k if exact else len(k) > 2 and LE.sim(k, r) >= .7)]
                    if c: pos[a] = min(c, key=lambda b: abs(b - a)); used.add(pos[a])
        return pos
    L = {"%s-%s" % (l["page"], l["rank"]): l for l in lines}; out = []
    with sync_playwright() as p:
        ch = next((x for x in ("/usr/bin/google-chrome", "/snap/bin/chromium", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if os.path.exists(x)), None)
        b = p.chromium.launch(**({"executable_path": ch, "args": ["--no-sandbox"]} if ch else {})); g = b.new_page()
        g.set_content("<style>" + css + "</style><style>#a,#a *{white-space:pre!important;float:none!important;position:static!important;visibility:visible!important}"
                      "#a p,#a span,#a a,#a i,#a b,#a sup{display:inline!important}#a div.e{display:block!important}#a{columns:1!important;font-size:10px}</style><div id=a class=cols></div>")
        for pg in pages:
            if not spans.get(pg): continue
            P = book.page(pg); g.evaluate("h=>document.getElementById('a').innerHTML=h", P.html); X = dict(map(tuple, g.evaluate(JS))); pl = LE.Placer(P)
            for i, sp in spans[pg]:
                seq = [(next((X[o] for o in range(w["a"], w["b"]) if o in X), 0), n, w) for n, w in enumerate(pl.w[sp[0]:sp[1] + 1]) if HB.search(w["k"])]
                seq = [w for _, _, w in sorted(seq, key=lambda z: z[:2])]
                if len(seq) < 2: continue
                S, bad, seen = [w["k"] for w in seq], [], []
                for r in READERS:
                    R = shown(L[i]["readers"].get(r)); q = match(S, R); seen.append(R)
                    bad.append({(a, c) for a in range(len(S)) for c in range(a + 1, len(S)) if None not in (q[a], q[c]) and q[a] > q[c] and S[a] != S[c]})
                if bad[0] & bad[1]:
                    a, c = min(w["a"] for w in seq), max(w["b"] for w in seq)
                    out.append(dict(kind="order", id=i, page=pg, at=a, site=" ".join(S), read=[" ".join(x) for x in seen], text=P.plain[max(0, a - 25):c + 25].replace("\n", " ")))
        b.close()
    return out


def place(book, lines, pages):
    """the site's words on each line, by both readers (line_ends.py propose)"""
    import types, contextlib, tempfile
    import line_ends as LE
    W = LE.Work.__new__(LE.Work); W.book, W.pages, W.marks = book, {}, {}
    W.lines = {"%s-%s" % (l["page"], l["rank"]): dict(l, site=l.get("site") or "") for l in lines}
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f, contextlib.redirect_stdout(io.StringIO()): recs = LE.propose(W, f.name)
    out = collections.defaultdict(list)
    for r in recs:
        if r.get("span"): out[str(r["page"])].append((r["id"], r["span"]))
    return out, W


def sheets(out, lines, scans, folder, kinds):
    """pictures to look the findings over: each scan line, the site's words round the place, what the readers have"""
    from PIL import Image
    from playwright.sync_api import sync_playwright
    import base64
    Z = [(int(z[-13:-9]), int(z[-8:-4]), zipfile.ZipFile(z)) for z in glob.glob(os.path.join(scans, "*.zip"))]; L = {"%s-%s" % (l["page"], l["rank"]): l for l in lines}
    os.makedirs(folder, exist_ok=True); last = [None, None]
    def image(p):
        if last[0] != p: last[:] = p, next((Image.open(io.BytesIO(z.read("p%04d.png" % p))).convert("L") for a, b, z in Z if a <= p <= b), None)
        return last[1]
    with sync_playwright() as p:
        ch = next((x for x in ("/usr/bin/google-chrome", "/snap/bin/chromium", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if os.path.exists(x)), None)
        b = p.chromium.launch(**({"executable_path": ch, "args": ["--no-sandbox"]} if ch else {})); g = b.new_page(viewport={"width": 1500, "height": 900})
        for kind in kinds:
            X = [x for x in out if x["kind"] == kind and x.get("id") in L]
            for n in range(0, len(X), 50):
                h = '<meta charset=utf8><style>body{margin:0;font:14px "DejaVu Sans"}.g{columns:2;column-gap:8px}.r{break-inside:avoid;border-bottom:2px solid #999}img{display:block;max-width:745px}b{color:#b00}i{color:#00a;font-style:normal;font-size:12px}</style><div class=g>'
                for x in X[n:n + 50]:
                    im = image(int(x["page"])); x0, y0, x1, y1 = L[x["id"]]["box"]; f = io.BytesIO(); src = ""
                    if im:
                        c = im.crop((max(0, x0 - 90), max(0, y0 - 9), min(im.width, x1 + 20), y1 + (75 if kind in ("cut", "gap") else 16))); c = c.resize((int(c.width * .56), int(c.height * .56)))
                        c.save(f, "JPEG", quality=78); src = "<img src='data:image/jpeg;base64,%s'>" % base64.b64encode(f.getvalue()).decode()
                    h += "<div class=r><i>%s</i>%s%s <b>%s → %s</b></div>" % (x["id"], src, html.escape(x["text"][:160]), html.escape(str(x["site"])[:80]), html.escape(" | ".join(str(q) for q in (x.get("read") or []))[:90]))
                g.set_content(h + "</div>"); g.screenshot(path=os.path.join(folder, "%s-%02d.png" % (kind, n // 50)), full_page=True)
            if X: print("sheets of", kind, (len(X) + 49) // 50)
        b.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lines", required=True); ap.add_argument("--site", default=ST.REPO); ap.add_argument("--pages", required=True)
    ap.add_argument("--scans"); ap.add_argument("--order", action="store_true"); ap.add_argument("--truth"); ap.add_argument("--sheets"); ap.add_argument("--kinds", default="resh,word,missing,twice,marks,order,dots,gap,alike,points,unclear"); ap.add_argument("--out", default="findings.json")
    a = ap.parse_args(); site = os.path.abspath(os.path.expanduser(a.site)); book = ST.Book(site); book.root = site
    lo, hi = (a.pages.split("-") * 2)[:2]; pages = [str(p) for p in range(int(lo), int(hi) + 1)]
    f = os.path.expanduser(a.lines); lines = json.load(gzip.open(f, "rt", encoding="utf-8") if f.endswith(".gz") else open(f, encoding="utf-8"))
    lines = [l for l in lines if int(lo) <= int(l["page"]) <= int(hi)]; print(len(lines), "lines")
    lack = {r: sum(not l["readers"].get(r) for l in lines) for r in READERS}; print("lines without a reading:", lack)
    V = vocabulary(book); out = words_check(book, lines, pages, V); print("words compared")
    out += twice_seen(text_checks(book, pages), book, lines) + points_check(book, pages)
    spans, W = place(book, lines, pages); print("lines placed")
    if a.scans: out += dots_check(book, lines, pages, os.path.expanduser(a.scans), W, spans)
    if a.order: out += order_check(book, lines, pages, spans)
    # the line of a finding made on the text alone
    import line_ends as LE
    for pg in pages:
        need = [x for x in out if x["page"] == pg and not x.get("id")]
        if not need or not spans.get(pg): continue
        pl = W.pages.get(pg) or LE.Placer(book.page(pg)); at = sorted((pl.w[s[0]]["a"], i) for i, s in spans[pg])
        for x in need: x["id"] = at[max(0, bisect.bisect_right(at, (x["at"], "~")) - 1)][1]
    rank = {k: n for n, k in enumerate("resh word missing twice marks order dots extra gap alike points unclear cut worn".split())}
    out.sort(key=lambda x: (rank[x["kind"]], int(x["page"]), x["at"]))
    json.dump(out, open(os.path.expanduser(a.out), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    if a.sheets and a.scans: sheets(out, lines, os.path.expanduser(a.scans), a.sheets, a.kinds.split(","))
    T = json.load(open(a.truth, encoding="utf-8")) if a.truth else {}; C = collections.defaultdict(list)
    for x in out: C[x["kind"]].append(x["id"])
    for k in rank:
        if C[k]: print("%-8s %5d findings on %5d lines%s" % (k, len(C[k]), len(set(C[k])), ", %d of them known errors" % len(set(C[k]) & set(T)) if T else ""))
    if T: print("known errors found: %d of %d" % (len({x["id"] for x in out} & set(T)), len(T)))


if __name__ == "__main__": main()
