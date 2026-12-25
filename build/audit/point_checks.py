#!/usr/bin/env python3
"""Pointing that cannot be right in itself, over the whole site. No scan and no OCR needed.

  python3 build/audit/point_checks.py --site DIR [--out FILE]

Counts two vowels on one letter, a vowel written twice, a dagesh in א ח ע (nearly always a ה read as ח), a pointed ש
without its dot, a vowel under a final letter, and a holam on the letter before its vav (the book prints it on the
vav). The book often points only part of a word, so a letter without a vowel is not counted. Changes nothing."""
import argparse, collections, html, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import sitetext as ST  # noqa: E402

V, DAGESH, SH = "\u05b0-\u05bb\u05c7", "\u05bc", "\u05c1\u05c2"
ALL = "\u05b0-\u05bd\u05bf\u05c1\u05c2\u05c7"
WORD = re.compile("[א-ת%s][א-ת%s'׳\"״]*" % (ALL, ALL))
HOLAM = "holam before its vav"


def faults(w):
    u, out = [(m[1], m[2]) for m in re.finditer("([א-ת])([%s]*)" % ALL, w)], set()
    for k, (c, p) in enumerate(u):
        v = re.findall("[%s]" % V, p)
        if len(set(v)) > 1: out.add("two vowels on one letter")
        elif len(v) > 1: out.add("a point twice")
        if DAGESH in p and c in "אחע": out.add("dagesh in " + c)
        if c == "ש" and v and not re.search("[%s]" % SH, p): out.add("shin without its dot")
        if c in "םןץף" and v: out.add("vowel under a final letter")
        if "\u05b9" in p and c != "ו" and k + 1 < len(u) and u[k + 1] == ("ו", ""): out.add(HOLAM)
    return out


def holam_fixed(w):
    """the holam moved from the letter before a bare vav to the vav"""
    return re.sub("\u05b9([%s]*)ו(?![%s])" % (ALL, ALL), lambda m: m[1] + "ו\u05b9", w)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", default=ST.REPO); ap.add_argument("--out")
    a = ap.parse_args()
    B, C, rows, n = ST.Book(os.path.abspath(os.path.expanduser(a.site))), collections.Counter(), [], 0
    for p in B.body_pages():
        t = re.sub(r"<sup>.*?</sup>", "", B.html(str(p)))
        ents = [(m.start(), m[1]) for m in re.finditer(r'<div class="e" id="([^"]+)"', t)]
        for m in re.finditer(r">([^<]+)", t):
            for w in WORD.findall(html.unescape(m[1])):
                if not re.search("[%s]" % V, w): continue
                n += 1
                for f in sorted(faults(w)):
                    C[f] += 1
                    r = {"page": int(p), "entry": next((e for s, e in reversed(ents) if s < m.start()), "-"), "word": w, "why": f}
                    if f == HOLAM: r["new"] = holam_fixed(w)
                    rows.append(r)
    print("%d pointed words" % n)
    for f, k in C.most_common(): print("%5d  %s" % (k, f))
    if a.out: json.dump(rows, open(os.path.expanduser(a.out), "w"), ensure_ascii=False, indent=0)
