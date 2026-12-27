#!/usr/bin/env python3
"""The lines that no reader may ever learn from: the 1903 book's own misprints (there the picture and the right text differ),
and the lines left out by hand because their place in the text is still open.

  python3 build/audit/misprints.py [LABELS.json.gz]     what is on the list; with a labels file: how many of its lines are on it

The lists are in Jastrow-Notes, line-ends/: book_misprints.json (the one list of misprints, all of them, whatever the
user answered), p300/leave_out_r7.json and p600/leave_out.json. Every way to a training file asks here: labels.py and
r7_sets.py (kraken r7), kraken_prep.py export (kraken r6 and, through it, tess_lines.py for Tesseract), train_ocr.py
(the first Tesseract training). If the list cannot be found they stop; they do not train without it.
JASTROW_MISPRINTS: another folder with the three files."""
import gzip, json, os, sys

HOME = os.environ.get("JASTROW_HOME") or os.path.expanduser("~/jastrow")
DIR = os.environ.get("JASTROW_MISPRINTS") or os.path.join(HOME, "Jastrow-Notes", "line-ends")
FILES = ("book_misprints.json", os.path.join("p300", "leave_out_r7.json"), os.path.join("p600", "leave_out.json"))


def _read(f):
    p = os.path.join(DIR, f)
    if not os.path.exists(p):
        sys.exit("STOPPED: the list of the book's misprints is not there (%s), and nothing is trained without it.\n"
                 "  cd %s && git pull" % (p, os.path.join(HOME, "Jastrow-Notes")))
    return json.load(open(p, encoding="utf-8"))


def items(): return _read(FILES[0])["items"]


def lines():
    """{"page-rank"} of every line kept out"""
    out = {l for x in items() for l in x["lines"]}
    for f in FILES[1:]: out |= set(_read(f))
    return out


def unplaced(lo=1, hi=99999):
    """misprints whose line is not known yet, on these pages"""
    return [x for x in items() if not x["lines"] and lo <= int(x["page"]) <= hi]


def entries():
    """{(page, entry)} of the misprints whose entry is known; pages: {page} of all others, for a reader that has no line numbers"""
    return {(str(x["page"]), x["entry"]) for x in items() if x.get("entry")}


if __name__ == "__main__":
    bad = lines(); print("%d misprints of the book; %d lines kept out of every training, with those left out by hand; %d misprints without a line yet: pp. %s"
                         % (len(items()), len(bad), len(unplaced()), ", ".join(str(x["page"]) for x in unplaced())))
    for f in sys.argv[1:]:
        ids = [v["id"] for p in json.load(gzip.open(f, "rt", encoding="utf-8")).values() for v in p.values()]
        print("%s: %d lines, %d of them on the list%s" % (f, len(ids), sum(i in bad for i in ids), " (r7_sets.py leaves them out)" if any(i in bad for i in ids) else ""))
