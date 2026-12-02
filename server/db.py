"""SQLite access. One short-lived connection per request; foreign keys and the pool triggers are always on."""
import json
import sqlite3
from contextlib import contextmanager

from server import config


@contextmanager
def connect():
    con = sqlite3.connect(config.DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def item_row(con, item_id: str) -> sqlite3.Row:
    r = con.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if r is None:
        raise KeyError(item_id)
    return r


def public_item(con, item_id: str, with_answer: bool = False) -> dict:
    """What the exam screen needs. The answer and explanation are left out unless asked for."""
    r = item_row(con, item_id)
    out = {
        "id": r["id"], "section": r["section"], "type": r["type"], "stem_html": r["stem_html"],
        "content": json.loads(r["content_json"]), "set_id": r["set_id"], "set_pos": r["set_pos"],
    }
    if r["set_id"]:
        s = con.execute("SELECT * FROM sets WHERE id = ?", (r["set_id"],)).fetchone()
        meta = json.loads(s["meta_json"] or "{}")
        out["passage_html"] = s["passage_book_html"] if meta.get("line_refs") else s["passage_html"]
        out["passage_lines"] = bool(meta.get("line_refs"))
        if s["tabs_json"]:  # Multi-Source Reasoning sources
            out["content"]["tabs"] = json.loads(s["tabs_json"])
        out["set_size"] = con.execute("SELECT COUNT(*) FROM items WHERE set_id = ?", (r["set_id"],)).fetchone()[0]
    if with_answer:
        out["answer"] = json.loads(r["answer_json"])
        out["explanation_html"] = r["explanation_html"]
        out["topic"] = r["topic"]
        out["concept"] = r["concept"]
        out["difficulty"] = r["difficulty"]
        out["book_no"] = r["book_no"]
        out["wrong_analysis"] = json.loads(r["wrong_analysis_json"]) if r["wrong_analysis_json"] else None
    return out


def is_correct(answer, choice) -> bool | None:
    if choice is None:
        return None
    return answer == choice
