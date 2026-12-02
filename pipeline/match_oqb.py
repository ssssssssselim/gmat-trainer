"""Match Question Bank items to book items by text. Writes pipeline/out/oqb_match.json and a counts-only
report to pipeline/review/oqb_match.md.

Text used: the stem's words only (no maths: the book stores maths as images with alt text, the bank as
images or MathML), plus the choices' words for multiple-choice items. A match needs a high similarity
within the same question type; ties and near misses are listed for review.
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import lxml.html

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "pipeline" / "out"
REVIEW = ROOT / "pipeline" / "review"
FAMILY = {"PS": "PS", "DS": "DS", "CR": "CR", "RC": "RC", "TPA": "TPA", "MSR": "MSR", "TA": "TA", "GI": "GI"}


def words(html: str | None) -> str:
    if not html:
        return ""
    el = lxml.html.fragment_fromstring(html, create_parent="div")
    for bad in el.xpath(".//img|.//math|.//*[local-name()='math']"):
        bad.drop_tree()
    t = el.text_content().lower()
    return re.sub(r"[^a-z]+", " ", t).strip()


def sig(it: dict) -> str:
    """Stem words (and statements); choices only for verbal multiple choice, where they are words too."""
    parts = [words(it.get("stem_html"))]
    for st in it.get("statements") or []:
        parts.append(words(st))
    if it["type"] in ("CR", "RC"):
        for c in it.get("choices") or []:
            parts.append(words(c))
    return " ".join(p for p in parts if p)[:900]


def main() -> int:
    book = json.loads((OUT / "book_items.json").read_text())
    bank = json.loads((OUT / "oqb_items.json").read_text())
    by_type = defaultdict(list)
    for b in book:
        by_type[b["type"]].append((b, sig(b)))
    matches, unmatched, weak = {}, [], []
    used = Counter()
    expl_cache: dict = {}

    def ew(it):
        k = id(it)
        if k not in expl_cache:
            expl_cache[k] = words(it.get("explanation_html"))[:1500]
        return expl_cache[k]

    for q in bank:
        s = sig(q)
        cands = by_type.get(q["type"], [])
        sm = difflib.SequenceMatcher(autojunk=False)
        sm.set_seq2(s)
        scored = []
        for b, bs in cands:
            sm.set_seq1(bs)
            if sm.quick_ratio() < 0.5:
                continue
            scored.append((sm.ratio(), b))
        scored.sort(key=lambda x: -x[0])
        # Twin questions share wording (e.g. "Which fraction is greatest?"), so look at the top few by stem,
        # then use the explanation's wording and the answer to pick the right one.
        best, best_key, detail = None, None, None
        for st, b in scored[:6]:
            em = difflib.SequenceMatcher(None, ew(q), ew(b), autojunk=False).ratio() if ew(q) and ew(b) else 0.0
            same = q.get("answer") is not None and q.get("answer") == b.get("answer")
            ok = same and (st >= 0.8 or em >= 0.85)
            key = (ok, same, max(st, em))
            if best_key is None or key > best_key:
                best, best_key, detail = b, key, (round(st, 3), round(em, 3))
        if best is not None and best_key[0]:
            matches[q["oqb_code"]] = {"book_no": best["book_no"], "stem": detail[0], "expl": detail[1]}
            used[best["book_no"]] += 1
        else:
            unmatched.append(q["oqb_code"])
            if best is not None and max(detail) >= 0.6:
                weak.append((q["oqb_code"], best["book_no"], detail))
    # answer agreement for matched pairs
    bmap = {b["book_no"]: b for b in book}
    disagree = []
    for q in bank:
        m = matches.get(q["oqb_code"])
        if m and q.get("answer") is not None and bmap[m["book_no"]].get("answer") is not None:
            if q["answer"] != bmap[m["book_no"]]["answer"]:
                disagree.append((q["oqb_code"], m["book_no"], q["answer"], bmap[m["book_no"]]["answer"]))
    dup = [n for n, k in used.items() if k > 1]
    missing = sorted(set(b["book_no"] for b in book) - set(used))
    res = {"matches": matches, "unmatched": unmatched, "weak": weak, "disagree": disagree,
           "book_missing_from_bank": missing, "book_matched_twice": dup}
    (OUT / "oqb_match.json").write_text(json.dumps(res, indent=1))
    t_bank = Counter(q["type"] for q in bank)
    t_new = Counter(q["type"] for q in bank if q["oqb_code"] in set(unmatched))
    lines = ["# Question Bank vs book (counts only)", "",
             f"Bank items parsed: {len(bank)}", f"Matched to a book question: {len(matches)}",
             f"Bank-only (new): {len(unmatched)}", f"Book questions not found in the bank: {len(missing)}",
             f"Book questions matched more than once: {len(dup)}",
             f"Matched pairs whose answers disagree: {len(disagree)}",
             f"Near misses to check by hand (similarity 0.6–0.85): {len(weak)}", "",
             "| type | in bank | new |", "|---|---|---|"]
    lines += [f"| {t} | {t_bank[t]} | {t_new[t]} |" for t in sorted(t_bank)]
    lines += ["", "Book questions not found: " + (", ".join(map(str, missing)) or "none")]
    REVIEW.mkdir(exist_ok=True)
    (REVIEW / "oqb_match.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
