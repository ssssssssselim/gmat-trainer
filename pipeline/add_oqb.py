"""Add the Question Bank's own questions to data/trainer.db and link bank codes to matched book items.

Run after parse_oqb.py and match_oqb.py. Safe to re-run: content is refreshed, pool states set by history
are kept, and the reserve split for bank items is frozen in pipeline/reserve_split_oqb.json (ids only).

- Matched book items get their bank code in items.bank_code.
- New items get ids QB_<bank code>, source 'oqb'.
- New Reading Comprehension questions whose passage is a book passage join that book set; other sets
  (RC and Multi-Source Reasoning) become new sets.
- Difficulty comes from pipeline/out/oqb_difficulty.json (bank code -> E/M/H) when present, else M.
"""
from __future__ import annotations

import json
import os
import random
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_db as B  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DB = Path(os.environ.get("GMAT_DB", ROOT / "data" / "trainer.db"))
OUT = ROOT / "pipeline" / "out"
SPLIT = Path(os.environ.get("GMAT_SPLIT_OQB", ROOT / "pipeline" / "reserve_split_oqb.json"))
SECTION = {"PS": "Q", "CR": "V", "RC": "V", "DS": "DI", "TPA": "DI", "MSR": "DI", "TA": "DI", "GI": "DI"}
CONTENT_KEYS = ("choices", "statements", "columns", "options", "grid", "dropdowns", "gi_html", "ta_sort")


def main() -> int:
    bank = json.loads((OUT / "oqb_items.json").read_text())
    match = json.loads((OUT / "oqb_match.json").read_text())["matches"]
    diff_path = OUT / "oqb_difficulty.json"
    diff = json.loads(diff_path.read_text()) if diff_path.exists() else {}
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    cols = {r[1] for r in con.execute("PRAGMA table_info(items)")}
    if "bank_code" not in cols:
        con.execute("ALTER TABLE items ADD COLUMN bank_code TEXT")
    if "hint" not in cols:
        con.execute("ALTER TABLE items ADD COLUMN hint TEXT")
    existing = dict(con.execute("SELECT id, pool FROM items"))
    book_set_of = {r["book_no"]: r["set_id"] for r in con.execute("SELECT book_no, set_id FROM items WHERE source='book'")}

    # 1. link matched book items
    with con:
        for code, m in match.items():
            con.execute("UPDATE items SET bank_code=? WHERE book_no=?", (code, m["book_no"]))

    # 2. decide the set for each new set member
    by_set = defaultdict(list)
    for q in bank:
        if q.get("set_code"):
            by_set[q["set_code"]].append(q)
    set_target: dict[str, str] = {}
    for sc, members in by_set.items():
        book_sets = {book_set_of[match[m["oqb_code"]]["book_no"]] for m in members if m["oqb_code"] in match}
        book_sets.discard(None)
        set_target[sc] = sorted(book_sets)[0] if book_sets else f"{'MSR' if members[0]['type'] == 'MSR' else 'RC'}_{sc}"

    new = [q for q in bank if q["oqb_code"] not in match and q["type"] in SECTION]
    lean = B.lean_text()
    rows = []
    for q in new:
        d = diff.get(q["oqb_code"], "M")
        it = {
            "id": "QB_" + q["oqb_code"], "type": q["type"], "section": SECTION[q["type"]], "difficulty": d,
            "bank_code": q["oqb_code"], "stem_html": q["stem_html"] or "",
            "content": {k: q[k] for k in CONTENT_KEYS if q.get(k) is not None},
            "answer": q.get("answer"), "explanation_html": q.get("explanation_html"),
            "set_id": set_target.get(q.get("set_code")) if q.get("set_code") else None,
            "set_pos": q.get("set_pos"), "q": q,
        }
        if it["answer"] is None:
            print("no answer:", q["oqb_code"], q["type"])
            continue
        text = B.plain(it["stem_html"]) + " " + " ".join(
            B.plain(c) if isinstance(c, str) else " ".join(B.plain(x) for x in c)
            for c in it["content"].get("choices", []) + it["content"].get("options", []))
        it["norm_text"] = B.norm(text)
        m = re.search(r"<h4[^>]*>(.*?)</h4>|<p><strong>([^<]{3,60})</strong>", it["explanation_html"] or "")
        it["topic"] = re.sub(r"<[^>]+>|\s+", " ", (m.group(1) or m.group(2))).strip() if m else None
        it["burned"] = B.is_burned(-1, B.norm(B.plain(it["stem_html"])), B.norm(B.passage_plain(q.get("passage_html"))), lean)
        rows.append(it)

    # difficulty → b: band centre (no position spread for bank items)
    for it in rows:
        it["b"] = B.BAND_CENTRE[it["difficulty"]]

    # 3. reserve split for new items (frozen once written); items joining a book set follow that set's pool
    if SPLIT.exists():
        reserve = set(json.loads(SPLIT.read_text())["reserve"])
    else:
        rng = random.Random(B.SEED + 1)
        units = defaultdict(list)
        grouped = defaultdict(list)
        for it in rows:
            if it["burned"] or (it["set_id"] and not it["set_id"].startswith(("RC_", "MSR_"))):
                continue
            if it["set_id"]:
                grouped[it["set_id"]].append(it)
            else:
                units[(it["type"], it["difficulty"])].append([it["id"]])
        for sid, mem in grouped.items():
            dd = Counter(m["difficulty"] for m in mem).most_common(1)[0][0]
            units[(mem[0]["type"], dd)].append([m["id"] for m in mem])
        reserve = []
        for key in sorted(units):
            us = sorted(units[key])
            rng.shuffle(us)
            total = sum(len(u) for u in us)
            target, taken = round(total * B.RESERVE_SHARE), 0
            for u in us:
                if taken + len(u) <= target or (taken < target and abs(target - taken - len(u)) < abs(target - taken)):
                    reserve += u
                    taken += len(u)
        SPLIT.write_text(json.dumps({"seed": B.SEED + 1, "share": B.RESERVE_SHARE, "reserve": sorted(reserve)}, indent=0))
        reserve = set(reserve)

    set_pool = {r["set_id"]: r["pool"] for r in con.execute(
        "SELECT set_id, pool FROM items WHERE set_id IS NOT NULL AND source='book' GROUP BY set_id")}
    with con:
        # new sets
        for sc, sid in set_target.items():
            if sid.startswith(("RC_", "MSR_")):
                first = by_set[sc][0]
                tabs = first.get("tabs")
                con.execute("INSERT INTO sets(id, type, passage_html, tabs_json, meta_json) VALUES (?,?,?,?,?) "
                            "ON CONFLICT(id) DO UPDATE SET passage_html=excluded.passage_html, tabs_json=excluded.tabs_json",
                            (sid, first["type"], first.get("passage_html"), json.dumps(tabs) if tabs else None,
                             json.dumps({"bank_set": sc})))
        for it in rows:
            pool = "burned" if it["burned"] else ("reserve" if it["id"] in reserve else "fresh")
            if it["set_id"] and it["set_id"] in set_pool:  # joins a book passage: same pool as its set
                pool = set_pool[it["set_id"]] if set_pool[it["set_id"]] in ("fresh", "reserve", "burned") else "fresh"
            old = existing.get(it["id"])
            if old in ("practice_used", "exam_used"):
                pool = old
            pos = it["set_pos"]
            if it["set_id"] and not it["set_id"].startswith(("RC_", "MSR_")):
                pos = 100 + (pos or 0)  # after the book's questions in that set
            con.execute(
                """INSERT INTO items(id, source, book_no, oqb_id, bank_code, section, type, difficulty, b, set_id, set_pos,
                   concept, topic, stem_html, content_json, answer_json, explanation_html, page, expl_page,
                   norm_text, pool, verify_status)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET section=excluded.section, type=excluded.type,
                   difficulty=excluded.difficulty, b=excluded.b, set_id=excluded.set_id, set_pos=excluded.set_pos,
                   stem_html=excluded.stem_html, content_json=excluded.content_json, answer_json=excluded.answer_json,
                   explanation_html=excluded.explanation_html, norm_text=excluded.norm_text, pool=excluded.pool,
                   topic=excluded.topic""",
                (it["id"], "oqb", None, None, it["bank_code"], it["section"], it["type"], it["difficulty"], it["b"],
                 it["set_id"], pos, None, it["topic"], it["stem_html"], json.dumps(it["content"], ensure_ascii=False),
                 json.dumps(it["answer"]), it["explanation_html"], None, None, it["norm_text"], pool, "bank_key"))
    summary = con.execute("SELECT source, type, pool, COUNT(*) FROM items GROUP BY 1,2,3 ORDER BY 1,2,3").fetchall()
    con.close()
    print(f"new bank items: {len(rows)}; book items linked: {len(match)}")
    for r in summary:
        print(*r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
