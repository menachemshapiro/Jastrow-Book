"""One small file with every line's readings, to upload to a Claude chat in place of the 600 per-page files.

Run it on the computer that has work/, in kraken's environment (it uses kraken's bidi code):
  source ~/jastrow/kraken-venv/bin/activate
  python3 build/audit/pack_lines.py --out ~/Downloads/jastrow-lines-all.json.gz
  python3 build/audit/pack_lines.py --crops proposals.json --out ~/Downloads/jastrow-crops.zip     # later, if asked

Reads  work/audit/lines/b*/lines.json (the site's text of each line, stock readers, boxes, flags) and, for each page,
       work/audit/pages/pNNNN/kraken_r6.xml and tess_line_r6.json (the trained readings).
Writes a list of line records {page, rank, kid, box, col, eids, flags, run, site, readers}, gzipped, that line_ends.py
reads as it is. With --crops: the scan images of the lines a proposals file leaves open (not "same" with both
readers reading every word), named page-rank.jpg. Changes nothing in work/."""
import argparse, glob, gzip, json, os, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import paths  # noqa: E402
import linereview as LR  # noqa: E402

LINES, PAGES = os.path.join(paths.WORK, "audit", "lines"), os.path.join(paths.WORK, "audit", "pages")
KEEP = ("page", "rank", "kid", "box", "col", "eids", "flags", "site")
STOCK = ("tesseract", "pdf")                       # of the readers in lines.json, those worth sending


def wanted(spec):
    """'1-300,310' as a set of page numbers; nothing given: every page"""
    if not spec: return None
    out = set()
    for part in spec.split(","):
        lo, _, hi = part.partition("-"); out |= set(range(int(lo), int(hi or lo) + 1))
    return out


def batches():
    for f in sorted(glob.glob(os.path.join(LINES, "b[0-9]*", "lines.json"))):
        d = json.load(open(f, encoding="utf-8"))
        yield os.path.basename(os.path.dirname(f)), f, d["lines"] if isinstance(d, dict) else d


def pack(out, pages=None):
    from kraken.lib.bidi import get_display
    logical = lambda v: get_display(v, base_dir="L") if v.strip() else ""     # as tess_lines.logical
    pg, recs, missing, blank = {}, [], set(), {"kraken_r6": 0, "tess_r6": 0}
    for b, f, L in batches():
        print("%s: %d lines" % (f, len(L)))
        for r in L:
            p = str(r["page"])
            if pages and int(p) not in pages: continue
            if p not in pg:
                d, k, t = os.path.join(PAGES, "p%04d" % int(p)), {}, {}
                x, j = os.path.join(d, "kraken_r6.xml"), os.path.join(d, "tess_line_r6.json")
                if os.path.exists(x): k = {n["id"]: n["kraken"] for n in LR.kraken_lines(x)}
                else: missing.add(x)
                if os.path.exists(j): t = json.load(open(j, encoding="utf-8"))["lines"]
                else: missing.add(j)
                pg[p] = k, t
            q = {n: r.get(n) for n in KEEP}
            q.update(page=p, run=b, readers={n: r["readers"].get(n) or "" for n in STOCK})
            q["readers"]["kraken_r6"] = pg[p][0].get(r["kid"]) or ""
            q["readers"]["tess_r6"] = logical(pg[p][1].get(r["kid"]) or "")
            for n in blank: blank[n] += not q["readers"][n].strip()
            recs.append(q)
    with gzip.open(out, "wt", encoding="utf-8") as o: json.dump(recs, o, ensure_ascii=False)
    print("%d lines of %d pages; no kraken_r6 reading: %d, no tess_r6 reading: %d" % (
        len(recs), len(pg), blank["kraken_r6"], blank["tess_r6"]))
    if missing: print("%d page files not found, the first: %s" % (len(missing), sorted(missing)[0]))


def crops(prop, out):
    want = {p["id"] for p in json.load(open(prop, encoding="utf-8"))
            if not (p["verdict"] == "same" and p.get("votes") == 2 and all(p["reads"]))}
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for b, f, L in batches():
            for r in L:
                i = "%s-%s" % (r["page"], r["rank"])
                im = os.path.join(os.path.dirname(f), r.get("img") or "")
                if i in want and r.get("img") and os.path.exists(im): z.write(im, i + ".jpg"); want.discard(i); n += 1
    print("%d images; not found: %d" % (n, len(want)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True); ap.add_argument("--crops", metavar="PROPOSALS")
    ap.add_argument("--pages", help="only these pages, e.g. 301-600 (default: all)")
    a = ap.parse_args()
    out = os.path.expanduser(a.out)
    crops(os.path.expanduser(a.crops), out) if a.crops else pack(out, wanted(a.pages))
    print("%s: %.1f MB" % (out, os.path.getsize(out) / 1e6))
