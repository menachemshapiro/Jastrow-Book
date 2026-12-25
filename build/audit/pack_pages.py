"""The scan pages as small black-and-white images, to send to a Claude chat: it can then look at any line of them.

  python3 build/audit/pack_pages.py --pages 1-300 --out DIR

Reads work/audit/pages/pNNNN/page.png (the straightened page the audit made; the lines' boxes are in its coordinates)
and writes DIR/pAAAA-BBBB.zip, fifty pages to a file, each page one bit a pixel at its full size. A zip that is
there already is left alone. Changes nothing in work/."""
import argparse, io, json, os, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import paths  # noqa: E402
import pack_lines as PL  # noqa: E402

STEP = 50


def one(d):
    """the page as a one-bit PNG, cut at the darkness the audit found for it"""
    from PIL import Image
    thr, f = 128, os.path.join(d, "scan.json")
    if os.path.exists(f): thr = json.load(open(f, encoding="utf-8")).get("layout", {}).get("thr") or 128
    im = Image.open(os.path.join(d, "page.png")).convert("L").point(lambda v: 255 if v >= thr else 0).convert("1")
    b = io.BytesIO(); im.save(b, "PNG")
    return b.getvalue()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pages", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    want, out = sorted(PL.wanted(a.pages)), os.path.expanduser(a.out)
    os.makedirs(out, exist_ok=True)
    groups, missing = {}, []
    for p in want: groups.setdefault((p - 1) // STEP, []).append(p)
    for g, ps in sorted(groups.items()):
        z = os.path.join(out, "p%04d-%04d.zip" % (ps[0], ps[-1]))
        if os.path.exists(z): print("%s: there already" % os.path.basename(z)); continue
        n = 0
        with zipfile.ZipFile(z + ".part", "w", zipfile.ZIP_STORED) as o:
            for p in ps:
                d = os.path.join(PL.PAGES, "p%04d" % p)
                if not os.path.exists(os.path.join(d, "page.png")): missing.append(p); continue
                o.writestr("p%04d.png" % p, one(d)); n += 1
        if n: os.replace(z + ".part", z); print("%s: %d pages, %.1f MB" % (os.path.basename(z), n, os.path.getsize(z) / 1e6), flush=True)
        else: os.remove(z + ".part")
    if missing: print("no image in work/ for page(s): " + ", ".join(map(str, missing)))
