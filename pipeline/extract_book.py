"""Extract the 850 book questions from the decoded eBook pages into pipeline/out/book_items.json.

Images (base64 data URIs) are written to content/images/<hash>.<ext> and referenced as /content/images/...
Every question is read twice: from the practice section (stem, choices) and from the answer-explanations
section (explanation, stated answer). The answer key section gives a third, independent answer.
"""
from __future__ import annotations

import base64
import hashlib
import html as htmlmod
import json
import re
import sys
from pathlib import Path

import lxml.html
from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "pipeline" / "cache"
OUT = ROOT / "pipeline" / "out"
IMAGES = ROOT / "content" / "images"

# type -> (cache file, practice heading, key heading, explanations heading, next heading or None)
REGIONS = {
    "PS": ("4.4", "4.2 Practice Questions", "4.3 Answer Key", "4.4 Answer Explanations", None),
    "DS": ("6.9", "6.4 Practice Questions: Data Sufficiency", "6.5 Answer Key: Data Sufficiency",
           "6.6 Answer Explanations: Data Sufficiency", "6.7 Practice Questions: Two-Part Analysis"),
    "TPA": ("6.9", "6.7 Practice Questions: Two-Part Analysis", "6.8 Answer Key: Two-Part Analysis",
            "6.9 Answer Explanations: Two-Part Analysis", None),
    "RC": ("8.9", "8.4 Practice Questions: Reading Comprehension", "8.5 Answer Key: Reading Comprehension",
           "8.6 Answer Explanations: Reading Comprehension", "8.7 Practice Questions: Critical Reasoning"),
    "CR": ("8.9", "8.7 Practice Questions: Critical Reasoning", "8.8 Answer Key: Critical Reasoning",
           "8.9 Answer Explanations: Critical Reasoning", None),
}
SECTION = {"PS": "Q", "DS": "DI", "TPA": "DI", "RC": "V", "CR": "V"}
LETTERS = "ABCDE"
DS_CHOICES = [
    "Statement (1) ALONE is sufficient, but statement (2) alone is not sufficient.",
    "Statement (2) ALONE is sufficient, but statement (1) alone is not sufficient.",
    "BOTH statements TOGETHER are sufficient, but NEITHER statement ALONE is sufficient.",
    "EACH statement ALONE is sufficient.",
    "Statements (1) and (2) TOGETHER are NOT sufficient.",
]

DATA_URI = re.compile(r'src=(["\']?)data:image/([a-zA-Z+.-]+);base64,([A-Za-z0-9+/=]+)\1')
EXT = {"png": "png", "jpeg": "jpg", "jpg": "jpg", "gif": "gif", "svg+xml": "svg", "webp": "webp"}


SF_DEF = re.compile(r"--sf-img-(\d+):\s*url\([\"']?(data:image/[^\"')]+)[\"']?\)")
SF_IMG = re.compile(r"""<img\b(?:[^>"']|"[^"]*"|'[^']*')*>""")
SF_VAR = re.compile(r"var\(--sf-img-(\d+)\)")


def resolve_sf_vars(s: str) -> str:
    """SingleFile stores some images as a blank SVG placeholder whose real picture is a CSS variable."""
    defs = {m.group(1): m.group(2) for m in SF_DEF.finditer(s)}

    def repl(m: re.Match) -> str:
        tag = m.group(0)
        v = SF_VAR.search(tag)
        uri = defs.get(v.group(1)) if v else None
        if not uri:
            return tag
        alt = re.search(r'alt=("[^"]*"|\'[^\']*\')', tag)
        h = re.search(r"height:([\d.]+em)", tag)
        style = f' style="vertical-align:middle;height:{h.group(1)}"' if h else ""
        return f'<img src="{uri}"' + (f" alt={alt.group(1)}" if alt else "") + style + ">"

    return SF_IMG.sub(repl, s)


def save_images(s: str) -> str:
    IMAGES.mkdir(parents=True, exist_ok=True)
    s = resolve_sf_vars(s)

    def repl(m: re.Match) -> str:
        data = base64.b64decode(m.group(3))
        name = hashlib.sha1(data).hexdigest()[:16] + "." + EXT.get(m.group(2).lower(), "bin")
        p = IMAGES / name
        if not p.exists():
            p.write_bytes(data)
        return f'src="/content/images/{name}"'

    return DATA_URI.sub(repl, s)


def heading_pos(s: str, text: str) -> int:
    m = re.search(r"<h2[^>]*>\s*" + re.escape(text) + r"\s*</h2>", s)
    if not m:
        raise SystemExit(f"heading not found: {text}")
    return m.start()


def inner(el) -> str:
    """Inner HTML of an element."""
    parts = [htmlmod.escape(el.text)] if el.text else []
    for c in el:
        parts.append(etree.tostring(c, encoding="unicode", method="html"))
    return "".join(parts).strip()


def outer(el) -> str:
    s = etree.tostring(el, encoding="unicode", method="html", with_tail=False)
    return s.strip()


def text_of(el) -> str:
    return re.sub(r"\s+", " ", el.text_content()).strip()


def strip_pagebreaks(root) -> None:
    for sp in root.xpath('.//span[@role="doc-pagebreak"]'):
        parent = sp.getparent()
        if sp.tail:
            prev = sp.getprevious()
            if prev is not None:
                prev.tail = (prev.tail or "") + sp.tail
            else:
                parent.text = (parent.text or "") + sp.tail
        parent.remove(sp)


def parse_region(fragment: str):
    root = lxml.html.fragment_fromstring(fragment, create_parent="div")
    strip_pagebreaks(root)
    return root


def question_lis(root) -> dict[int, object]:
    """Map book number -> <li> for every top-level numbered question list in the region."""
    out: dict[int, object] = {}
    nxt = None
    headers = [int(x) for x in re.findall(r"Questions (\d+)\s*(?:to|–|-)\s*\d+",
                                            text_of(root))]
    first = headers[0] if headers else 1
    for ol in root.xpath('.//ol[contains(concat(" ", @class, " "), " decimal ")][not(ancestor::li)]'):
        n = int(ol.get("start")) if ol.get("start") else (nxt if nxt is not None else first)
        for li in ol.xpath("./li"):
            if li.get("value"):
                n = int(li.get("value"))
            out[n] = li
            n += 1
        nxt = n
    return out


def parse_key(fragment: str, kind: str) -> dict[int, object]:
    txt = htmlmod.unescape(re.sub(r"<[^>]+>", "\n", fragment))
    key: dict[int, object] = {}
    if kind == "TPA":
        # Key is a table: "437." | column-1 answer | column-2 answer (text or maths image)
        root = parse_region(fragment)
        for tr in root.xpath(".//tr"):
            cells = tr.xpath("./td|./th")
            m = re.match(r"^(\d{3})\.$", text_of(cells[0])) if cells else None
            if m and len(cells) >= 3:
                key[int(m.group(1))] = [norm_cell(cells[1]), norm_cell(cells[2])]
        return key
    for m in re.finditer(r"(?m)^\s*(\d{1,3})\.\s*([A-E])\s*$", txt):
        key[int(m.group(1))] = m.group(2)
    return key


def norm_cell(el) -> str:
    """Comparable form of a cell: its text plus the alt text of any maths images."""
    alts = " ".join(i.get("alt") or "" for i in el.xpath(".//img"))
    t = (text_of(el) + " " + alts).lower().replace("en dash", "minus")
    t = re.sub(r"\b(bold|italic)\b", " ", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def norm_html(h: str) -> str:
    return norm_cell(lxml.html.fragment_fromstring(h or "<span></span>", create_parent="div"))


def squash(s: str) -> str:
    s = re.sub(r"^[a-e] ", "", s)  # options printed with a leading letter, e.g. "B less than ..."
    return s.replace(" ", "").replace("archaeolog", "archeolog")


def match_option(want: str, normed: list[str]) -> int | None:
    """Index of the option the key names: exact, then squashed, then ordinal, then close match."""
    import difflib

    if want in normed and normed.count(want) == 1:
        return normed.index(want)
    w = squash(want)
    sq = [squash(o) for o in normed]
    if sq.count(w) == 1:
        return sq.index(w)
    m = re.match(r"^(\d)(?:st|nd|rd|th) selection$", want)
    if m:
        return int(m.group(1)) - 1
    scores = [difflib.SequenceMatcher(None, w, o).ratio() for o in sq]
    best = max(scores, default=0)
    if best > 0.9 and scores.count(best) == 1:
        return scores.index(best)
    return None


def group_options(it: dict, size: int) -> None:
    """Some TPA tables list each selectable option as a block of rows (e.g. a survey's five results)."""
    rows = it["options"]
    it["options"] = [[c for r in rows[i:i + size] for c in r] for i in range(0, len(rows), size)]
    it["option_rows_per_option"] = size


def key_from_explanation(it: dict) -> list[str]:
    """Take each column's answer from the explanation's 'The correct answer is ...' lines."""
    root = lxml.html.fragment_fromstring(it["explanation_html"], create_parent="div")
    out = []
    for p in root.xpath(".//p"):
        if text_of(p).startswith("The correct answer is"):
            for b in p.xpath(".//b"):  # drop the bold lead-in so only the answer remains
                if "correct answer" in text_of(b):
                    b.drop_tree()
            out.append(norm_cell(p))
    return out


TPA_GROUPED = {477: 5}
TPA_KEY_FROM_EXPL = {455: key_from_explanation}


ANSWER_RE = re.compile(r"The correct answer is\s+([A-E])\b")


def topic_of(nodes) -> str | None:
    for n in nodes:
        if n.tag == "p" and n.xpath('.//span[contains(@class,"blue1")]'):
            return text_of(n)
    return None


def split_choices(li):
    """Return (stem_nodes, choices_ol) for a multiple-choice item."""
    kids = [c for c in li if isinstance(c.tag, str)]
    for i, c in enumerate(kids):
        if c.tag == "ol" and "upper-alpha" in (c.get("class") or ""):
            return kids[:i], c, kids[i + 1:]
    return kids, None, []


def lead_text(li) -> str:
    return (htmlmod.escape(li.text.strip()) if li.text and li.text.strip() else "")


def extract_type(kind: str, s: str) -> tuple[list[dict], list[str]]:
    probs: list[str] = []
    fname, h_prac, h_key, h_exp, h_next = REGIONS[kind]
    a, b, c = heading_pos(s, h_prac), heading_pos(s, h_key), heading_pos(s, h_exp)
    d = heading_pos(s, h_next) if h_next else len(s)
    prac_root = parse_region(s[a:b])
    exp_root = parse_region(s[c:d])
    key = parse_key(s[b:c], kind)
    prac = question_lis(prac_root)
    expl = question_lis(exp_root)

    passages: dict[int, tuple[int, str]] = {}
    if kind == "RC":
        passages = rc_passages(prac_root)

    items = []
    for n in sorted(prac):
        li = prac[n]
        it: dict = {"book_no": n, "type": kind, "section": SECTION[kind]}
        stem_nodes, ch_ol, rest = split_choices(li)
        if kind in ("PS", "CR", "RC"):
            if ch_ol is None:
                probs.append(f"{kind} {n}: no choices")
                continue
            it["choices"] = [inner(x) for x in ch_ol.xpath("./li")]
            it["stem_html"] = lead_text(li) + "".join(outer(x) for x in stem_nodes)
        elif kind == "DS":
            kids = [x for x in li if isinstance(x.tag, str)]
            st = [x for x in kids if x.tag == "ol"]
            if not st:
                probs.append(f"DS {n}: no statements")
                continue
            idx = kids.index(st[0])
            it["stem_html"] = lead_text(li) + "".join(outer(x) for x in kids[:idx])
            it["statements"] = [inner(x) for x in st[0].xpath("./li")]
            it["choices"] = DS_CHOICES
            if len(it["statements"]) != 2:
                probs.append(f"DS {n}: {len(it['statements'])} statements")
        elif kind == "TPA":
            kids = [x for x in li if isinstance(x.tag, str)]
            tabs = [x for x in kids if x.tag == "table"]
            if not tabs:
                probs.append(f"TPA {n}: no table")
                continue
            t = tabs[-1]
            idx = kids.index(t)
            it["stem_html"] = lead_text(li) + "".join(outer(x) for x in kids[:idx])
            rows = t.xpath(".//tr")
            # Header row: two answer-column labels, then the label(s) of the option column(s).
            hdr = rows[0].xpath("./td|./th")
            it["columns"] = [inner(x) for x in hdr[:2]]
            it["option_headers"] = [inner(x) for x in hdr[2:]]
            opts = []
            k = max(1, len(it["option_headers"]))
            for r in rows[1:]:
                cells = r.xpath("./td|./th")[-k:]
                if any(text_of(x) or x.xpath(".//img") for x in cells):
                    opts.append([inner(x) for x in cells])
            it["options"] = opts
            if len(hdr) < 2 or len(opts) < 3:
                probs.append(f"TPA {n}: table shape {len(hdr)} header cells, {len(opts)} options")
            after = kids[idx + 1:]
            if after:
                it["stem_after_html"] = "".join(outer(x) for x in after)
        # explanation
        e = expl.get(n)
        if e is None:
            probs.append(f"{kind} {n}: no explanation")
        else:
            ekids = [x for x in e if isinstance(x.tag, str)]
            if kind == "TPA":
                tb = [x for x in ekids if x.tag == "table"]
                cut = ekids.index(tb[-1]) + 1 if tb else 0
            elif kind == "DS":
                ols = [x for x in ekids if x.tag == "ol"]
                cut = ekids.index(ols[0]) + 1 if ols else 0
            else:
                _, eo, _ = split_choices(e)
                cut = ekids.index(eo) + 1 if eo is not None else 0
            body = ekids[cut:]
            it["topic"] = topic_of(body)
            it["explanation_html"] = "".join(outer(x) for x in body)
            etext = " ".join(text_of(x) for x in body)
            if kind == "TPA":
                ans = re.findall(r"The correct answer is\s+(.+?)\.(?:\s|$)", etext)
                it["answer_expl"] = ans
            else:
                ans = ANSWER_RE.findall(etext)
                it["answer_expl"] = ans[-1] if ans else None
        it["answer_key"] = key.get(n)
        if kind == "TPA":
            # Resolve the key to option indices: [index for column 1, index for column 2]
            if n in TPA_GROUPED:
                group_options(it, TPA_GROUPED[n])
            normed = [" ".join(norm_html(c) for c in o) for o in it.get("options", [])]
            keys = it["answer_key"] or []
            if n in TPA_KEY_FROM_EXPL:  # the printed key's images are wrong; the explanation's are right
                keys = TPA_KEY_FROM_EXPL[n](it)
            idx = [match_option(want, normed) for want in keys]
            it["answer"] = idx
            if len(idx) != 2 or None in idx:
                probs.append(f"TPA {n}: key not matched to options ({idx})")
        else:
            it["answer"] = it["answer_key"]
        if kind == "RC":
            for (lo, hi), (pid, phtml, pflow) in passages.items():
                if lo <= n <= hi:
                    it["set_id"] = f"RC{lo:03d}"
                    it["passage_html"] = phtml
                    it["passage_flow_html"] = pflow
            if "set_id" not in it:
                probs.append(f"RC {n}: no passage")
        items.append(it)
    return items, probs


def flow_passage(nodes) -> str:
    """The passage as the exam shows it: paragraphs of flowing text, no line breaks or line numbers.
    The book prints fixed lines and does not mark paragraphs, so a paragraph is taken to end at a line
    that finishes a sentence and is clearly shorter than a full line."""
    lines: list[str] = []
    for n in nodes:
        for p in (n.xpath(".//p") if n.tag != "p" else [n]):
            frag = etree.tostring(p, encoding="unicode", method="html", with_tail=False)
            frag = re.sub(r'<span class="?label"?>[^<]*</span>', "", frag)
            frag = re.sub(r"^\s*<p[^>]*>|</p>\s*$", "", frag.strip())
            lines += [x.strip() for x in re.split(r"<br\s*/?>", frag) if x.strip()]
    if not lines:
        return ""
    plen = [len(re.sub(r"<[^>]+>", "", x)) for x in lines]
    full = sorted(plen)[len(plen) // 2]
    paras, cur = [], []
    for x, n in zip(lines, plen):
        cur.append(x)
        if re.search(r"[.?!][”’\"]?\s*$", re.sub(r"<[^>]+>", "", x)) and n < 0.75 * full:
            paras.append(" ".join(cur))
            cur = []
    if cur:
        paras.append(" ".join(cur))
    return "".join(f"<p>{p}</p>" for p in paras)


def rc_passages(root) -> dict:
    """The passage sits just before 'Questions 505–507 refer to the passage.' Book line numbers are kept
    (as span.label + br); the app shows them only for sets whose questions cite a line."""
    out = {}
    for p in root.xpath(".//p"):
        m = re.match(r"Questions (\d+)\s*[–-]\s*(\d+) refer to the passage", text_of(p))
        if not m:
            continue
        lo, hi = int(m.group(1)), int(m.group(2))
        nodes = []
        sib = p.getprevious()
        while sib is not None:
            t = text_of(sib)
            if sib.tag in ("ol", "h1", "h2", "h3") or re.match(r"Questions \d+", t):
                break
            nodes.insert(0, sib)
            sib = sib.getprevious()
        html = "".join(outer(n) for n in nodes)  # line labels kept: some questions cite "line N"
        out[(lo, hi)] = (f"RC{lo:03d}", html, flow_passage(nodes))
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    pages = {}
    for k in {"4.4", "6.9", "8.9"}:
        pages[k] = save_images((CACHE / f"{k}.html").read_text(encoding="utf-8"))
    all_items, all_probs = [], []
    for kind in REGIONS:
        items, probs = extract_type(kind, pages[REGIONS[kind][0]])
        all_items += items
        all_probs += probs
        print(f"{kind}: {len(items)} items, {len(probs)} problems")
    (OUT / "book_items.json").write_text(json.dumps(all_items, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "pipeline" / "review").mkdir(exist_ok=True)
    (ROOT / "pipeline" / "review" / "extract_problems.txt").write_text("\n".join(all_probs) + "\n")
    print("total", len(all_items), "problems", len(all_probs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
