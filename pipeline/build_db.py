"""Build or refresh data/trainer.db from the extracted book items.

Safe to re-run: content columns are refreshed, pool states that history has set (practice_used, exam_used)
are kept, and the reserve split is frozen in pipeline/reserve_split.json (item ids only) once made.
Writes a counts-only report to pipeline/review/phase0_report.md.
"""
from __future__ import annotations

import csv
import json
import os
import pickle
import random
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

import lxml.html

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_book as E  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DB = Path(os.environ.get("GMAT_DB", ROOT / "data" / "trainer.db"))
OUT = ROOT / "pipeline" / "out"
REVIEW = ROOT / "pipeline" / "review"
SPLIT = ROOT / "pipeline" / "reserve_split.json"
LEAN = ROOT.parent / "GMAT Book" / "GMATOfficial2627_lean.pdf"
OLD = ROOT.parent / "GMAT Trainer" / "data"

EXPECTED = {"PS": 293, "DS": 143, "TPA": 68, "RC": 140, "CR": 206}
SEED = 20261201
RESERVE_SHARE = 0.40
BAND_CENTRE = {"E": -1.0, "M": 0.0, "H": 1.0}


def plain(html: str | None) -> str:
    if not html:
        return ""
    el = lxml.html.fragment_fromstring(html, create_parent="div")
    alts = " ".join(i.get("alt") or "" for i in el.xpath(".//img"))
    return el.text_content() + " " + alts


def passage_plain(html: str | None) -> str:
    """Passage text without the book's line-number labels."""
    html = re.sub(r'<span class="?label"?>[^<]*</span>', " ", html or "")
    return plain(re.sub(r"<br\s*/?>", " ", html))


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def book_index() -> dict[int, dict]:
    s = (ROOT / "pipeline" / "cache" / "9.0.html").read_text(encoding="utf-8")
    root = E.parse_region(s)
    out = {}
    for tr in root.xpath(".//tr"):
        c = [E.text_of(x) for x in tr.xpath("./td|./th")]
        if len(c) == 6 and c[0] in ("Easy", "Medium", "Hard"):
            out[int(c[2])] = {"difficulty": c[0][0], "concept": c[1], "oqb_id": c[3],
                              "page": int(c[4]), "expl_page": int(c[5])}
    return out


def lean_text() -> str:
    cache = OUT / "lean_text.pkl"
    if cache.exists():
        pages = pickle.loads(cache.read_bytes())
    else:
        from pypdf import PdfReader
        pages = [p.extract_text() or "" for p in PdfReader(str(LEAN)).pages]
        cache.write_bytes(pickle.dumps(pages))
    return " " + norm(" ".join(pages)) + " "


def is_burned(book_no: int, stem_norm: str, passage_norm: str, lean: str) -> bool:
    """Burned if the lean PDF prints this question (its number followed by the stem's opening words),
    or, for Reading Comprehension, prints its passage (the whole set is then compromised).
    Matching loose word runs instead gives false hits on stock phrasing ("which of the following...")."""
    w = stem_norm.split()
    if w and f" {book_no} " + " ".join(w[:8]) + " " in lean:
        return True
    pw = passage_norm.split()
    if len(pw) >= 20:
        return any(" " + " ".join(pw[i:i + 20]) + " " in lean for i in range(0, min(len(pw) - 19, 60), 10))
    return False


def assign_b(items: list[dict]) -> None:
    """Band centre, spread ±0.3 by position within the band (the book orders by difficulty)."""
    groups = defaultdict(list)
    for it in items:
        groups[(it["type"], it["difficulty"])].append(it)
    for g in groups.values():
        g.sort(key=lambda x: x["book_no"])
        n = len(g)
        for r, it in enumerate(g):
            spread = (r / (n - 1) - 0.5) * 0.6 if n > 1 else 0.0
            it["b"] = round(BAND_CENTRE[it["difficulty"]] + spread, 3)


def reserve_split(items: list[dict]) -> set[str]:
    """40% of each type, stratified by difficulty, RC passages kept whole. Frozen once written."""
    if SPLIT.exists():
        return set(json.loads(SPLIT.read_text())["reserve"])
    rng = random.Random(SEED)
    units = defaultdict(list)  # (type, difficulty) -> list of unit (list of ids)
    by_set = defaultdict(list)
    for it in items:
        if it["burned"]:
            continue
        if it.get("set_id"):
            by_set[it["set_id"]].append(it)
        else:
            units[(it["type"], it["difficulty"])].append([it["id"]])
    for sid, members in by_set.items():
        d = Counter(m["difficulty"] for m in members).most_common(1)[0][0]
        units[(members[0]["type"], d)].append([m["id"] for m in members])
    reserve = []
    for key in sorted(units):
        us = sorted(units[key])
        rng.shuffle(us)
        total = sum(len(u) for u in us)
        target, taken = round(total * RESERVE_SHARE), 0
        for u in us:
            if taken + len(u) <= target or (taken < target and abs(target - taken - len(u)) < abs(target - taken)):
                reserve += u
                taken += len(u)
    SPLIT.write_text(json.dumps({"seed": SEED, "share": RESERVE_SHARE, "reserve": sorted(reserve)}, indent=0))
    return set(reserve)


def content_of(it: dict) -> dict:
    keys = ("choices", "statements", "columns", "option_headers", "options", "option_rows_per_option", "stem_after_html")
    return {k: it[k] for k in keys if k in it}


def main() -> int:
    raw = json.loads((OUT / "book_items.json").read_text(encoding="utf-8"))
    idx = book_index()
    lean = lean_text()
    problems = []

    items = []
    for r in raw:
        n = r["book_no"]
        meta = idx.get(n)
        if not meta:
            problems.append(f"{n}: not in the book index")
            continue
        stem_plain = plain(r.get("stem_html")) + " " + " ".join(plain(s) for s in r.get("statements", []))
        full = stem_plain + " " + " ".join(plain(c) if isinstance(c, str) else " ".join(plain(x) for x in c)
                                        for c in r.get("choices", []) + r.get("options", []))
        it = {**r, **meta, "id": f"OG{n:04d}", "norm_text": norm(full), "stem_norm": norm(stem_plain)}
        it["burned"] = is_burned(n, it["stem_norm"], norm(passage_plain(r.get("passage_html"))), lean)
        if r["type"] == "TPA":
            ok = isinstance(r.get("answer"), list) and len(r["answer"]) == 2 and None not in r["answer"]
        else:
            ok = r.get("answer_key") is not None and r.get("answer_key") == r.get("answer_expl")
        it["verify_status"] = "key_agrees" if ok else "key_mismatch"
        if not ok:
            problems.append(f"{it['id']}: answer key and explanation disagree or answer unresolved")
        items.append(it)

    counts = Counter(i["type"] for i in items)
    for t, want in EXPECTED.items():
        if counts[t] != want:
            problems.append(f"count {t}: {counts[t]} extracted, {want} expected")
    if len(items) != 850:
        problems.append(f"total {len(items)} != 850")

    assign_b(items)
    reserve = reserve_split(items)

    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript((ROOT / "pipeline" / "schema.sql").read_text())
    cols = {r[1] for r in con.execute("PRAGMA table_info(items)")}
    if "hint" not in cols:  # databases built before hints existed
        con.execute("ALTER TABLE items ADD COLUMN hint TEXT")
    existing = dict(con.execute("SELECT id, pool FROM items"))
    with con:
        for sid in sorted({i["set_id"] for i in items if i.get("set_id")}):
            p = next(i for i in items if i.get("set_id") == sid)
            members = [i for i in items if i.get("set_id") == sid]
            line_refs = any(re.search(r"\blines? \d", i["norm_text"]) for i in members)
            con.execute("INSERT INTO sets(id, type, passage_html, passage_book_html, meta_json) VALUES (?,?,?,?,?) "
                        "ON CONFLICT(id) DO UPDATE SET passage_html=excluded.passage_html, "
                        "passage_book_html=excluded.passage_book_html, meta_json=excluded.meta_json",
                        (sid, p["type"], p.get("passage_flow_html"), p.get("passage_html"),
                         json.dumps({"line_refs": line_refs})))
        set_pos = defaultdict(int)
        for it in sorted(items, key=lambda x: x["book_no"]):
            pos = None
            if it.get("set_id"):
                set_pos[it["set_id"]] += 1
                pos = set_pos[it["set_id"]]
            pool = "burned" if it["burned"] else ("reserve" if it["id"] in reserve else "fresh")
            old = existing.get(it["id"])
            if old in ("practice_used", "exam_used"):
                pool = "burned" if it["burned"] and old == "practice_used" else old
            con.execute(
                """INSERT INTO items(id, source, book_no, oqb_id, section, type, difficulty, b, set_id, set_pos,
                   concept, topic, stem_html, content_json, answer_json, explanation_html, page, expl_page,
                   norm_text, pool, verify_status)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET section=excluded.section, type=excluded.type,
                   difficulty=excluded.difficulty, b=excluded.b, set_id=excluded.set_id, set_pos=excluded.set_pos,
                   concept=excluded.concept, topic=excluded.topic, stem_html=excluded.stem_html,
                   content_json=excluded.content_json, answer_json=excluded.answer_json,
                   explanation_html=excluded.explanation_html, page=excluded.page, expl_page=excluded.expl_page,
                   norm_text=excluded.norm_text, pool=excluded.pool, verify_status=excluded.verify_status""",
                (it["id"], "book", it["book_no"], it["oqb_id"], it["section"], it["type"], it["difficulty"],
                 it["b"], it.get("set_id"), pos, it["concept"], it.get("topic"), it["stem_html"],
                 json.dumps(content_of(it), ensure_ascii=False), json.dumps(it["answer"]),
                 it.get("explanation_html"), it["page"], it["expl_page"], it["norm_text"], pool,
                 it["verify_status"]))
        hints_path = ROOT / "pipeline" / "hints" / "hints.json"
        if hints_path.exists():
            for iid, h in json.loads(hints_path.read_text()).items():
                con.execute("UPDATE items SET hint=? WHERE id=?", (h, iid))
        import_archive(con)
    summary = con.execute("SELECT type, difficulty, pool, COUNT(*) FROM items GROUP BY 1,2,3 ORDER BY 1,2,3").fetchall()
    con.close()

    REVIEW.mkdir(exist_ok=True)
    lines = ["# Phase 0 report (counts only)", "",
             f"Items: {len(items)}  " + ", ".join(f"{t} {counts[t]}" for t in EXPECTED), "",
             f"Burned (text found in the lean PDF): {sum(i['burned'] for i in items)}", "",
             "| type | band | pool | n |", "|---|---|---|---|"]
    lines += [f"| {t} | {d} | {p} | {n} |" for t, d, p, n in summary]
    lines += ["", "## Problems", ""] + ([f"- {p}" for p in problems] or ["None."])
    (REVIEW / "phase0_report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 1 if problems else 0


def import_archive(con: sqlite3.Connection) -> None:
    q = OLD / "questions.json"
    if q.exists():
        data = json.loads(q.read_text(encoding="utf-8"))
        rows = data if isinstance(data, list) else data.get("questions", [])
        for i, r in enumerate(rows):
            con.execute("INSERT OR REPLACE INTO archive_questions VALUES (?,?)",
                        (str(r.get("id", i)) if isinstance(r, dict) else str(i), json.dumps(r, ensure_ascii=False)))
    for name, table in (("attempts.csv", "archive_attempts"), ("runs.csv", "archive_runs")):
        p = OLD / name
        if p.exists():
            with p.open(newline="", encoding="utf-8") as f:
                for i, r in enumerate(csv.DictReader(f)):
                    con.execute(f"INSERT OR REPLACE INTO {table} VALUES (?,?)", (i, json.dumps(r, ensure_ascii=False)))


if __name__ == "__main__":
    sys.exit(main())
