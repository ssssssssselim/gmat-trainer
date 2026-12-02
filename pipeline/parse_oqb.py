"""Parse the raw Question Bank captures (pipeline/oqb/raw/*.json) into item dicts like the book's:
pipeline/out/oqb_items.json. Images are rewritten to /content/images/<name> using each capture's image_map.

Item codes: Q187_* Problem Solving; V188_* Verbal (with -NN suffix = Reading Comprehension set member);
D187_* Data Sufficiency; D211_* other Data Insights (MSR when it has tabs, GI = Interlinear,
TPA or TA = Matrix).
"""
from __future__ import annotations

import base64
import glob
import hashlib
import html as htmlmod
import json
import re
import sys
from pathlib import Path

import lxml.html
from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "pipeline" / "oqb" / "raw"
OUT = ROOT / "pipeline" / "out"
LETTERS = "ABCDE"


def frag(h: str):
    return lxml.html.fragment_fromstring(h or "<div></div>", create_parent="div")


def text_of(el) -> str:
    return re.sub(r"\s+", " ", el.text_content()).strip()


def save_data_uri(uri: str) -> str | None:
    m = re.match(r"data:image/([a-z+]+);base64,(.*)", uri, re.S)
    if not m:
        return None
    raw = base64.b64decode(m.group(2))
    ext = {"gif": "gif", "png": "png", "jpeg": "jpg", "svg+xml": "svg"}.get(m.group(1), "bin")
    name = hashlib.sha1(raw).hexdigest()[:16] + "." + ext
    p = ROOT / "content" / "images" / name
    if not p.exists():
        p.write_bytes(raw)
    return name


def clean(el, imap: dict, base: str) -> str:
    """Inner HTML of el, cleaned: MathJax output replaced by its MathML source (Chrome renders MathML),
    scripts and exam widgets removed, every image saved locally and pointed at /content/images/."""
    # MathJax keeps each formula's source in <script type="math/mml">; use it and drop the rendering.
    for sc in el.xpath('.//script[@type="math/mml"]'):
        try:
            mm = lxml.html.fragment_fromstring(sc.text or "", create_parent=False)
        except Exception:
            sc.drop_tree()
            continue
        mm.tail = sc.tail
        sc.getparent().replace(sc, mm)
    for bad in el.xpath('.//script|.//style|.//noscript|.//*[contains(@class,"MathJax_Preview")]'
                        '|.//*[contains(@class,"MJX_Assistive")]|.//*[contains(@class,"mjx-chtml")]'
                        '|.//*[contains(@class,"its-item-visually-hidden")]'
                        '|.//*[contains(@class,"ITSStrikeout")]|.//*[contains(@class,"strikeout")]'
                        '|.//*[contains(@class,"ITSStemSequence")]|.//input|.//button'):
        bad.drop_tree()
    for img in el.xpath(".//img"):
        src = img.get("src") or ""
        if src.startswith("data:"):
            name = save_data_uri(src)
        else:
            full = src if src.startswith("http") else base + src.replace("&amp;", "&")
            name = imap.get(full) or next((v for k, v in imap.items() if src and k.endswith(src.split("urid=")[-1])), None)
        if name:
            img.set("src", f"/content/images/{name}")
            img.set("style", "vertical-align:middle")
        for a in list(img.attrib):
            if a.startswith("on") or a in ("draggable", "unselectable", "ondragstart"):
                del img.attrib[a]
    for e in el.xpath(".//*"):
        for a in list(e.attrib):
            if a.startswith("on") or a in ("id", "itemseq", "selelm", "tabindex", "aria-hidden"):
                del e.attrib[a]
        if "white-space: pre-wrap" in (e.get("style") or ""):
            del e.attrib["style"]
    parts = [htmlmod.escape(el.text)] if el.text and el.text.strip() else []
    parts += [etree.tostring(c, encoding="unicode", method="html") for c in el]
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def item_doc(cap: dict):
    """The frame holding the item (the one with CurrentItems), plus the passage frame if any."""
    item_html, passage_html = cap["html"], None
    for f in cap.get("frames", []):
        if f["name"] == "ITSElementDisplay":
            item_html = f["html"]
        elif f["name"] == "passage":
            passage_html = f["html"]
    return frag(item_html), (frag(passage_html) if passage_html else None)


BASE = "https://www.starttest.com/ITDVersions/26.0.0.0/"


def parse(cap: dict) -> dict | None:
    code = cap.get("code")
    hid = cap.get("hidden", {})
    if not code:
        return None
    imap = cap.get("image_map", {})
    doc, pas = item_doc(cap)
    stem_el = doc.xpath('.//*[contains(@class,"ITSStemText")]')
    ta_sort = None
    bloc = doc.xpath('.//*[@id="bloc_container"]')
    if bloc:  # Table Analysis: one table image per sort order, chosen with a "Sort by" menu
        labels = [text_of(o) for o in bloc[0].xpath(".//select/option") if text_of(o) != "Select..."]
        views = [clean(dv, imap, BASE) for dv in bloc[0].xpath('.//*[contains(@class,"myDiv")]')]
        ta_sort = {"labels": labels, "views": views}
        ph = lxml.html.fragment_fromstring('<div class="ta-table"></div>')
        ph.tail = bloc[0].tail
        bloc[0].getparent().replace(bloc[0], ph)
    rat_el = doc.xpath('.//*[contains(@class,"ItemRationaleText")]')
    it: dict = {"oqb_code": code, "seq": cap.get("seq"), "iw": cap.get("iw"),
                "stem_html": clean(stem_el[0], imap, BASE) if stem_el else "",
                "explanation_html": clean(rat_el[0], imap, BASE) if rat_el else None}
    if ta_sort:
        it["ta_sort"] = ta_sort
    prefix = code[:4]
    key = hid.get("Key1", "")
    set_m = re.match(r"^(.*)-(\d+)$", code)
    if set_m:
        it["set_code"], it["set_pos"] = set_m.group(1), int(set_m.group(2))
    iw = cap.get("iw")
    if iw == "MultipleChoice":
        opts = doc.xpath('.//*[contains(concat(" ", normalize-space(@class), " "), " ITSMCOptionText ")'
                         ' or contains(concat(" ", normalize-space(@class), " "), " ITSMCOptionTextOn ")]')
        it["choices"] = [clean(o, imap, BASE) for o in opts]
        it["answer"] = LETTERS[int(key) - 1] if key.isdigit() and 1 <= int(key) <= len(opts) else None
        if prefix == "Q187":
            it["type"], it["section"] = "PS", "Q"
        elif prefix == "D187":
            it["type"], it["section"] = "DS", "DI"
        elif prefix == "V188":
            it["type"], it["section"] = ("RC" if set_m else "CR"), "V"
        else:
            it["type"], it["section"] = ("MSR" if pas is not None else "MC?"), "DI"
        if it["type"] == "DS":
            st = doc.xpath('.//*[contains(@class,"ITSStemText")]//ol/li|.//*[contains(@class,"ITSStemText")]//table//tr')
            it["ds_note"] = "statements inside stem"
    elif iw == "Matrix":
        tbl = doc.xpath('.//table[contains(@class,"ITSMatrixTable")]')
        rows = tbl[0].xpath(".//tr") if tbl else []
        hdr = [clean(td, imap, BASE) for td in rows[0].xpath("./td") if "ITSMatrixLabel" in (td.get("class") or "")] if rows else []
        opts = []
        for r in rows[1:]:
            labels = [clean(td, imap, BASE) for td in r.xpath("./td") if "ITSMatrixLabel" in (td.get("class") or "")]
            opts.append(labels)
        parts = [x for x in key.split(",") if x]
        nkeys = [hid[k] for k in sorted(hid) if re.match(r"^Key\d+$", k)]
        it["matrix_keys"] = nkeys
        it["section"] = "DI"
        if parts and len(parts) == len(opts):
            # one choice per statement row (Yes/No, True/False, ...): Table Analysis or an MSR statement set
            it["type"] = "MSR" if pas is not None else "TA"
            it["columns"], it["options"] = hdr, opts
            it["answer"] = [int(x) - 1 for x in parts]
            it["grid"] = "rows"
        else:
            # Two-Part Analysis style: one choice per answer column from a list of options
            k = len(parts) or 2
            it["type"] = "MSR" if pas is not None else "TPA"
            it["columns"], it["option_headers"], it["options"] = hdr[:k], hdr[k:], opts
            it["answer"] = [int(x) - 1 for x in parts] if parts else None
    elif iw == "Interlinear":
        it["type"], it["section"] = "GI", "DI"
        sels = doc.xpath(".//select")
        it["dropdowns"] = [[text_of(o) for o in s.xpath("./option") if text_of(o) != "Select..."] for s in sels]
        direc = doc.xpath('.//*[contains(@class,"ITSDirection")]')
        if direc:
            for k, sel in enumerate(direc[0].xpath(".//select")):
                ph = lxml.html.fragment_fromstring(f'<span class="gi-dd" data-i="{k}"></span>')
                ph.tail = sel.tail
                sel.getparent().replace(sel, ph)
            it["gi_html"] = clean(direc[0], imap, BASE)
        it["answer"] = [int(x[1:]) - 1 for x in key.split(",") if x]
    else:
        it["type"], it["section"] = f"?{iw}", "?"
    if pas is not None:
        tabs = pas.xpath('.//*[contains(@class,"tablinks")]')
        bodies = pas.xpath('.//*[contains(@class,"tabcontent")]')
        if tabs and bodies:
            it["tabs"] = [{"title": text_of(t), "html": clean(b, imap, BASE)} for t, b in zip(tabs, bodies)]
        else:
            it["passage_html"] = clean(pas, imap, BASE)
    return it


def main() -> int:
    out, bad = [], []
    for f in sorted(RAW.glob("*.json")):
        cap = json.loads(f.read_text())
        it = parse(cap)
        if not it:
            bad.append(f.name)
            continue
        out.append(it)
    OUT.mkdir(exist_ok=True)
    (OUT / "oqb_items.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    from collections import Counter
    print(len(out), "parsed;", Counter(i["type"] for i in out), "unparsed:", bad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
