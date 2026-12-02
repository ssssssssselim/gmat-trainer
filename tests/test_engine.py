"""Run engine against a temp copy of the real database (the real DB is never written)."""
import importlib
import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REAL = Path(__file__).resolve().parent.parent / "data" / "trainer.db"
pytestmark = pytest.mark.skipif(not REAL.exists(), reason="needs data/trainer.db (run the pipeline)")


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    shutil.copy(REAL, db)
    with sqlite3.connect(db) as con:  # start from a clean history
        con.executescript("DELETE FROM responses; DELETE FROM exposures; DELETE FROM photos; DELETE FROM runs;")
    monkeypatch.setenv("GMAT_DB", str(db))
    monkeypatch.setenv("GMAT_WORKING", str(tmp_path / "working"))
    import server.config
    import server.db
    import server.engine
    import server.live
    import server.main
    import server.photos
    for m in (server.config, server.db, server.live, server.engine, server.photos, server.main):
        importlib.reload(m)
    c = TestClient(server.main.app)
    c.db = db
    return c


def answer_all(c, rid, v, pick=lambda v: "A"):
    while v["phase"] == "item":
        it = v["item"]
        choice = [0, 1] if it["type"] == "TPA" else pick(v)
        v = c.post(f"/api/runs/{rid}/answer", json={"choice": choice}).json()
        if v.get("phase") == "item" and v.get("revealed"):
            v = c.post(f"/api/runs/{rid}/next", json={}).json()
    return v


def test_full_exam_flow(client):
    c = client
    v = c.post("/api/runs", json={"mode": "exam"}).json()
    rid = v["run_id"]
    assert v["phase"] == "order"
    v = c.post(f"/api/runs/{rid}/order", json={"order": ["Q", "V", "DI"]}).json()
    assert v["phase"] == "intro"
    v = c.post(f"/api/runs/{rid}/begin").json()
    assert v["phase"] == "item" and "answer" not in v["item"]
    # no skipping
    assert c.post(f"/api/runs/{rid}/answer", json={}).status_code == 400
    v = answer_all(c, rid, v)
    assert v["phase"] == "review" and len(v["review"]) == 21
    # Review & Edit: three changes, then refused
    for k in range(4):
        v = c.post(f"/api/runs/{rid}/review_open", json={"item_id": v["review"][k]["id"]}).json()
        r = c.post(f"/api/runs/{rid}/answer", json={"choice": "B"})
        if k < 3:
            assert r.status_code == 200
            v = r.json()
        else:
            assert r.status_code == 400
            v = c.post(f"/api/runs/{rid}/review_back").json()
    v = c.post(f"/api/runs/{rid}/end_section").json()
    assert v["phase"] == "break_offer"
    v = c.post(f"/api/runs/{rid}/break", json={"take": False}).json()
    assert v["phase"] == "intro" and v["section"] == "V"
    v = c.post(f"/api/runs/{rid}/begin").json()
    v = answer_all(c, rid, v)
    assert v["phase"] == "review" and len(v["review"]) == 23
    # RC passages are consecutive whole sets
    with sqlite3.connect(c.db) as con:
        sets = [con.execute("SELECT set_id FROM items WHERE id=?", (r["id"],)).fetchone()[0] for r in v["review"]]
    seen = []
    for i, sid in enumerate(sets):
        if sid and (not seen or seen[-1] != sid):
            assert sid not in seen
            seen.append(sid)
    v = c.post(f"/api/runs/{rid}/end_section").json()
    assert v["phase"] == "break_offer"
    v = c.post(f"/api/runs/{rid}/break", json={"take": True}).json()
    assert v["phase"] == "break"
    v = c.post(f"/api/runs/{rid}/break", json={}).json()
    v = c.post(f"/api/runs/{rid}/begin").json()
    v = answer_all(c, rid, v)
    v = c.post(f"/api/runs/{rid}/end_section").json()
    assert v["phase"] == "done"
    sc = v["score"]
    assert set(sc["sections"]) == {"Q", "V", "DI"} and 205 <= sc["total"]["score"] <= 805
    # every exam question is now exam_used and never offered to another exam
    with sqlite3.connect(c.db) as con:
        pools = {p for (p,) in con.execute("SELECT DISTINCT i.pool FROM exposures e JOIN items i ON i.id=e.item_id")}
    assert pools == {"exam_used"}
    review = c.get(f"/api/runs/{rid}/review").json()
    assert sum(len(s["items"]) for s in review["sections"]) == 64


def test_practice_reveals_and_never_uses_reserve(client):
    c = client
    v = c.post("/api/runs", json={"mode": "practice", "order": ["Q"], "options": {"sections": ["Q"]}}).json()
    rid = v["run_id"]
    assert c.post(f"/api/runs/{rid}/help").status_code == 400  # nothing on screen yet
    v = c.post(f"/api/runs/{rid}/begin").json()
    v = c.post(f"/api/runs/{rid}/help").json()
    assert v["help_level"] == 1
    v = c.post(f"/api/runs/{rid}/answer", json={"choice": "C"}).json()
    assert v["revealed"] and "answer" in v["item"]
    v = c.post(f"/api/runs/{rid}/next", json={"confidence": "sure"}).json()
    v = c.post(f"/api/runs/{rid}/pause").json()
    assert v["paused"]
    v = c.post(f"/api/runs/{rid}/pause").json()
    v = c.post(f"/api/runs/{rid}/quit").json()
    assert v["phase"] == "done"
    with sqlite3.connect(c.db) as con:
        rows = con.execute("SELECT i.pool, r.assisted FROM responses r JOIN items i ON i.id=r.item_id").fetchall()
    assert rows[0][1] == 1  # help before answering marks it assisted
    assert all(p != "reserve" for p, _ in rows)


def test_rasch_eap_moves_with_answers():
    from server import engine
    up, _ = engine.eap([(0.0, True)] * 5)
    down, _ = engine.eap([(0.0, False)] * 5)
    assert up > 0.5 and down < -0.5
    assert engine.total_score({c: engine.section_score(0, 1) for c in ("Q", "V", "DI")})["score"] in range(500, 600)


def test_photo_upload_and_phone_page(client):
    c = client
    rid = c.post("/api/runs", json={"mode": "practice", "order": ["Q"], "options": {"sections": ["Q"]}}).json()["run_id"]
    v = c.post(f"/api/runs/{rid}/begin").json()
    r = c.post("/api/photos", data={"run_id": str(rid), "item_id": v["item"]["id"]},
               files={"file": ("w.jpg", b"fake-jpeg", "image/jpeg")})
    assert r.status_code == 200
    ph = c.get(f"/api/runs/{rid}/photos").json()
    assert len(ph) == 1 and ph[0]["match_method"] == "manual"
    assert c.get("/photos/" + ph[0]["path"]).content == b"fake-jpeg"
    for bad in ("/photos/1/..%2F..%2F..%2Fpipeline%2Fschema.sql", "/..%2F..%2Fpipeline%2Fschema.sql"):
        assert b"CREATE TABLE" not in c.get(bad).content  # no file outside the served folders
    assert "Working photos" in c.get(f"/phone?run={rid}").text
