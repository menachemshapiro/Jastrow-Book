#!/usr/bin/env python3
"""The training labels of whole pages, from the corrected site: what stands on each scan line, from left to right as printed.

  python3 build/audit/labels.py --lines lines-1-300.json.gz --site DIR --pages 1-300 --findings findings.json \\
          [--leave-out lines.json] --out labels.json.gz

--site       a checkout with the approved corrections in it (data/)
--findings   check_pages.py's findings on that same site: lines with an open difference are left out
--leave-out  a JSON list of line ids more. The misprints of the 1903 book (the site is right there and the picture is not)
             and the lines left out by hand are always left out: misprints.py

A line's place in the text is taken only where both r6 readers, each on its own, chose the same run of words. The order
of the letters is not computed by rule: each page is laid out in a browser with the site's own markup, and the letters
are taken by where they stand. So comma lists, brackets and dots come out as the site shows them, and since the round
of 25 Dec that is the order of the book. A row of dots has the book's number, "=" stands without spaces, a divided word
has its hyphen, folio letters are raised.

Each label comes twice: t (letters and punctuation, as r6 was trained) and p (with the vowel points of the site; a point
stands before its letter, since the whole word is turned round). w: how often the line goes into the training set; lines
where a reader took one of two look-alike letters for the other (above all dalet and resh) go in three times.
train_r7.sh turns this into kraken's PAGE XML. Pages 151-160 and the Greek test lines are left out there."""
import argparse, collections, contextlib, gzip, io, json, os, re, sys, tempfile, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import sitetext as ST  # noqa: E402
import line_ends as LE  # noqa: E402
import linereview as LR  # noqa: E402

POINT = re.compile("[\u0591-\u05bd\u05bf\u05c1\u05c2\u05c7]")
SWAP = dict(zip("()[]", ")(]["))
JS = """()=>{const a=document.getElementById('a'),w=document.createTreeWalker(a,NodeFilter.SHOW_TEXT);let n;const X=[],R=[];const r=document.createRange();
while(n=w.nextNode()){let e=n.parentElement;while(e&&e!==a&&getComputedStyle(e).direction==='ltr'&&!e.hasAttribute('dir')&&!e.classList.contains('h'))e=e.parentElement;
const rtl=getComputedStyle(n.parentElement).direction==='rtl'?1:0;for(let i=0;i<n.data.length;i++){r.setStart(n,i);r.setEnd(n,i+1);const q=r.getClientRects();const z=q.length?q[0]:null;X.push(z?Math.round((z.left+z.right)*5)/10:null);R.push(rtl)}}return [X,R]}"""
CSS = ("#a,#a *{white-space:pre!important;float:none!important;position:static!important;visibility:visible!important}#a p,#a span,#a a,#a i,#a b,#a sup"
       "{display:inline!important}#a div.e{display:block!important}#a{columns:1!important;font-size:20px}")


def run_of(pl, sp, reading):
    """where the line's text begins and ends on the page, as line_ends.Placer.text() cuts it, and what is added at its end"""
    P, (i, j, head, tail) = pl.p, sp
    A, B, rd = pl.w[i], pl.w[j], reading.strip()
    if head: a = pl._cut(A, len(A["k"]) - head)
    else:
        a, lo = A["a"], pl.w[i - 1]["b"] if i else 0
        gap = P.plain[lo:a]; m = re.search(r"[%s\s]*$" % re.escape(LE.OPEN), gap)
        while a > lo and a - lo > m.start() and P.plain[a - 1] in LE.OPEN + " ": a -= 1
        d = re.search(r"(?:\u2026|\.{2,})\s*$", P.plain[lo:a])                  # a row of dots that opens the line
        if d and re.match(r"\W*\.\.", rd): a = lo + d.start()
        if rd[:1] in "\u2014=" and rd[:1] in gap: a = lo + gap.rindex(rd[0])
        m = re.match(r"[(\[]=", rd)                                           # "(=" opens the line
        if m and re.search(r"[(\[]\s*=\s*$", gap): a = lo + re.search(r"[(\[]\s*=\s*$", gap).start()
    if tail: return a, pl._cut(B, tail), "-"
    b = B["b"]; hi = pl.w[j + 1]["a"] if j + 1 < len(pl.w) else len(P.plain); gap = P.plain[b:hi]
    m = re.match(r"(?:\s*[^\w\s\u2014=%s]+)*" % re.escape(LE.OPEN), gap); e = b + m.end()
    d = re.search(r"\s*(?:\u2026|\.{2,})\s*$", P.plain[b:e])
    if d and P.plain[b:e].strip(" .\u2026)],;:") == "" and not re.search(r"\.\.\W*$", rd) and d.start() >= 0 and b + d.start() > b: e = b + d.start()
    if rd[-1:] in "\u2014=" and rd[-1:] in gap: e = b + gap.index(rd[-1]) + 1
    return a, e, ""


def label(P, a, b, end, X, R, points):
    """the characters a..b of a page from left to right"""
    T, cl = P.plain, []                                         # clusters: a letter with its points
    for o in range(a, b):
        c = T[o]
        if o in P.bounds and cl and cl[-1][1].strip(): cl.append([cl[-1][0] + .01, " ", 0])
        if unicodedata.combining(c):
            if cl and (points or not POINT.match(c)): cl[-1][1] += c
            continue
        if X[o] is None and not c.isspace(): return None
        nx = T[o + 1:b].lstrip()
        if c.isspace() and re.match(r"[,;:)\]]|\.(?!\.)", nx): continue        # the site's space before a comma
        if c.isspace() and (nx[:1] == "=" or (T[a:o].rstrip()[-1:] == "=")): continue
        if c.isspace() and cl and not cl[-1][1].strip(): continue
        if "sup" in P.attrs[o][4]: c = LR.RAISED.get(c, c)
        if c == "\u2026": c = "..."
        if R[o]: c = SWAP.get(c, c)
        cl.append([X[o] if X[o] is not None else (cl[-1][0] + .01 if cl else 0), c, R[o]])
    cl = [x for _, x in sorted(enumerate(cl), key=lambda q: (q[1][0], q[0]))]
    s = "".join(unicodedata.normalize("NFD", c)[::-1] if r and len(c) > 1 and c != "..." else unicodedata.normalize("NFD", c) for _, c, r in cl)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r" (?=[,;:)\]])", "", s)                         # the space that follows a Hebrew word at the line's start, drawn before its comma
    s = re.sub(r"\bi\.e\.", "i. e.", re.sub(r"\be\.g\.", "e. g.", s))
    return (s.rstrip("-\u2010") + end) if end else s


ALIKE = [set(x) for x in "דר הח וז בכ גנ וי סם טמ נכ חת".split()]


def as_printed(t, readers):
    """the few things the Sefaria site writes otherwise than the book all through, where both readers see the book's way:
    "12\u1d43; 12\u1d47" for 12\u1d43\u1d47, and Kidd., Nidd., Gitt. for Kid., Nid., Git. None if they do not agree: the line is left out"""
    for m in list(re.finditer(r"(\d+)\u1d43; \1\u1d47", t)):
        see = [bool(re.search(m[1] + r"\s?(?:\u1d43,? ?\u1d47|ab)", r)) for r in readers]
        if all(see): t = t.replace(m[0], m[1] + "\u1d43\u1d47")
        elif any(see): return None
    for a, b in (("Kidd.", "Kid."), ("Nidd.", "Nid."), ("Gitt.", "Git.")):
        if a in t:
            see = [b in r and a not in r for r in readers]
            if all(see): t = t.replace(a, b)
            elif any(see): return None
    return t


def same_as_user(t, u):
    """has the label the characters of the text the user checked (points, spaces and brackets apart)?"""
    k = lambda x: collections.Counter(c for c in unicodedata.normalize("NFD", POINT.sub("", x)).replace("\u2026", "...") if not c.isspace() and c not in "().,[]-\u2014\u2010\"'\u05f3\u05f4\u2019\u2018\u201c\u201d")
    return k(t) == k(u)


def weight(text, readers):
    """3 where a reader has a word of this line with one look-alike letter changed"""
    S = set(LE.words(text))
    for r in readers:
        for w in LE.words(r or ""):
            if w in S or not LE.is_heb(w): continue
            for k in S:
                if len(k) == len(w) and LE.is_heb(k):
                    d = [(x, y) for x, y in zip(k, w) if x != y]
                    if len(d) == 1 and set(d[0]) in ALIKE: return 3
    return 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lines", required=True); ap.add_argument("--site", default=ST.REPO); ap.add_argument("--pages", required=True)
    ap.add_argument("--findings", required=True); ap.add_argument("--leave-out"); ap.add_argument("--marks", help="the user's checked lines (marks_*.jsonl): a line his text does not agree with is left out"); ap.add_argument("--out", default="labels.json.gz")
    a = ap.parse_args(); site = os.path.abspath(os.path.expanduser(a.site)); book = ST.Book(site)
    lo, hi = (int(x) for x in (a.pages.split("-") * 2)[:2])
    lines = [l for l in LE.load(os.path.expanduser(a.lines)) if lo <= int(l["page"]) <= hi]
    L = {"%s-%s" % (l["page"], l["rank"]): l for l in lines}
    W = LE.Work.__new__(LE.Work); W.book, W.pages, W.marks, W.lines = book, {}, {}, {i: dict(l, site=l.get("site") or "") for i, l in L.items()}
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f, contextlib.redirect_stdout(io.StringIO()): recs = LE.propose(W, f.name)
    why = collections.Counter(); bad = set(json.load(open(a.leave_out))) if a.leave_out else set()
    import misprints; bad |= misprints.lines()          # always: the book's own misprints and what is left out by hand
    for x in misprints.unplaced(lo, hi): sys.exit("STOPPED: a misprint on p. %s has no line yet (%s): add it in book_misprints.json first" % (x["page"], x["book"]))
    # a finding shuts its line out; but a headword neither reader saw whole was cut off in the picture, and widen_lines.py mends that
    for x in json.load(open(os.path.expanduser(a.findings), encoding="utf-8")):
        if x["kind"] in ("points", "worn", "alike"): continue
        P = W.pages[x["page"]].p if x["page"] in W.pages else book.page(x["page"])
        if x["kind"] in ("unclear", "cut", "extra") and "hw" in P.attrs[min(x["at"], len(P.attrs) - 1)][4]: continue
        if x.get("id"): bad.add(x["id"])
    U = {}
    for x in open(os.path.expanduser(a.marks), encoding="utf-8") if a.marks else ():
        x = json.loads(x); d = x["data"]
        if d.get("status") in ("ok", "fixed"): U[x["id"]] = d.get("text") or d["site"]
        elif d.get("status"): bad.add(x["id"])
    from playwright.sync_api import sync_playwright
    css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", open(os.path.join(site, "index.html"), encoding="utf-8").read(), re.S))
    out = collections.defaultdict(dict); by = collections.defaultdict(list)
    for r in recs: by[str(r["page"])].append(r)
    with sync_playwright() as p:
        ch = next((x for x in ("/usr/bin/google-chrome",) if os.path.exists(x)), None)
        b = p.chromium.launch(**({"executable_path": ch, "args": ["--no-sandbox"]} if ch else {})); g = b.new_page()
        g.set_content("<style>" + css + "</style><style>" + CSS + "</style><div id=a class=cols></div>")
        for pg in sorted(by, key=int):
            pl = W.pages[pg]; g.evaluate("h=>document.getElementById('a').innerHTML=h", pl.p.html); X, R = g.evaluate(JS)
            if len(X) != len(pl.p.plain): why["page text differs, whole page out"] += 1; print("p.", pg, len(X), len(pl.p.plain)); continue
            for r in by[pg]:
                i, l = r["id"], L[r["id"]]
                if i in bad: why["open difference, or left out by hand"] += 1; continue
                if r.get("votes") != 2 or r.get("clash") or r.get("swapped"): why["the two readers do not place it alike"] += 1; continue
                x, y, end = run_of(pl, r["span"], l["readers"]["kraken_r6"])
                t, q = (label(pl.p, x, y, end, X, R, z) for z in (False, True))
                if not t: why["no place found"] += 1; continue
                rds = [l["readers"].get(z) or "" for z in ("kraken_r6", "tess_r6")]; t, q = as_printed(t, rds), as_printed(q, rds)
                if t is None or q is None: why["a folio or a name the readers see otherwise"] += 1; continue
                if i in U and not same_as_user(t, U[i]): why["the user's own text is another"] += 1; continue
                out[pg][l["kid"]] = {"id": i, "t": t, "p": q, "w": weight(pl.p.plain[x:y], l["readers"].values())}
        b.close()
    with gzip.open(os.path.expanduser(a.out), "wt", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False)
    n = sum(map(len, out.values())); print("%d lines with a label, %d of them three times; left out:" % (n, sum(x["w"] > 1 for v in out.values() for x in v.values())), dict(why))


if __name__ == "__main__": main()
