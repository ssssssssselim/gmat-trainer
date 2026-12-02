"""Pool rules are enforced by database triggers. Uses a temp DB only."""
import sqlite3
from pathlib import Path

import pytest

SCHEMA = Path(__file__).resolve().parent.parent / "pipeline" / "schema.sql"


@pytest.fixture
def con(tmp_path):
    c = sqlite3.connect(tmp_path / "t.db")
    c.executescript(SCHEMA.read_text())
    for i, pool in enumerate(["fresh", "reserve", "burned", "fresh"]):
        c.execute(
            "INSERT INTO items(id, source, section, type, difficulty, b, stem_html, content_json, answer_json,"
            " norm_text, pool) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (f"T{i}", "book", "Q", "PS", "M", 0.0, "x", "{}", '"A"', "x", pool),
        )
    c.commit()
    return c


def pool(con, i):
    return con.execute("SELECT pool FROM items WHERE id=?", (i,)).fetchone()[0]


def test_practice_retires_fresh_item_from_exams(con):
    con.execute("INSERT INTO exposures(item_id, mode) VALUES ('T0','practice')")
    assert pool(con, "T0") == "practice_used"
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO exposures(item_id, mode) VALUES ('T0','exam')")


def test_reserve_is_exam_only(con):
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO exposures(item_id, mode) VALUES ('T1','practice')")
    con.execute("INSERT INTO exposures(item_id, mode) VALUES ('T1','exam')")
    assert pool(con, "T1") == "exam_used"


def test_exam_used_never_in_another_exam_but_open_to_practice(con):
    con.execute("INSERT INTO exposures(item_id, mode) VALUES ('T3','exam')")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO exposures(item_id, mode) VALUES ('T3','exam')")
    con.execute("INSERT INTO exposures(item_id, mode) VALUES ('T3','practice')")
    assert pool(con, "T3") == "exam_used"


def test_burned_is_practice_only(con):
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO exposures(item_id, mode) VALUES ('T2','exam')")
    con.execute("INSERT INTO exposures(item_id, mode) VALUES ('T2','practice')")
    assert pool(con, "T2") == "burned"
