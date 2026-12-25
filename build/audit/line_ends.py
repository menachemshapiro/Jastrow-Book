"""Where each scan line begins and ends in the site's text, placed by the trained readers.

linereview.site_lines() cuts the site's text into lines by the words stock Tesseract and the PDF's text layer saw.
They misread most of the Hebrew, so a word at a line's end often lands on the wrong line. Here each line is placed by
what the r6 models read on it (kraken_r6, tess_r6): the run of the page's words that best fits the reading. The text
always comes from the site; the readers only say where it starts and stops. An end is moved only when both readers,
each placed on its own, choose the same run.

  python3 build/audit/line_ends.py score   --lines lines.json --marks marks.jsonl --site DIR
  python3 build/audit/line_ends.py propose --lines lines.json --marks marks.jsonl --site DIR --out proposals.json

--lines  (.json or .json.gz) a list of line records {page, rank, kid, site, readers: {kraken_r6, tess_r6}, ...}
--marks  the Line Check page's marks, one JSON object a line, {id: "page-rank", data: {status, site, text, note}}
--site   a checkout holding data/ (the corrected site text: branch fixes-nov)
score    how often the placed ends match the lines a person has marked Right or Fixed (even and odd pages apart)
propose  the unmarked lines, each with a verdict: same (both readers, or one, end the line where it ends now), move
         (both agree on other ends), unsure; "swapped": the site has the two Hebrew words at the break in the
         wrong order; "clash": the line and its neighbour do not meet
split    Hebrew phrases the book breaks across two lines, joined and compared with the site's word order
Nothing is written but --out: marks, training files and the site's text are left alone."""
import argparse, collections, gzip, json, os, re, sys
from difflib import SequenceMatcher
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import linereview as LR  # noqa: E402
import sitetext as ST  # noqa: E402

CHUNK = re.compile(r"[^\s\u2014=]+")               # a word as compared: "—" and "=" part words even without a space
OPEN = "([{*\u201c\u2018\u221a\""                  # stands before the word it belongs to
READERS = ("kraken_r6", "tess_r6")
REACH = 5                                          # how far, in words, the ends are searched around the likely place


def letters(s): return "".join(c for c in LR.norm_word(s) if c.isalnum())


AB = re.compile(r"(\d+)\s?(?:\u1d43\u1d47|\u1d9c\u1d48|ab\b|cd\b)")     # the book's 130\u1d43\u1d47 is 130\u1d43; 130\u1d47 on the site
GLUED = re.compile(r"(?<=[\d\u1d43-\u1d9f])(?=[\u05d0-\u05ea])")       # "15\u1d48\u05d0": a folio run into the Hebrew after it


def words(s):
    s = GLUED.sub(" ", AB.sub(r"\1; \1", s))
    return [k for k in (letters(x) for x in CHUNK.findall(s)) if k]


def is_heb(k): return bool(LR.HEB_LETTER.search(k))


@lru_cache(None)
def sim(a, b):
    """likeness of two words, 0 where they are no pair"""
    if a == b: return 1.0
    if min(len(a), len(b)) < 3: return 0.0
    r = SequenceMatcher(None, a, b, autojunk=False).ratio()
    return r if r >= .6 else 0.0


class Placer:
    """one page of the site's text as words with their offsets, and the fit of a line's reading to them"""

    def __init__(self, page):
        self.p, self.w = page, []
        for t in page.tokens:
            if t["h2"]: continue
            for m in CHUNK.finditer(t["text"]):
                k = letters(m.group(0))
                if k: self.w.append({"k": k, "eid": t["eid"], "a": t["off"] + m.start(), "b": t["off"] + m.end()})
        self.at = collections.defaultdict(list)
        for i, w in enumerate(self.w): self.at[w["k"]].append(i)

    def starts_entry(self, i): return i == 0 or self.w[i]["eid"] != self.w[i - 1]["eid"]

    def fit(self, reading, hint=""):
        """the run of words that fits the reading: {i, j, head, tail, score}; head / tail: how many letters of the
        first / last word stand on this line when the book divides it. hint: the text now on the line, a weak guide"""
        T, r = self.w, words(reading)
        n = len(r)
        if not n: return None
        hy = reading.rstrip()[-1:] in "-\u2010"
        seeds = collections.Counter()
        for src, wt in ((r, 1.0), (words(hint), .5)):
            for q, k in enumerate(src):
                for i in self.at.get(k, ()):
                    for d in (-1, 0, 1): seeds[i - q + d] += wt * len(k) * (1 if d == 0 else .5)
        best = None
        for s0, _ in seeds.most_common(3):
            for i in range(max(0, s0 - REACH), min(len(T), s0 + REACH + 1)):
                for j in range(max(i, i + n - 5), min(len(T), i + n + 4)):
                    f = self._score(i, j, r, hy)
                    if best is None or f["score"] > best["score"]: best = f
        if best and not best["tail"] and best["j"] + 1 < len(T):
            # a lone sense or homonym number left at an entry's end ("v. X 3).") stands on this line, whether or not the
            # readers saw it: the next entry begins a line of its own
            x = best["j"] + 1
            if re.fullmatch(r"\d{1,2}|[ivx]{1,4}", T[x]["k"]) and not self.starts_entry(x) and (x + 1 == len(T) or self.starts_entry(x + 1)):
                best["j"] = x
        if best: best["score"] = round(best["score"] / (2 * sum(map(len, r))), 3)
        return best

    def _score(self, i, j, r, hy):
        S, n = [w["k"] for w in self.w[i:j + 1]], len(r)
        free, got, head, tail, rest, lost = list(range(n)), 0.0, None, None, [], []
        for a, k in enumerate(S):                                  # the same word, nearest first
            c = [b for b in free if r[b] == k]
            if c:
                b = min(c, key=lambda b: abs(b - a)); free.remove(b); got += 2 * len(k)
            else: rest.append(a)
        for a in rest:
            k, done = S[a], False
            first = a == 0 and j > i and not self.starts_entry(i)   # an entry's first word is never the end of a word
            last = a == len(S) - 1 and hy
            whole = [b for b in free if abs(a - b) <= REACH and sim(k, r[b]) >= .8
                     and not (first and b <= 1 and len(k) - len(r[b]) >= 2 and k.endswith(r[b]))
                     and not (last and b >= n - 2 and len(k) - len(r[b]) >= 2 and k.startswith(r[b]))]
            if not whole and first:
                for b in free:
                    m = len(r[b])
                    if b <= 1 and len(k) > m and (k.endswith(r[b]) or (m >= 4 and sim(k[-m:], r[b]) >= .7)):
                        got += 2 * m; free.remove(b); head = m; done = True; break
            if not whole and not done and last:
                for b in free:
                    m = len(r[b])
                    if b >= n - 2 and len(k) > m and (k.startswith(r[b]) or (m >= 4 and sim(k[:m], r[b]) >= .7)):
                        got += 2 * m; free.remove(b); tail = m; done = True; break
            if done: continue
            s, _, b = max(((sim(k, r[b]), -abs(b - a), b) for b in free if abs(a - b) <= REACH), default=(0, 0, 0))
            if s: free.remove(b); got += s * (len(k) + len(r[b]))
            else: lost.append(a)
        pen = sum(len(S[a]) + .5 for a in lost) + sum(len(r[b]) + .5 for b in free)
        pen += 12 * sum(self.starts_entry(x) for x in range(i + 1, j + 1))     # an entry always begins a line
        return {"score": got - pen, "i": i, "j": j, "head": head, "tail": tail, "lost": [i + a for a in lost]}

    def swapped(self, f):
        """the site has two Hebrew words at this line's break the other way round from the book: the line takes the
        second and not the first (line's end), or the first and not the second (line's start). -> (end, w1, w2) as
        the site has them, or None"""
        W, i, j, lost = self.w, f["i"], f["j"], set(f["lost"])
        def pair(x): return is_heb(W[x]["k"]) and is_heb(W[x + 1]["k"]) and W[x]["eid"] == W[x + 1]["eid"]
        if j - 1 >= i and j - 1 in lost and j not in lost and pair(j - 1): return ("end", W[j - 1]["k"], W[j]["k"])
        if i + 1 <= j and i + 1 in lost and i not in lost and pair(i): return ("start", W[i]["k"], W[i + 1]["k"])

    def letters_of(self, f):
        S = [w["k"] for w in self.w[f["i"]:f["j"] + 1]]
        if f["head"]: S[0] = S[0][-f["head"]:]
        if f["tail"]: S[-1] = S[-1][:f["tail"]]
        return S

    def _cut(self, w, n):
        """the offset after the n-th letter of a word (with its points)"""
        c = 0
        for o in range(w["a"], w["b"]):
            if letters(self.p.plain[o]):
                if c == n: return o
                c += 1
        return w["b"]

    def text(self, f, reading):
        """the site's text of the run, as the book prints the line"""
        P, i, j = self.p, f["i"], f["j"]
        A, B, rd = self.w[i], self.w[j], reading.strip()
        if f["head"]: a = self._cut(A, len(A["k"]) - f["head"])
        else:
            a, lo = A["a"], self.w[i - 1]["b"] if i else 0
            gap = P.plain[lo:a]
            m = re.search(r"[%s\s]*$" % re.escape(OPEN), gap)                  # brackets and "*" before the word
            while a > lo and a - lo > m.start() and P.plain[a - 1] in OPEN + " ": a -= 1
            if rd[:1] in "\u2014=" and rd[:1] in gap: a = lo + gap.rindex(rd[0])
        if f["tail"]: b, end = self._cut(B, f["tail"]), "-"
        else:
            b, end = B["b"], ""
            hi = self.w[j + 1]["a"] if j + 1 < len(self.w) else len(P.plain)
            gap = P.plain[b:hi]
            m = re.match(r"(?:\s*[^\w\s\u2014=%s]+)*" % re.escape(OPEN), gap)   # "X , v." keeps its comma
            b += m.end()
            if rd[-1:] in "\u2014=" and rd[-1:] in gap: b = B["b"] + gap.index(rd[-1]) + 1
        out = []
        for o in range(a, b):
            if o in P.bounds and out and not out[-1].isspace(): out.append(" ")
            c = P.plain[o]
            out.append(LR.RAISED.get(c, c) if "sup" in P.attrs[o][4] else c)
        s = re.sub(r"\s*=\s*", "=", re.sub(r"\s+", " ", "".join(out))).strip()
        if end: s = s.rstrip("-\u2010") + end                              # a word the site itself writes with a hyphen
        s = re.sub(r"\s+([,;:.)\]])", r"\1", s)
        return re.sub(r"\bi\.e\.", "i. e.", re.sub(r"\be\.g\.", "e. g.", s))


def ends_match(a, b):
    """no word missing or extra at either end (inside a line, and in the order of its Hebrew, differences pass)"""
    left, lone = list(range(len(b))), []
    for i, x in enumerate(a):
        c = [(x == b[j] or sim(x, b[j]), -abs(i - j), j) for j in left
             if x == b[j] or (sim(x, b[j]) >= .7 and abs(len(x) - len(b[j])) <= 1)]
        if c: left.remove(max(c)[2])
        else: lone.append(i)
    return not any(i < 1 or i >= len(a) - 1 for i in lone) and not any(j < 1 or j >= len(b) - 1 for j in left)


def load(f):
    """a JSON file, gzipped or not"""
    return json.load(gzip.open(f, "rt", encoding="utf-8") if f.endswith(".gz") else open(f, encoding="utf-8"))


def key(f): return f and (f["i"], f["j"], f["head"], f["tail"])


class Work:
    def __init__(self, a):
        self.book, self.pages = ST.Book(os.path.expanduser(a.site)), {}
        self.lines = {"%s-%s" % (r["page"], r["rank"]): r for r in load(a.lines)}
        self.marks = {}
        for l in open(a.marks) if a.marks else ():
            if l.startswith("{"):
                m = json.loads(l)
                if "data" in m: self.marks[m["id"]] = m["data"]

    def place(self, r, hint):
        pl = self.pages.get(r["page"])
        if pl is None: pl = self.pages[r["page"]] = Placer(self.book.page(r["page"]))
        return pl, [pl.fit(r["readers"].get(rd) or "", hint) for rd in READERS]


def score(W):
    for half in (0, 1, None):
        c = collections.Counter()
        for id_, d in W.marks.items():
            if d.get("status") not in ("ok", "fixed") or id_ not in W.lines: continue
            if half is not None and int(d["page"]) % 2 != half: continue
            truth = words(d.get("text") or d["site"])           # a line marked Right can carry an edit too
            if not truth: continue
            pl, (k, t) = W.place(W.lines[id_], d["site"])
            g = "right" if ends_match(words(d["site"]), truth) else "wrong"
            both = bool(k and t and key(k) == key(t))
            ok = bool(k) and ends_match(pl.letters_of(k), truth)
            c[g] += 1; c[g + " placed"] += ok; c[g + " both"] += both; c[g + " both placed"] += both and ok
        print({0: "even pages", 1: "odd pages", None: "all"}[half])
        for g, name in (("wrong", "ends were wrong"), ("right", "ends were right")):
            print("  %-16s %4d | kraken's placing right %4d | both readers agree %4d, right %4d" % (
                name, c[g], c[g + " placed"], c[g + " both"], c[g + " both placed"]))


def propose(W, out):
    recs = []
    for id_, r in W.lines.items():
        if (W.marks.get(id_) or {}).get("status"): continue
        pl, (k, t) = W.place(r, r["site"])
        rec = {"id": id_, "page": r["page"], "rank": r["rank"], "kid": r["kid"], "now": r["site"]}
        if k and t and key(k) == key(t):
            kr, tr = r["readers"]["kraken_r6"], r["readers"]["tess_r6"]
            L = pl.letters_of(k)
            rec.update(new=pl.text(k, kr), span=key(k), fit=[k["score"], t["score"]],
                       verdict="same" if ends_match(words(r["site"]), L) else "move",
                       votes=2, reads=[sorted(L) == sorted(words(x)) for x in (kr, tr)])
            sw = pl.swapped(k)
            if sw: rec["swapped"] = sw
        elif any(f and ends_match(words(r["site"]), pl.letters_of(f)) for f in (k, t)):
            f = next(f for f in (k, t) if f and ends_match(words(r["site"]), pl.letters_of(f)))
            rec.update(new=pl.text(f, r["readers"][READERS[0 if f is k else 1]]), span=key(f), verdict="same", votes=1)
        else:
            rec.update(verdict="unsure", options=[pl.text(f, r["readers"][n]) if f else "" for f, n in zip((k, t), READERS)])
        recs.append(rec)
    # neighbours: where the next line is here too, one line's end must be the next one's beginning
    by = {(x["page"], x["rank"]): x for x in recs if x.get("span")}
    c = collections.Counter(x["verdict"] for x in recs)
    for x in by.values():
        y = by.get((x["page"], x["rank"] + 1))
        if not y: continue
        (_, j, _, tl), (i, _, hd, _) = x["span"], y["span"]
        if tl or hd: ok = i == j and bool(tl) and bool(hd) and tl + hd == len(W.pages[x["page"]].w[j]["k"])
        else: ok = i == j + 1
        c["neighbours"] += 1; c["neighbours meet"] += ok
        if not ok: x["clash"] = y["id"]; y["clash"] = x["id"]
    c["swapped"] = sum(1 for x in recs if x.get("swapped"))
    c["move, clash with a neighbour"] = sum(1 for x in recs if x["verdict"] == "move" and x.get("clash"))
    json.dump(recs, open(out, "w"), ensure_ascii=False, indent=0)
    for k, v in c.items(): print("%-32s %d" % (k, v))
    return recs


def hebrew_run(reading, end):
    """the Hebrew words a reading ends (or begins) with, in reading order"""
    ws = [w for w in re.sub(r"[()\[\]\u2026]", " ", GLUED.sub(" ", reading)).split() if letters(w)]
    out = []
    for w in (reversed(ws) if end else ws):
        if not is_heb(letters(w)) or re.search("[A-Za-z0-9]", w): break
        out.append(letters(w))
    return out[::-1] if end else out


def split(W, out=None):
    """phrases the book breaks across two lines, read as one: the Hebrew that ends a line joined to the Hebrew that
    begins the next, and where the site has the same words in another order. A list of forms (words parted by commas,
    or a headword) is left out: the book prints those left to right, so the readers give them turned round"""
    recs, c = [], collections.Counter()
    for id_, r in W.lines.items():
        n = W.lines.get("%s-%d" % (r["page"], r["rank"] + 1))
        if not n: continue
        c["pairs of lines"] += 1
        hs = []
        for x in READERS:
            h = hebrew_run(r["readers"].get(x) or "", True)[-4:], hebrew_run(n["readers"].get(x) or "", False)[:4]
            if h[0] and h[1] and h not in hs: hs.append(h)
        if not hs: continue
        c["Hebrew on both sides of the break"] += 1
        T = W.pages.get(r["page"]) or W.pages.setdefault(r["page"], Placer(W.book.page(r["page"])))
        K = [w["k"] for w in T.w]
        if any(K[i:i + 2] == [a[-1], b[0]] for a, b in hs for i in range(len(K) - 1)):
            c["the site has them in this order"] += 1; continue
        hit = None
        for a, b in hs:                                             # the longest stretch round the break that fits
            for x in range(len(a), 0, -1):
                for y in range(len(b), 0, -1):
                    k = sorted(a[-x:] + b[:y])
                    i = next((i for i in range(len(K) - x - y + 1) if sorted(K[i:i + x + y]) == k), None)
                    if i is not None and (hit is None or x + y > hit[0]): hit = (x + y, i, a[-x:], b[:y])
        if not hit: c["not found on the site as read"] += 1; continue
        w = T.w[hit[1]:hit[1] + hit[0]]
        site = T.p.plain[w[0]["a"]:w[-1]["b"]]
        if w[0]["eid"] != w[-1]["eid"] or "," in site or any("hw" in T.p.attrs[x["a"]][4] for x in w):
            c["a list of forms, or two entries"] += 1; continue
        c["in another order on the site"] += 1
        recs.append({"id": id_, "next": n["page"] + "-" + str(n["rank"]), "book": hit[2:], "eid": w[0]["eid"], "site": site})
    for k, v in c.items(): print("%-36s %d" % (k, v))
    for x in recs: print(x["id"], "| book:", " ".join(x["book"][0]), "/", " ".join(x["book"][1]), "| site:", x["site"])
    if out: json.dump(recs, open(out, "w"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("score", "propose", "split"))
    ap.add_argument("--lines", required=True); ap.add_argument("--marks"); ap.add_argument("--site", default=ST.REPO)
    ap.add_argument("--out", default="proposals.json")
    a = ap.parse_args()
    W = Work(a)
    score(W) if a.what == "score" else split(W, a.out) if a.what == "split" else propose(W, a.out)
