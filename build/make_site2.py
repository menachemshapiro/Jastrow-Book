#!/usr/bin/env python3
"""Turn pages_all.json + entries.json into site data: page chunks, page index, headword index."""
import json, re, os, sys

SRC, OUT = sys.argv[1], sys.argv[2]
CHUNK = 10
os.makedirs(os.path.join(OUT, "data"), exist_ok=True)

pages = json.load(open(os.path.join(SRC, "pages_all.json")))["pages"]
BREAKS = json.load(open(os.environ["BREAKS"])) if os.environ.get("BREAKS") else {}
MIDB = {k: v for k, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mid_breaks.json"))).items() if not k.startswith("_")}

TITLE1 = """<div class="tp">
<div class="tp-a">A DICTIONARY</div>
<div class="tp-b">OF THE TARGUMIM, THE TALMUD BABLI<br>AND YERUSHALMI, AND THE MIDRASHIC<br>LITERATURE</div>
<div class="tp-c">COMPILED BY</div>
<div class="tp-d">MARCUS JASTROW, <span class="sc">Ph. D. Litt. D.</span></div>
<div class="tp-e">WITH AN INDEX OF SCRIPTURAL QUOTATIONS</div>
<div class="tp-ded"><span class="tp-to">TO</span><span class="tp-wife">MY WIFE</span><span class="tp-love">IN LOVE AND GRATITUDE</span></div>
<img class="tp-emb" src="emblem.png" alt="Printer\u2019s mark of W. Drugulin, Leipzig">
<div class="tp-pr">W. DRUGULIN, ORIENTAL PRINTER, LEIPZIG (GERMANY).</div>
<div class="tp-pub"><div><span>LONDON, W.C.: LUZAC &amp; Co.</span><small>46, GREAT RUSSELL STREET</small></div><div><span>NEW YORK: G. P. PUTNAM\u2019S SONS</span><small>27 W. 23d STREET</small></div></div>
<div class="tp-yr">1903</div>
</div>"""
TITLE2 = """<div class="tp tp2">
<div class="tp-a">A DICTIONARY</div>
<div class="tp-b">OF THE TARGUMIM, THE TALMUD BABLI<br>AND YERUSHALMI, AND THE MIDRASHIC<br>LITERATURE</div>
<div class="tp-c">COMPILED BY</div>
<div class="tp-d">MARCUS JASTROW, <span class="sc">Ph. D. Litt. D.</span></div>
<div class="tp-e">WITH AN INDEX OF SCRIPTURAL QUOTATIONS</div>
<div class="tp-vol">VOLUME II:</div>
<div class="tp-let" lang="he" dir="rtl">\u05dc\u2014\u05ea</div>
<div class="tp-pub"><div><span>LONDON, W.C.: LUZAC &amp; Co.</span><small>46, GREAT RUSSELL STREET</small></div><div><span>NEW YORK: G. P. PUTNAM\u2019S SONS</span><small>27 W. 23d STREET</small></div></div>
<div class="tp-yr">1903</div>
</div>"""
FOOTNOTES = {
    "v": '<div class="fns"><p class="fn"><sup>1</sup> For these Aramaic elements the traditional (though admittedly incorrect) term Chaldaic (Ch., ch.) is retained in the Dictionary, wherever the designation is required for distinction from the corresponding Hebrew forms.</p></div>',
    "vi": '<div class="fns"><p class="fn"><sup>1</sup> The attempt to make biliteral roots the basis for radical definitions of stems was found too cumbersome and too much subject to misunderstanding, and was therefore abandoned with the beginning of the third letter of the alphabet.</p></div>',
}
FOOTNOTES.update({
    "vii": '<div class="fns"><p class="fn"><sup>1</sup> In fact where Pesaḥim 50<sup>b</sup> has תגרי סימטא, Tosefta Biccurim end, in Mss. Erfurt and Vienna, reads תגרי שמיטה, which is obviously a corruption of שימטה, the pure Hebrew form for the Aramaic סימטא.</p></div>',
    "viii": '<div class="fns"><p class="fn"><sup>1</sup> That Arukh ed. Kohut and Buber in Lam. R. read אספריתא, with ת for ס, cannot be taken into consideration in view of the numerous evidences in favor of אספריסא.</p><p class="fn"><sup>2</sup> Compare Targum I Chronicles V, 12, ברם מלכותא, ‘a portion of the kingdom’ and the particle ברם ‘besides’, and B’rakhoth 39<sup>a</sup> פרמינהו פרימי, ‘he chopped them into pieces.’</p></div>',
    "ix": '<div class="fns"><p class="fn"><sup>1</sup> See Dictionary s. v. טצהר for an explanation of the misinterpretation which the word has suffered at the hands of commentators.</p></div>',
    "x": '<div class="fns"><p class="fn"><sup>1</sup> This אפרכסת has nothing in common with ארפכס (ἅρπαξ = ὑδράρπαξ, ἁρπάγιον), ‘the waterclock’, which appears in Gen. R. s. 4. In Kelim XIV, 6, and XXX, 4, where a metal <i>harpax</i> and a glass <i>harpax</i> are respectively mentioned, the Arukh has preserved the correct reading ארפכס, where the editions have אפרכס. The latter reading has misled the commentators into identifying the word with אפרכסת, and it forced Maimonides, who realized the difficulty of a ‘glass hopper’, to assume the meaning of a hopper-shaped vessel, a funnel.</p></div>',
    "xi": '<div class="fns"><p class="fn"><sup>1</sup> See Jastrow, Transposed Stems, Drugulin, Leipzig 1891, and the Dictionary under the respective words.</p></div>',
})
FIXES = {
    "vii": [("dialectically = <sup>1</sup>שמט,", "dialectically = שמט<sup>1</sup>,")],
    "xi": [("contracted forms לשישית and שלשושית.</p>", "contracted forms לשישית and שלשושית.<sup>1</sup></p>")],
    "xiii": [('<p class="fm">Philadelphia, May, 1903.MARCUS JASTROW</p>', '<p class="fm sig"><span>Philadelphia, May, 1903.</span><span>MARCUS JASTROW</span></p>')],
}
# binyan names lost in Sefaria's data ("*." etc.), read from the 1903 scans; in page order
BINYAN = {"114": "*Pi.", "142": "*Hif.", "148": "*Ithpe.", "151": "*Hif.", "153": "*Ithpe.", "154": "*Nif.", "155": "*Af.",
  "161": "*Pa.", "162": "*Polel", "173": "*Hif.", "191": "*Af.", "208": "*Af.", "210": "*Polel", "251": "*Hof.", "285": "*Af.",
  "331": "*Hif.", "382": "*Hif.", "430": "[Af.", "478": "*Ithpa.", "479": "[Pi.", "498": "*Hof.", "506": "[Pa.", "546": "*Af.",
  "576": "*Pa.", "586": "*Pu.", "646": "*Pi.", "683": "*Pa.", "738": "*Ithpol.", "875": "*Hof.", "879": "*Ithpe.", "932": "*Hif.",
  "992": "*Hithpa.", "1042": "*Pi.", "1045": "*Af.", "1056": "[Hif.", "1089": "*Palp.", "1208": "*Hif.", "1272": "*Polel",
  "1301": "*Af.", "1316": "[Nif.", "1375": "*Hithpa.", "1441": "Pa.", "1479": "[Hif.", "1488": "*Ithpe.", "1493": "*Hithpa.",
  "1501": "*Ithpe.", "1516": "*Ithpa.", "1670": "*Pa.", "1701": "*Af."}
BADBN = re.compile(r'<i class="bn">([^<A-Za-z]*)</i>')
VERSE119 = ('<div class="verse" dir="rtl" lang="he"><span>ויאמרו לאמר</span><span>אשירה לד׳ כי גאה גאה</span><span>סוס</span>'
            '<span>ורכבו רמה בים</span><span>עזי וזמרת יה ויהי לי</span><span></span></div>'
            '<p class="ep" data-c="1">Ib. <span class="h">א׳ ע״ג א׳ וכ׳</span> small brick (lath) above small brick and brick above brick; e.g. (Esth. IX, 7 sq.)</p>'
            '<div class="verse v2" dir="rtl" lang="he"><span>פרשנדתא</span><span>ואת</span><span>דלפון.</span><span>ואת</span></div>')
import difflib as _dl, html as _H
_TAGS = re.compile(r"<[^>]+>")
def _pt(h): return _H.unescape(_TAGS.sub("", h))      # an entity never spans a tag, so one unescape does (5 Nov: faster)


def _common(a, b, n):
    """length of the common beginning of a and b, at most n (binary search on slices: fast in C)"""
    lo, hi = 0, n
    while lo < hi:
        m = (lo + hi + 1) // 2
        if a[:m] == b[:m]: lo = m
        else: hi = m - 1
    return lo
BRK = [None]      # the column break of the page being repaired, as an offset into its plain text


def loose_end(text, words, nospace=False):
    """where `words` ends in `text`, matched without vowel signs, with ׳ for ' and any run of spaces as one (one
    match only), else None. Failing that, matched with no spaces at all: records taken when a space was missing
    ("f.same.", which build2 now spaces, 5 Nov)"""
    def norm(t):
        out, pos = [], []
        for i, ch in enumerate(t):
            if "\u0591" <= ch <= "\u05c7": continue
            if ch.isspace():
                if nospace or (out and out[-1] == " "): continue
                ch = " "
            out.append("\u05f3" if ch == "'" else ch); pos.append(i)
        return "".join(out), pos
    a, pa = norm(text)
    w = norm(words)[0].strip()
    if not w or a.count(w) != 1:
        return None if nospace else loose_end(text, words, True)
    return pa[a.index(w) + len(w) - 1] + 1


def _step(old, new):
    """a repair changed the page from `old` to `new`: move the column break by the same amount. Each repair is one
    local change, so only the stretch between the common beginning and end of the two texts is compared."""
    if BRK[0] is None or old == new: return
    a_, b_ = _pt(old), _pt(new); k = BRK[0]
    n = min(len(a_), len(b_))
    i = _common(a_, b_, n)
    j = _common(a_[::-1], b_[::-1], n - i)
    if k < i: return
    if k > len(a_) - j: BRK[0] = k + len(b_) - len(a_); return
    i = max(0, i - 40)     # a little context either side, so the comparison aligns as a whole-page one would
    am, bm = a_[i:len(a_) - j], b_[i:len(b_) - j]
    ops_ = _dl.SequenceMatcher(None, am, bm, autojunk=False).get_opcodes()
    k -= i
    for n_, (t_, i1, i2, j1, j2) in enumerate(ops_):
        if i1 <= k < i2 or (k == i2 and t_ == "equal"):
            k2 = j1 + (k - i1) if t_ == "equal" else j1
            nx = ops_[n_ + 1] if n_ + 1 < len(ops_) else None
            if t_ == "equal" and k == i2 and nx and nx[0] == "insert" and re.fullmatch(r"[\s.,;:]+", bm[nx[3]:nx[4]]):
                k2 = nx[4]      # punctuation added at the break stays with the first column
            BRK[0] = k2 + i; return
    BRK[0] = len(b_)        # the break was at the very end of the compared stretch


def fix_special(pid, h):
    h0 = h
    h = re.sub(r'<p class="bin"><i class="bn">[^<A-Za-z]*</i> </p>', "", h)
    if pid in BINYAN:
        h, n = BADBN.subn('<i class="bn">%s</i>' % BINYAN[pid], h, count=1)
        assert n == 1, pid
    if pid == "119":
        a = h.index('<p class="bin"> <i class="bn">סוס.</i>')
        b = h.index('<i class="bn">דלפון.</i>'); b = h.index("</p>", b) + 4
        h = h[:a] + VERSE119 + h[b:]
    if pid == "658":
        h = h.replace('<p class="bin"><i class="bn">,.</i> <span class="bf">כְּפוּשָׁה</span> ', '<p class="ep sub"><span class="hw" lang="he" dir="rtl">כְּפוּשָׁה</span>, ')
    if pid == "1522":
        h = re.sub(r'<p class="bin"><i class="bn">\(\.</i> <span class="bf">שׁוֹגֵם</span> <span class="s"><span class="d">\) <a class="x" href="#U00230">שֶׁגֶם</a>',
                   '<p class="ep sub"><span class="hw" lang="he" dir="rtl">שֶׁגֶם (שׁוֹגֵם)</span><span class="s"><span class="d">', h)
    if pid == "319":
        a = '<div class="e cont" id="D01003"><p class="ep" data-c="1"><p class="bin" data-c="1"><span class="bf">דְּקִילִין, דְּקִילָן</span> <span class="s"><span class="d">, '
        assert a in h, pid
        h = h.replace(a, '<div class="e" id="D01003b"><p class="ep"><span class="hw" lang="he" dir="rtl">*דְּקִילִין, דְּקִילָן</span><span class="s"><span class="d">, ')
    if pid == "937":
        a = '<div class="e cont" id="N01268"><p class="ep" data-c="1"><p class="bin" data-c="1"><span class="bf">נ</span> <span class="s"><span class="d">רווד, '
        assert a in h, pid
        h = h.replace(a, '<div class="e" id="N01268b"><p class="ep"><span class="hw" lang="he" dir="rtl">נרווד</span><span class="s"><span class="d">, ')
    if pid == "1032":
        h = h.replace('<i class="bn">נִסְתַּר.</i> <span class="bf">הִסְתַּתֵּר</span>', '<span class="bf">נִסְתַּר</span>, <i class="bn">Hithpa.</i> <span class="bf">הִסְתַּתֵּר</span>')
    _step(h0, h)
    # corrections checked against the 1903 printing, one record per change (build/text_fixes.json)
    for fx in TEXT_FIXES.get(pid, []):
        h0 = h
        if fx.get("kind") == "space":
            h = insert_space(h, fx["before"], fx["after"], pid)
        elif fx.get("kind") == "break":       # only where the column break falls (below): no change to the text
            continue
        else:
            assert h.count(fx["old"]) == 1, (pid, fx["old"])
            h = h.replace(fx["old"], fx["new"])
        _step(h0, h)
    # a column break record is placed here, on the text it was written against (before the headwords below are
    # rebuilt); the changes below then move the break with them
    if BRK[0] is not None or any(fx.get("kind") == "break" for fx in TEXT_FIXES.get(pid, [])):
        for fx in TEXT_FIXES.get(pid, []):
            if fx.get("kind") != "break": continue
            k = loose_end(_pt(h), fx["break_after"])
            if k is not None: BRK[0] = k; fx["_placed"] = True
    # the headword and its other forms from Sefaria's current text (the 2018 XML's <head-word> pieces carry stray
    # punctuation, and the join added a comma before each); one entry at a time, so the column break follows
    for m in list(HEAD_GROUP.finditer(h))[::-1]:
        new = head_2026(m.group(2), m.group(3))
        if new is None or new == m.group(3).rstrip(): continue
        h0 = h
        h = h[:m.start(3)] + new + h[m.end(3):]
        _step(h0, h)
    # a headword the merged sources set as "*, *X": the book prints one asterisk ("*X"). One at a time, so the
    # column break follows each change.
    while True:
        h0 = h
        h = STRAY_STAR.sub(r"\1", h, count=1)
        if h == h0: break
        _step(h0, h)
    # a homonym number belongs right after the form it numbers, before the comma: the book prints "אֲגַד III,
    # אַגְדָא", "אַבָּא II, אַבָּה"; Sefaria's text has the comma first and no space after the number ("אֲגַד, IIIאַגְדָא").
    # With no second form after the number the book has no comma ("אָב I m."; the user, 30 Oct).
    for rx, rp in ((HN_COMMA, r'\1</span> \2, '), (HN_ALONE, r'\1</span>\2')):
        while True:
            h0 = h
            h = rx.sub(rp, h, count=1)
            if h == h0: break
            _step(h0, h)
    # "ch. 1) same. ch. 1) same.": the 2018 XML has a stray first sense "1) same." with " ch." in its notes before
    # the real "1) same. Targ. ..." (85 entries; the user's marks of pp. 1601-1700, U01543 &c., 5 Nov). Drop it.
    for rx, rp in ((SAME_DUP, ""), (SAME_DUP_IN, "</span></span>")):
        while True:
            h0 = h
            h = rx.sub(rp, h, count=1)
            if h == h0: break
            SAME_DUP_N.append(pid)
            _step(h0, h)
    # a plural set before the language key: the book has "X ch. same. Pl. Y. Ber. ..." and "X ch., pl. Y same"
    # (the user checked all 24 against the scans, plural_order.html, 5 Nov). Group A: the stray " . " after the label
    # is where the plural stood; A01485 has "…, רֵי …" there. Group B: lower-case "pl." goes after "ch.,".
    for rx, rp in ((PL_A, r'\2 <span class="pl">\1</span>. '), (PL_A1, r'\3 <span class="pl">\1 \2</span>…, '),
                   (PL_B, r'\2 <span class="pl">\1</span>')):
        while True:
            h0 = h
            h = rx.sub(rp, h, count=1)
            if h == h0: break
            PL_N.append(pid)
            _step(h0, h)
    # "Bab. ib." as the book prints it: Sefaria's current text named the tractate in 266 of the 541 (build/bab_ib.json
    # keeps its names and links). The link goes with the name; the Citations finder reads "ib." itself (the user, 5 Nov).
    for eid in re.findall(r'<div class="e[^"]*" id="(\w+)"', h):
      for it in BAB_IB.get(eid, []):
        if it.get("_done"): continue
        k = h.find('id="%s"' % eid)          # within this entry's part on this page only
        end = h.find('<div class="e', k + 5)
        m = it["_rx"].search(h, k, end if end > 0 else len(h))
        if not m: continue
        h0 = h
        if m.group(1):
            e = h.index("</a>", m.end())
            h = h[:m.start()] + "Bab. ib. " + h[m.end():e] + h[e + 4:]
        else:
            h = h[:m.start()] + "Bab. ib. " + h[m.end():]
        it["_done"] = True
        _step(h0, h)
    # "Ib."/"ib." as the book prints it where Sefaria's current text named the work (build/ib_named.json keeps the
    # names and links; the 2018 text has "Ib."). The link goes with the name, as for "Bab. ib." (the user, 7 Nov).
    # Each place is the occ-th match of "<name> <next>" in its entry, counted across the entry's pages.
    for eid in re.findall(r'<div class="e[^"]*" id="(\w+)"', h):
        if eid not in IB_NAMED: continue
        k = h.find('id="%s"' % eid)
        end = h.find('<div class="e', k + 5)
        end = end if end > 0 else len(h)
        todo = []
        for key, group in IB_NAMED[eid].items():
            ms = list(group[0]["_rx"].finditer(h, k, end))
            seen = IB_SEEN.get((eid, key), 0)
            todo += [(ms[it["occ"] - seen], it) for it in group if not it.get("_done") and seen <= it["occ"] < seen + len(ms)]
            IB_SEEN[(eid, key)] = seen + len(ms)
        for m, it in sorted(todo, key=lambda x: -x[0].start()):
            h0 = h
            if m.group(1):
                e = h.index("</a>", m.end())
                h = h[:m.start()] + it["book"] + h[m.end():e] + h[e + 4:]
            else:
                h = h[:m.start()] + it["book"] + h[m.end():]
            it["_done"] = True
            _step(h0, h)
    # a phrase repeated in the digital text ("insep. insep.", "ch. same. ch. same."): the second copy and the space
    # before it are removed, character by character, so the markup around them stays (build/doubled.json; the user's
    # marks on the scans, 5 Nov)
    for eid in re.findall(r'<div class="e[^"]*" id="(\w+)"', h):
        ph = DOUBLED.get(eid)
        if not ph or eid in DOUBLED_DONE: continue
        k = h.find('id="%s"' % eid); end = h.find('<div class="e', k + 5); end = end if end > 0 else len(h)
        seg = h[k:end]
        chars, spans, i = [], [], 0          # the segment's text, one entry per character, with its place in the HTML
        while i < len(seg):
            if seg[i] == "<":
                i = seg.index(">", i) + 1; continue
            if seg[i] == "&":
                j = seg.index(";", i) + 1; chars.append(_H.unescape(seg[i:j])); spans.append((i, j)); i = j; continue
            chars.append(seg[i]); spans.append((i, i + 1)); i += 1
        t = "".join(" " if c.isspace() else c for c in chars)
        m = re.search(re.escape(ph) + r" +" + re.escape(ph), t)
        if not m: continue
        a_, b_ = m.start() + len(ph), m.end()
        cut = set()
        for n in range(a_, b_): cut.update(range(*spans[n]))
        h0 = h
        h = h[:k] + "".join(c for n, c in enumerate(seg) if n not in cut) + h[end:]
        DOUBLED_DONE.add(eid)
        _step(h0, h)
    # a closing parenthesis ran into the definition after it ("(b. h. נְחִירַיִם; נָחַר)nostrils"): the book has a space
    # (M03077, N00491, O00220, Q01454; the user approved all 160, groupc_review.html, 5 Nov). One at a time, for _step.
    while True:
        h0 = h
        h = PAREN_SP.sub(r")\1 ", h, count=1)
        if h == h0: break
        PAREN_N.append(pid)
        _step(h0, h)
    # the full stop at an entry's end, which Sefaria's text often drops (mostly after a cross-reference link):
    # added where the scan shows it (build/final_stops.json; the user, 5 Nov: keep the book's own final stops)
    for eid in FINAL_STOPS_BY_PAGE.get(pid, ()):
        h0 = h
        h = final_stop(h, eid)
        if h == h0: continue
        FINAL_STOPS_DONE.add(eid)
        a_, b_ = _pt(h0), _pt(h)
        if BRK[0] is not None and _common(a_, b_, len(a_)) == BRK[0]:
            BRK[0] += 1         # the entry ends the column: its stop goes with it, not to the top of the next column
        else:
            _step(h0, h)
    return h


_VOID = re.compile(r"<(br|img|hr|wbr)\b|/>$")


def final_stop(h, eid):
    """the stop after the entry's last character, outside a link, italics or Hebrew span that ends there, but inside
    the definition (the span "d"), as the site's own final stops are"""
    k = h.rfind('<div class="e" id="%s"' % eid)
    k2 = h.rfind('<div class="e cont" id="%s"' % eid)
    k = max(k, k2)
    if k < 0: return h
    end = h.find('<div class="e', k + 5); end = end if end > 0 else len(h)
    seg = h[k:end]
    toks = re.findall(r"<[^>]+>|&[#\w]+;|[^<&]", seg)
    last = max((n for n, t in enumerate(toks) if not t.startswith("<") and not t.isspace()), default=None)
    if last is None: return h
    if _H.unescape(toks[last]) in ".?!": return h
    if toks[last] == "]":       # the book: "… q. v.]", the stop inside the bracket
        if _H.unescape(toks[last - 1]) in ".?!…": return h      # "…]" stays: the book prints dots there
        return h[:k] + "".join(toks[:last]) + "." + "".join(toks[last:]) + h[end:]
    stack = []
    for t in toks[:last + 1]:
        if not t.startswith("<") or _VOID.search(t): continue
        if t.startswith("</"): stack and stack.pop()
        else: stack.append(t)
    n = last + 1
    while n < len(toks) and (toks[n].isspace() or toks[n].startswith("</")) and stack:
        if toks[n].isspace(): break
        top = stack[-1]
        if re.match(r'<(p|div)\b|<span class="(d|s|ss)"', top): break
        stack.pop(); n += 1
    return h[:k] + "".join(toks[:n]) + "." + "".join(toks[n:]) + h[end:]


BAB_IB = {}
for _it in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bab_ib.json"), encoding="utf-8"))["items"]:
    _it["_rx"] = re.compile(r'Bab\. (<a class="r"[^>]*>)?(' + re.escape(_it["tractate"]) + r') ')
    BAB_IB.setdefault(_it["entry"], []).append(_it)
IB_NAMED, IB_SEEN = {}, {}


def _ib_core(nxt):
    core = re.match(r"[\w.]*?(?=[,;:)\]]|$)|[\w]+", nxt).group(0) or nxt[:1]
    return re.sub(r"(?<=\d)[a-d]$", "", core)


for _it in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ib_named.json"), encoding="utf-8"))["items"]:
    _it["_rx"] = re.compile(r'(<a class="r"[^>]*>)?' + r"\s+".join(map(re.escape, _it["sefaria"].split()))
                            + r"(?=(?:\s|<[^>]+>)+" + re.escape(_ib_core(_it["next"])) + ")")
    IB_NAMED.setdefault(_it["entry"], {}).setdefault((_it["sefaria"], _it["next"]), []).append(_it)
DOUBLED = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "doubled.json"), encoding="utf-8"))["items"]
DOUBLED_DONE = set()
FINAL_STOPS_BY_PAGE = {}
for _e, _p in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "final_stops.json"), encoding="utf-8"))["items"].items():
    FINAL_STOPS_BY_PAGE.setdefault(_p, []).append(_e)
FINAL_STOPS_DONE = set()
PAREN_SP = re.compile(r'\)((?:</a>)?(?:</span>)?)(?=<i>[A-Za-z]|same\. )')
PAREN_N = []


_PL_LABEL = r'(<span class="lk">[^<]*</span> ?<span class="lr">(?:[^<]|<(?!span class="ss">|/p>))*?</span><span class="ss"><span class="s"><span class="d">)'
PL_A = re.compile(r' <span class="pl">(Pl\.[^<]*)</span>' + _PL_LABEL + r' \. ')
PL_A1 = re.compile(r' <span class="pl">(Pl\.) ([^<]*)</span>' + _PL_LABEL + r' …, ')     # A01485
PL_B = re.compile(r' <span class="pl">(pl\.[^<]*)</span>(<span class="lk"> ch\.,</span>)')
PL_N = []


SAME_DUP_AHEAD = r'(?=<span class="s"><span class="n">1\)</span><span class="d"> same)'
SAME_DUP = re.compile(r'<span class="s"><span class="d">1\) same\.</span><span class="nt"> ch\. </span></span>' + SAME_DUP_AHEAD)
SAME_DUP_IN = re.compile(r'1\) same\.</span><span class="nt"> ch\. </span></span>' + SAME_DUP_AHEAD)   # M02826
SAME_DUP_N = []


HN_COMMA = re.compile(r'(<span class="hw" lang="he" dir="rtl">[^<]*?),\s*</span>\s*(<span class="hn">[IVX]+</span>)\s*(?=<span class="hw")')
HN_ALONE = re.compile(r'(<span class="hw" lang="he" dir="rtl">[^<]*?),\s*</span>(\s*<span class="hn">[IVX]+</span>)(?!\s*,?\s*<span class="hw")')


STRAY_STAR = re.compile(r'(<span class="hw" lang="he" dir="rtl">)\*, (?=\*)')
HEAD_GROUP = re.compile(r'(<div class="e" id="(\w+)"><p class="ep"[^>]*>)((?:<span class="hw" lang="he" dir="rtl">[^<]*</span>'
                        r'|\s*<span class="hn">[IVX]+</span>|[\s,]+)+?)(?=\s*<span class="(?!hw|hn))')
CUR = json.load(open(sys.argv[3]))["entries"]
_HW_FIXED = []
HW_SCAN = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "headwords_scan.json")))


def _sk(t): return re.sub(r"[^\u05d0-\u05ea]", "", t)


def head_exact(text):
    """a head group as written in build/headwords_scan.json "exact": forms with their punctuation, a homonym number
    as " I", " II" after its form"""
    parts = re.split(r"\s+([IVX]+)(?=[\s,;.)]|$)", text)
    out = ""
    for k, piece in enumerate(parts):
        if k % 2:
            out += ' <span class="hn">%s</span>' % piece; continue
        # a word in Latin letters in the head group stays outside the Hebrew span: a binyan in italics ("Pa."),
        # others in the small type of the labels ("Ar.", "corr.", "or"; the user, 5 Nov)
        for j, bit in enumerate(re.split(r"((?<![\u05d0-\u05ea])\b[A-Za-z]+\.?)", piece)):
            if j % 2:
                out += ("<i>%s</i>" if bit in BINYANS else '<span class="lk">%s</span>') % bit; continue
            m = re.match(r"^([\s,()?]*)(.*?)([\s,()?]*)$", bit, re.S)
            out += m.group(1)
            if m.group(2): out += '<span class="hw" lang="he" dir="rtl" data-s="1">%s</span>' % m.group(2)
            out += m.group(3)
    return out


BINYANS = {"Pa.", "Pe.", "Af.", "Hif.", "Nif.", "Pi.", "Hof.", "Pu.", "Ithpa.", "Ithpe.", "Hithpa.", "Nithpa.", "Shaf."}


def head_2026(eid, old):
    """the entry's head group rebuilt from Sefaria's current headword and alt_headwords (the user, 2 Nov: the
    current text first). None keeps the old one: no current headword; its letters differ from the old forms (to be
    checked on the scans); or a correction of build/text_fixes.json is made on the headword."""
    import ast
    if not _HW_FIXED:
        _HW_FIXED.append({fx.get("entry") for fxs in TEXT_FIXES.values() for fx in fxs
                          if 'class="hw"' in (fx.get("old", "") + fx.get("new", ""))})
    if eid in HW_SCAN.get("exact", {}): return head_exact(HW_SCAN["exact"][eid])
    e = CUR.get(eid)
    if not e or eid in _HW_FIXED[0] or not re.search("[\u05d0-\u05ea]", e.get("headword", "")): return None
    # Sefaria marks a second entry of the same form with a superscript number ("רַחֲמָן ²"): not in the book
    hw = re.sub(r"\s*[\u00b2\u00b3\u00b9\u2070-\u2079]+$", "", e["headword"].strip())
    num = re.search(r"\s+([IVX]+)$", hw)
    if num: hw = hw[:num.start()]
    alts = e.get("alt_headwords") or []
    if isinstance(alts, str):
        try: alts = ast.literal_eval(alts)
        except (ValueError, SyntaxError): return None
    alts = [a.strip() for a in alts if a and a.strip()]
    old_t = re.sub(r'<span class="hn">[IVX]+</span>|<[^>]+>', "", old)
    def forms(t): return sorted(_sk(f) for f in re.split(r"[,()=]", t) if _sk(f))
    if _sk(hw + "".join(alts)) != _sk(old_t):
        # the same forms in another order (the current text sets a bracketed form after its own, as the book does),
        # or decided on the scan (build/headwords_scan.json)
        if eid in HW_SCAN.get("2018", ()): return None
        if forms(hw + "," + ",".join(alts)) != forms(old_t) and eid not in HW_SCAN.get("2026", ()): return None
    def join(forms):
        out = ""
        for f in forms:
            out += f if not out else (" " if f.startswith("(") else ", ") + f
        return out
    span = '<span class="hw" lang="he" dir="rtl">%s</span>'
    if num:
        out = span % hw + ' <span class="hn">%s</span>' % num.group(1)
        if alts: out += (" " if alts[0].startswith("(") else ", ") + span % join(alts)
        return out
    return span % join([hw] + alts)


SPACE_HAD = []


def insert_space(h, before, after, pid):
    """put a space between `before` and `after` (plain text, which must occur once on the page), wherever the
    markup falls between them"""
    import html as _H
    plain, ends = [], []           # plain text, and for each plain character the index in h just after it
    for m in re.finditer(r"<[^>]+>|&[#\w]+;|[^<&]+|&", h):
        tok = m.group(0)
        if tok.startswith("<"): continue
        if tok.startswith("&") and len(tok) > 1:
            plain.append(_H.unescape(tok)); ends.append(m.end()); continue
        for k, ch in enumerate(tok):
            plain.append(ch); ends.append(m.start() + k + 1)
    text = "".join(plain).replace("\u0307", "\u05C4")
    key = (before + after).replace("\u0307", "\u05C4")
    if text.count(key) == 0 and text.count((before + " " + after).replace("\u0307", "\u05C4")) == 1:
        SPACE_HAD.append((pid, before, after))   # build2 now keeps Sefaria's space before a link (5 Nov)
        return h
    assert text.count(key) == 1, (pid, before, after, text.count(key))
    j = text.index(key) + len(before)
    at = ends[j - 1]               # right after the last character before the gap, so the space stays outside the next link
    return h[:at] + " " + h[at:]

HEB_PAREN = re.compile(r'<span class="h">([^<]*)</span>(\s*[(\[]\s*)<span class="h">([^<]*)</span>(\s*[)\]])')
HEB_AFTER = re.compile(r'([)\]])</span>(\s+)<span class="h">')
# a cross-reference link on a Hebrew word inside a quotation ("וכל פ׳ ופ׳ עשרין (העיר) וכ׳") is part of the same
# right-to-left run; take the linked word, with any parentheses around it, into the phrase
HEB_LINK = re.compile(r'<span class="h">([^<]*)</span>(\s*[(\[]?\s*)(<a class="x"[^>]*>)<span class="h">([^<]*)</span></a>(\s*[)\]]?)(?:(\s+)<span class="h">([^<]*)</span>)?')


TEXT_FIXES = {}
_tf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "text_fixes.json")
if os.path.exists(_tf):
    for fx in json.load(open(_tf, encoding="utf-8")):
        TEXT_FIXES.setdefault(str(fx["page"]), []).append(fx)

AFTER = {"683": '<div class="after"><span class="sc">End of Volume I.</span></div>',
         "1705": '<div class="after theend"><span>THE END.</span></div>'}
PREF = {"v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii"}

newpages = []
for p in pages:
    if p["id"] in ("i", "iv"):
        continue                       # reprint pages (Hebrew half-title, 1971/2004 copyright)
    p["kind"] = ""
    if p["id"] == "iii":
        p["html"] = TITLE1; p["kind"] = "title"
    elif p["id"] in PREF:
        p["kind"] = "pref"
        p["html"] = p["html"].replace('<p class="fm"><b>Preface.</b></p>', '<h1 class="pt">PREFACE.</h1><div class="orn"></div>')
        for a, b in FIXES.get(p["id"], []):
            assert a in p["html"], (p["id"], a)
            p["html"] = p["html"].replace(a, b)
        p["html"] += FOOTNOTES.get(p["id"], "")
    elif p["id"] in ("xv", "xvi", "xvii", "xviii"):
        p["kind"] = "abbr"
    elif p["section"] == "back":
        p["kind"] = "idx" if int(p["id"]) >= 1722 else "back"
    elif p.get("letter"):
        p["kind"] = "letter"
    BRK[0] = BREAKS.get(p["id"])
    p["html"] = fix_special(p["id"], p["html"])
    if BRK[0] is None and any(fx.get("kind") == "break" for fx in TEXT_FIXES.get(p["id"], [])):
        BRK[0] = 0           # a page the browser balanced: a break record gives it a fixed break (set below)
    if BRK[0] is not None:
        BREAKS[p["id"]] = BRK[0]
        b_ = _pt(p["html"])
        for fx in TEXT_FIXES.get(p["id"], []):    # a correction that says where the column break falls
            if fx.get("kind") == "break" and fx.get("_placed"):
                BREAKS[p["id"]] = BRK[0]          # placed before the headwords were rebuilt, and moved with them
            elif fx.get("break_after") and fx["break_after"] in b_:
                assert fx.get("kind") != "break" or b_.count(fx["break_after"]) == 1, (p["id"], fx["break_after"])
                BREAKS[p["id"]] = b_.index(fx["break_after"]) + len(fx["break_after"])
            elif fx.get("kind") == "break":
                # the words were taken before the headwords came from the current text: match them without
                # vowel signs, and with ׳ for '
                k = loose_end(b_, fx["break_after"])
                if k is None:
                    raise AssertionError("column break record does not match the page: %s %r" % (p["id"], fx["break_after"]))
                BREAKS[p["id"]] = k
    if BREAKS.get(p["id"]) and p["id"] in FINAL_STOPS_BY_PAGE:
        # a break record's words can now be followed by an added final stop: the stop stays in its column
        b_ = _pt(p["html"]); k = BREAKS[p["id"]]
        j = k
        while j < len(b_) and "\u0591" <= b_[j] <= "\u05c7": j += 1      # a point the break had cut off its letter
        if b_[j:j + 1] == ".": BREAKS[p["id"]] = j + 1
    p["html"] += AFTER.get(p["id"], "")
    newpages.append(p)
    if p["id"] == "683":
        newpages.append({"id": "684", "section": "body", "html": TITLE2, "entries": [], "cont": None,
                         "estimated": False, "kind": "vtitle", "first": "", "last": ""})
pages = newpages
DOT = re.compile("(?<=[\u05D0-\u05EA\u0591-\u05C7])\u0307")


ALL_POINTS = "\u05b0-\u05bd\u05bf\u05c1\u05c2\u05c7"
HOLAM_VAV = re.compile("\u05b9([%s]*)\u05d5(?![%s])" % (ALL_POINTS, ALL_POINTS))


def holam_vav(t):
    """The holam stands on the vav, not on the letter before it ("תּוֹרָה"): 536 words, none with a vowel of its own on
    the vav (the user, 25 Dec 2026)."""
    return HOLAM_VAV.sub(lambda m: m.group(1) + "\u05d5\u05b9", t)

# ---- corrections made on the page as it is now, after everything above (build/late_fixes.json, from the round of
# 26 Dec 2026). "old" must stand once on the page; "head" sets an entry's headword line as in headwords_scan.json
# "exact". This stage is the finished page without its Hebrew spans, so a round can be prepared and tried from data/
# alone, without the sources (Jastrow-Notes, HANDOFF_LINE_ENDS.md §11).
LATE_HEAD = re.compile(r'(<div class="e" id="(\w+)"><p class="ep"[^>]*>)((?:<span class="hw" lang="he" dir="rtl"[^>]*>[^<]*</span>'
                       r'|\s*<span class="hn">[IVX]+</span>|<span class="lk">(?:or|corr\.|Ar\.)</span>|<i>(?:P|A|H|N|I)\w+\.</i>|[\s,=()]+)+?)'
                       r'(?=\s*<span class="(?!hw|hn))')
APART = "\ue001"        # set by a correction between a word and its bracket that must not become one phrase; heb_runs takes it out
LATE, LATE_SEARCH = {}, {}
for fx in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "late_fixes.json"), encoding="utf-8"))["records"]:
    LATE.setdefault(fx["page"], []).append(fx)
    if fx.get("search"): LATE_SEARCH[fx["entry"]] = fx["search"] if isinstance(fx["search"], str) else fx["head"]   # a text: all the forms, where "head" is only a part of the headword
for p in pages:
    todo = LATE.pop(p["id"], [])
    if not todo: continue
    # the links and the dots over letters as transform() writes them, so that "old" is the same text as in data/
    h = DOT.sub("\u05C4", p["html"].replace('href="#e=', 'href="#')); BRK[0] = BREAKS.get(p["id"])
    for fx in todo:
        h0 = h
        if "head" in fx:
            k = h.find('<div class="e" id="%s"' % fx["entry"]); m = LATE_HEAD.match(h, k) if k >= 0 else None
            assert m, (p["id"], fx["entry"], "headword line not found")
            g = m.group(3); lead = g[:len(g) - len(g.lstrip())]; tail = g[len(g.rstrip()):]
            h = h[:m.start(3)] + lead + head_exact(fx["head"]) + tail + h[m.end(3):]
        else:
            assert h.count(fx["old"]) == 1, (p["id"], fx["entry"], fx["old"], h.count(fx["old"]))
            h = h.replace(fx["old"], fx["new"])
        _step(h0, h)
    p["html"] = h
    if BRK[0] is not None: BREAKS[p["id"]] = BRK[0] - _pt(h)[:BRK[0]].count(APART)
assert not LATE, ("late_fixes.json: no such page", list(LATE))
for p in pages: p["html"] = holam_vav(p["html"])

# The mark after a shortened Hebrew word is a geresh, as in the book; in 2,075 places the digital text has an English
# apostrophe instead ("וכ'"). Approved by the user on 26 Dec 2026 (card p6-geresh) for the whole site.
GERESH = True
_AFTER_HEB = re.compile("[\u05D0-\u05EA][\u0591-\u05BD\u05BF-\u05C7\u0307]*(')(?![\u05D0-\u05EA'])")


def geresh(h):
    ch, i = [], 0
    while i < len(h):
        if h[i] == "<":
            if re.match(r"</?(?:p|div)\b", h[i:]): ch.append(-1)      # a new paragraph is no next letter
            i = h.index(">", i) + 1; continue
        ch.append(i); i += 1
    out = list(h)
    for m in _AFTER_HEB.finditer("".join(h[k] if k >= 0 else "\n" for k in ch)): out[ch[m.start(1)]] = "\u05F3"
    return "".join(out)


if GERESH:
    for p in pages: p["html"] = geresh(p["html"])

# The book has no space before a comma, semicolon, colon, stop or closing bracket; the page has one after nearly every
# headword and after a numbered reference ("אַף II , nose"), 11,379 in all. Approved by the user on 26 Dec 2026 (card c-comma). Where a word is missing before the mark (". .", "(b. h. ,") the gap stays as it is.
CLOSE_MARKS = True


def close_marks(h, brk):
    """h without those spaces, and the column break moved with the text"""
    ch, i = [], 0
    while i < len(h):
        if h[i] == "<": i = h.index(">", i) + 1; continue
        ch.append(i); i += 1
    t = "".join(h[k] for k in ch); cut = []
    for m in re.finditer(r"(\S)( )(?=([,;:.)\]])(?! ?\.))", t):
        if m.group(1) in ".,(" and m.group(3) in ".,": continue
        cut.append(m.start(2))
    if not cut: return h, brk
    if brk:             # the break is counted in characters of the page's text, an entity as one
        n = 0; plain = {}
        for m in re.finditer(r"&[#\w]+;|[\s\S]", t): plain[m.start()] = n; n += 1
        brk -= sum(plain[k] < brk for k in cut)
    out = list(h)
    for k in cut: out[ch[k]] = ""
    return "".join(out), brk


if CLOSE_MARKS:
    for p in pages:
        p["html"], b_ = close_marks(p["html"], BREAKS.get(p["id"]))
        if b_ is not None: BREAKS[p["id"]] = b_

entries = json.load(open(os.path.join(SRC, "entries.json")))

HEB_RUN = re.compile(
    "[\u05D0-\u05EA][\u0591-\u05F4'\"\u2019-]*"
    "(?:(?:[ \u00a0]|\u2026|[.]{2,}|, )+[\u05D0-\u05EA][\u0591-\u05F4'\"\u2019-]*)*")


def fix_text(seg):
    seg = DOT.sub("ׄ", seg)
    return HEB_RUN.sub(lambda m: '<span class="h">%s</span>' % m.group(0), seg)


def transform(h):
    parts = re.split(r"(<[^>]+>)", h)
    out = []
    in_hw = 0
    for p in parts:
        if p.startswith("<"):
            if p.startswith('<span class="hw"'):
                in_hw = 1
            elif p == "</span>" and in_hw:
                in_hw = 0
            out.append(p)
            continue
        out.append((DOT.sub("\u05C4", p) if in_hw else fix_text(p)) if p else p)
    h = "".join(out)
    # a Hebrew phrase with a Hebrew word in parentheses or brackets ("למה קדמה (פרשת) ש׳ וכ׳") is one
    # right-to-left run in the book; Sefaria splits it into separate spans, which puts the pieces in
    # left-to-right order. Join them into one span.
    while True:
        h2 = HEB_PAREN.sub(r'<span class="h">\1\2\3\4</span>', h)
        h2 = HEB_AFTER.sub(r"\1\2", h2)
        h2 = HEB_LINK.sub(lambda m: '<span class="h">%s%s%s%s</a>%s%s%s</span>' % (m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6) or "", m.group(7) or ""), h2)
        if h2 == h: break
        h = h2
    # a bracketed word joined to the front of the next one ("(\u05d0)\u05e4\u05d9\u05d8...", pp. 144, 274, 354) stands at its right in the book; such a
    # place is marked with an RLM before the bracket (late_fixes.json) and becomes one right-to-left run
    h = re.sub(r'\u200f([(\[])<span class="h">([^<]*)</span>([)\]])<span class="h">', '<span class="h">\u200f\\1\\2\\3', h)
    return h.replace('href="#e=', 'href="#')


meta = []
for i, p in enumerate(pages):
    meta.append([p["id"], {"front": "f", "body": "b", "back": "x"}[p["section"]], p["first"], p["last"], 1 if p["estimated"] else 0, p["kind"], BREAKS.get(p["id"]) if BREAKS.get(p["id"]) is not None else -1])
    if p["id"] in MIDB: meta[-1].append(MIDB[p["id"]])      # the column break below a mid-page letter heading

HEB_WORD = re.compile("\\*?[\u05D0-\u05EA][\u0591-\u05C7\u05D0-\u05F4'\"\u2019]*")
HEB_PHRASE = re.compile("\\*?[\u05D0-\u05EA][\u0591-\u05C7\u05D0-\u05F4'\"\u2019\u05f3]*(?: [\u05D0-\u05EA][\u0591-\u05C7\u05D0-\u05F4'\"\u2019\u05f3]*)*")
HEB_W = r"[\u05d0-\u05ea\u0591-\u05c7'\u05f3\"\u05f4*]+"
BRACKET_FIRST = re.compile(r"\((\??" + HEB_W + r"(?:,\s?" + HEB_W + r")*)\)\s*(" + HEB_W + r")")


def hw_bracket(m):
    """Sefaria's text puts a bracketed variant before the form it belongs to: "(עָגָה) אָגָא", "אִבּוּ, (אַיְיבוּ) אִיבּוּ".
    Right to left that showed as the book prints it; set left to right it lands on the wrong side (the user, p. 10,
    A00233). The bracket goes after its form, "אָגָא (עָגָה)": the same characters, so the column breaks stay."""
    c = BRACKET_FIRST.sub(lambda x: "%s (%s)" % (x.group(2), x.group(1)), m.group(1))
    return '<span class="hw" lang="he" dir="rtl">%s</span>' % c


def ltr_forms(h):
    """A list of Hebrew forms (headwords, binyan forms) runs left to right in the 1903 printing, the first form on
    the left: "אוּחַר, הוּאֲחַר". Set as one right-to-left run, the browser put the first form on the right and a
    headword's trailing comma in front of it. Each form is now isolated on its own, in a left-to-right list.
    A headword's asterisk stands on the left of the form, at the start of the line, as in the book; inside the
    right-to-left run the browser set it on the right, after the form."""
    def words(c, cls, star_out=False):
        def one(m):
            w = m.group(0)
            if star_out and w.startswith("*"): return '*<span%s dir="rtl">%s</span>' % (cls, w[1:])
            return '<span%s dir="rtl">%s</span>' % (cls, w)
        # a form of several words ("בֵּי אֱלִישָׁפָט", "אַבּוּב רוֹעֶה") is one right-to-left run, read right to left
        return HEB_PHRASE.sub(one, c)
    def hw(m):
        c = m.group(1)
        if len(HEB_WORD.findall(c)) < 2 and not re.search(r"[^\u0591-\u05F4*'\"\u2019\s]", c) and "*" not in c:
            return m.group(0)
        return '<span class="hw" lang="he" dir="ltr">%s</span>' % words(c, "", star_out=True)
    h = re.sub(r'<span class="hw" lang="he" dir="rtl">([^<]*)</span>', hw_bracket, h)
    h = h.replace(' dir="rtl" data-s="1">', ' dir="rtl">')     # a head group read on the scan keeps its brackets where they are
    h = re.sub(r'<span class="hw" lang="he" dir="rtl">([^<]*)</span>', hw, h)
    def bf(m):
        c = m.group(1)
        if len(HEB_WORD.findall(c)) < 2 and "," not in c: return m.group(0)
        return '<span class="bf">%s' % words(c, ' class="h"')       # the bf span's own closing tag follows
    h = re.sub(r'<span class="bf"><span class="h">([^<]*)</span>', bf, h)
    # a list of plural forms likewise ("Pl. לֵצִים, לֵי'": the first form on the left, the geresh with its word;
    # the user, L00659, 5 Nov)
    def pl(m):
        c = m.group(2)
        if len(HEB_WORD.findall(c)) < 2 or "," not in c: return m.group(0)
        return '%s<span dir="ltr">%s</span>' % (m.group(1), words(c, ' class="h"'))
    h = re.sub(r'(<span class="pl">[^<]*)<span class="h">([^<]*)</span>', pl, h)
    return h


HEB_ITEM = r"[\u05d0-\u05ea\u0591-\u05c7'\u05f3\"\u05f4*]+"
HEB_LIST = re.compile(r'<span class="h">(' + HEB_ITEM + r'(?:,\s?' + HEB_ITEM + r')+)</span>')


def heb_runs(h):
    """Hebrew as the 1903 printing sets it, beyond the headword and binyan forms (ltr_forms). From the audit branch
    (44ba276, 30 Oct), brought to the site 5 Nov at the user's request.
    1. A phrase Sefaria's markup splits in two ("תנא (ו)" + "בגבולין ובלשון אגא") is one phrase. As two right-to-left
       islands the browser set the second to the right of the first, the wrong way round. They are joined.
    2. A list of single Hebrew words separated by commas (plurals after "Pl.", variants after "Var." or "ed.",
       roots in "(cmp. בזר, פזר)") runs left to right in the book, the first word on the left, like the forms of a
       headword. Set as one right-to-left island it came out the other way round, and a list that wrapped put its
       comma on the wrong side (p. 13 "Pl. אֲגָמִין, אַגְמַיָּא"). Each word is now isolated on its own, in a
       left-to-right list."""
    while True:
        h2 = re.sub(r'(<span class="h">[^<]*)</span><span class="h">', r'\1', h)
        if h2 == h: break
        h = h2
    def lst(m):
        parts = re.split(r'(,\s?)', m.group(1))
        return '<span class="hl" dir="ltr">%s</span>' % "".join(
            ('<span class="h">%s</span>' % x) if k % 2 == 0 else x for k, x in enumerate(parts))
    return heb_commas(HEB_LIST.sub(lst, h)).replace(APART, "")


H_OPEN = '<span class="h">'


def heb_commas(h):
    """A comma starts again on the right, also when an item has two words or a bracket ("קלא א׳, תלא א׳"): counted on
    pp. 1-300, 2,529 commas between Hebrew words without an exception (the user, 25 Dec 2026). A phrase with a comma
    is set as a left-to-right list, each item a right-to-left piece of its own; a comma inside brackets or a link
    does not count, and a phrase a correction has set as one (a span inside a span) stays as it is."""
    out, i = [], 0
    while True:
        k = h.find(H_OPEN, i)
        if k < 0: out.append(h[i:]); return "".join(out)
        depth, j = 1, k + len(H_OPEN)
        for m in re.compile(r"<(/?)span\b[^>]*>").finditer(h, j):
            depth += -1 if m.group(1) else 1
            if not depth: break
        body, end = h[j:m.start()], m.end()
        out.append(h[i:k]); i = end
        if "," not in body or "<span" in body: out.append(h[k:end]); continue
        items, cur, par, link = [], "", 0, 0
        for t in re.split(r"(<[^>]+>|[(\[)\]]|,\s?)", body):
            if t.startswith("<a"): link += 1
            elif t == "</a>": link -= 1
            elif t in ("(", "["): par += 1
            elif t in (")", "]"): par -= 1
            if t[:1] == "," and not par and not link: items += [cur, t]; cur = ""
            else: cur += t
        items.append(cur)
        he = [x for x in items[::2] if re.search("[\u05d0-\u05ea]", x)]
        if len(items) < 3 or len(he) < len(items[::2]): out.append(h[k:end]); continue
        def one(x):         # an item's bracket at its end stands on its right
            b = re.fullmatch(r"([^()\[\]]*[^()\[\]\s])(\s+[(\[])([^()\[\]]*)([)\]])", x)
            return H_OPEN + x + "</span>" if not b else H_OPEN + b[1] + "</span>" + b[2] + H_OPEN + b[3] + "</span>" + b[4]
        out.append('<span class="hl" dir="ltr">%s</span>' % "".join(one(x) if n % 2 == 0 else x for n, x in enumerate(items)))



for c in range(0, len(pages), CHUNK):
    chunk = []
    for p in pages[c:c + CHUNK]:
        h = heb_runs(ltr_forms(transform(p["html"])))
        if p["id"] == "1706":     # the Addenda's title and the line under it run across the top of both columns, as in the book
            h = h.replace('<p class="fm">Addenda et Corrigenda.</p><p class="fm">(Articles', '<p class="fm hd">Addenda et Corrigenda.</p><p class="fm hd">(Articles', 1)
            assert 'class="fm hd"' in h
        if p["id"] in ("xv", "xvi", "xvii", "xviii"):
            h = h.replace('<p class="fm">', '<p class="fm" dir="auto">')
        chunk.append(h)
    # each page is a list of pieces, one entry per line, so a change to one entry changes one line of the file
    # (the site and the index scripts join the pieces back into the page's HTML)
    def _pieces(h): return [x for x in re.split(r'(?=<div class="e[ "])', h) if x]
    with open(os.path.join(OUT, "data", "c%03d.json" % (c // CHUNK)), "w") as f:
        f.write("[\n" + ",\n".join("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in _pieces(h)) + "\n]" for h in chunk) + "\n]\n")

import html as _html
cur = json.load(open(sys.argv[3]))["entries"]
TAG = re.compile(r"<[^>]+>")
hw = []
for p_i, p in enumerate(pages):
    src = p["html"].replace(APART, "")
    for eid in p["entries"]:
        e = entries[eid]
        k = src.find('<div class="e" id="%s">' % eid)
        seg = src[k:src.find('<div class="e', k + 10) if src.find('<div class="e', k + 10) > 0 else len(src)]
        seg = re.sub(r'<span class="hw".*?</span>', "", seg, count=1)
        g = re.sub(r"\s+", " ", _html.unescape(TAG.sub("", seg))).strip()
        g = re.sub(r"^\)\s*", "", g)      # the closing bracket of "X (Y)" stands after the headword's span
        if len(g) > 80:
            g = g[:80].rsplit(" ", 1)[0] + "\u2026"
        sef = cur.get(eid, {}).get("headword", "")
        forms = [h.strip() for h in e["hw"]]
        if eid in LATE_SEARCH:      # a letter of the headword was corrected: found and listed by the right one
            forms = [x.strip(" *") for x in re.split(r"[,=]|(?<![א-ת])[A-Za-z]+\.?", LATE_SEARCH[eid]) if re.search("[א-ת]", x)]
        hw.append([eid, p_i, "|".join(forms), g, sef])

json.dump({"chunk": CHUNK, "pages": meta}, open(os.path.join(OUT, "data", "pages.json"), "w"),
          ensure_ascii=False, separators=(",", ":"))
json.dump(hw, open(os.path.join(OUT, "data", "hw.json"), "w"), ensure_ascii=False, separators=(",", ":"))
_bab_left = [it["entry"] for v in BAB_IB.values() for it in v if not it.get("_done")]
assert not _bab_left, ("Bab. ib. not restored", _bab_left)
_ib_left = [(it["entry"], it["sefaria"]) for v in IB_NAMED.values() for g in v.values() for it in g if not it.get("_done")]
assert not _ib_left, ("Ib. not restored", _ib_left)
print(sum(len(g) for v in IB_NAMED.values() for g in v.values()), "\"Ib.\" restored")
_dbl_left = sorted(set(DOUBLED) - DOUBLED_DONE)
if _dbl_left: print("doubled phrases not found:", _dbl_left)
_fs_all = {e for v in FINAL_STOPS_BY_PAGE.values() for e in v}
print(len(FINAL_STOPS_DONE), "final stops added;", len(_fs_all - FINAL_STOPS_DONE), "listed entries already had one or were not found")
if PAREN_N: print(len(PAREN_N), "spaces added after \")\"")
if PL_N: print(len(PL_N), "plurals moved after the language key")
if SAME_DUP_N: print(len(SAME_DUP_N), "doubled \"1) same. ch.\" removed")
if SPACE_HAD: print(len(SPACE_HAD), "space records already had their space")
print(len(pages), "pages,", len(hw), "headword rows,", (len(pages) + CHUNK - 1) // CHUNK, "chunks")
