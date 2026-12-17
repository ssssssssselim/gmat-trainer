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


def _practice(c, sections, structure, counts=None, **opts):
    body = {"sections": sections, "structure": structure, **opts}
    if counts is not None:
        body["counts"] = counts
    return c.post("/api/runs", json={"mode": "practice", "order": sections, "options": body})


def _pools_seen(c):
    with sqlite3.connect(c.db) as con:
        return {p for (p,) in con.execute("SELECT DISTINCT i.pool FROM exposures e JOIN items i ON i.id=e.item_id")}


def test_structured_needs_a_count_for_every_section(client):
    c = client
    assert _practice(c, ["Q", "V"], "structured", {"Q": 3}).status_code == 400
    assert _practice(c, ["Q", "V"], "structured", {"Q": 3, "V": 0}).status_code == 400
    assert _practice(c, ["Q"], "structured", {}).status_code == 400
    assert _practice(c, ["Q"], "structured", {"Q": "x"}).status_code == 400
    assert _practice(c, ["Q", "V"], "structured", {"Q": 3, "V": 5}).status_code == 200


def test_structured_runs_each_section_on_its_own_with_its_count(client):
    c = client
    v = _practice(c, ["Q", "V"], "structured", {"Q": 3, "V": 5}).json()
    rid = v["run_id"]
    assert v["order"] == ["Q", "V"] and v["section"] == "Q" and v["n_total"] == 3
    v = c.post(f"/api/runs/{rid}/begin").json()
    v = answer_all(c, rid, v)
    assert v["phase"] == "review" and len(v["review"]) == 3
    v = c.post(f"/api/runs/{rid}/end_section").json()
    assert v["phase"] == "intro" and v["section"] == "V" and v["n_total"] == 5
    v = c.post(f"/api/runs/{rid}/begin").json()
    v = answer_all(c, rid, v)
    assert v["phase"] == "review" and len(v["review"]) == 5
    with sqlite3.connect(c.db) as con:
        secs = [con.execute("SELECT section FROM items WHERE id=?", (r["id"],)).fetchone()[0] for r in v["review"]]
    assert set(secs) == {"V"}
    v = c.post(f"/api/runs/{rid}/end_section").json()
    assert v["phase"] == "done" and set(v["score"]["sections"]) == {"Q", "V"}
    assert v["score"]["sections"]["Q"]["answered"] == 3 and v["score"]["sections"]["Q"]["unanswered"] == 0
    assert "reserve" not in _pools_seen(c) and "fresh" not in _pools_seen(c)


def test_structured_runs_sections_in_the_chosen_order(client):
    c = client
    secs = ["Q", "V", "DI"]
    opts = {"sections": secs, "structure": "structured", "counts": {s: 2 for s in secs}}
    new = lambda order: c.post("/api/runs", json={"mode": "practice", "order": order, "options": opts})
    for bad in (["Q", "Q", "V"], ["Q", "V"]):
        assert new(bad).status_code == 400
    v = new(["DI", "Q", "V"]).json()
    rid = v["run_id"]
    assert v["order"] == ["DI", "Q", "V"]
    for s in ("DI", "Q", "V"):
        assert v["phase"] == "intro" and v["section"] == s and v["n_total"] == 2
        v = answer_all(c, rid, c.post(f"/api/runs/{rid}/begin").json())
        assert v["phase"] == "review"
        v = c.post(f"/api/runs/{rid}/end_section").json()
    assert v["phase"] == "done"


def test_unstructured_with_counts_mixes_sections_and_stops_at_the_counts(client):
    c = client
    v = _practice(c, ["Q", "V", "DI"], "unstructured", {"Q": 4, "V": 4, "DI": 4}).json()
    rid = v["run_id"]
    assert v["order"] == ["MIX"] and v["n_total"] == 12
    v = c.post(f"/api/runs/{rid}/begin").json()
    v = answer_all(c, rid, v)
    assert v["phase"] == "review" and len(v["review"]) == 12
    with sqlite3.connect(c.db) as con:
        secs = [con.execute("SELECT section FROM items WHERE id=?", (r["id"],)).fetchone()[0] for r in v["review"]]
        rsecs = {s for (s,) in con.execute("SELECT DISTINCT section FROM responses WHERE run_id=?", (rid,))}
    assert {k: secs.count(k) for k in ("Q", "V", "DI")} == {"Q": 4, "V": 4, "DI": 4}
    switches = [sum(1 for a, b in zip(secs, secs[1:]) if a != b)]
    assert rsecs == {"Q", "V", "DI"}  # responses keep each question's real section
    v = c.post(f"/api/runs/{rid}/end_section").json()
    assert v["phase"] == "done" and set(v["score"]["sections"]) == {"Q", "V", "DI"}
    assert "reserve" not in _pools_seen(c)
    review = c.get(f"/api/runs/{rid}/review").json()
    assert sum(len(s["items"]) for s in review["sections"]) == 12
    # Sections come interleaved, not as three blocks. Passages and MSR sets keep their questions together, so one
    # run can fall into blocks by chance; across three runs that is about 1 in 3,000.
    for _ in range(2):
        rid = _practice(c, ["Q", "V", "DI"], "unstructured", {"Q": 4, "V": 4, "DI": 4}).json()["run_id"]
        v = answer_all(c, rid, c.post(f"/api/runs/{rid}/begin").json())
        with sqlite3.connect(c.db) as con:
            secs = [con.execute("SELECT section FROM items WHERE id=?", (r["id"],)).fetchone()[0] for r in v["review"]]
        switches.append(sum(1 for a, b in zip(secs, secs[1:]) if a != b))
    assert max(switches) > 2


def test_unstructured_partial_counts_leave_other_sections_open(client):
    c = client
    v = _practice(c, ["Q", "V"], "unstructured", {"Q": 2}).json()
    rid = v["run_id"]
    assert v["n_total"] is None
    v = c.post(f"/api/runs/{rid}/begin").json()
    seen = []
    for _ in range(12):
        seen.append(v["item"]["section"])
        v = c.post(f"/api/runs/{rid}/answer", json={"choice": "A"}).json()
        v = c.post(f"/api/runs/{rid}/next", json={}).json()
        assert v["phase"] == "item"
    assert seen.count("Q") <= 2 and "V" in seen


def test_unstructured_without_counts_runs_past_a_section_and_ends_on_time_cap(client):
    c = client
    v = _practice(c, ["Q"], "unstructured", {}, time_cap_min=5).json()
    rid = v["run_id"]
    assert v["n_total"] is None
    v = c.post(f"/api/runs/{rid}/begin").json()
    for _ in range(25):  # past the 21 of a real section
        assert v["phase"] == "item"
        v = c.post(f"/api/runs/{rid}/answer", json={"choice": "A"}).json()
        v = c.post(f"/api/runs/{rid}/next", json={}).json()
    assert v["phase"] == "item" and v["position"] == 26
    with sqlite3.connect(c.db) as con:  # let the time cap pass
        st = json.loads(con.execute("SELECT state_json FROM runs WHERE id=?", (rid,)).fetchone()[0])
        st["sec"]["MIX"]["deadline"] = 0
        con.execute("UPDATE runs SET state_json=? WHERE id=?", (json.dumps(st), rid))
    v = c.get(f"/api/runs/{rid}").json()
    assert v["phase"] == "done" and v["score"]["sections"]["Q"]["answered"] == 25


def test_practice_clock_stops_while_the_answer_is_shown(client, monkeypatch):
    c = client
    import server.engine as engine
    clock = [engine.now_ms()]
    monkeypatch.setattr(engine, "now_ms", lambda: clock[0])
    for structure in ("structured", "unstructured"):
        rid = _practice(c, ["Q"], structure, {"Q": 3}).json()["run_id"]
        act = lambda a, **b: c.post(f"/api/runs/{rid}/{a}", json=b).json()
        full = act("begin")["time_left_ms"]
        clock[0] += 60_000
        v = act("answer", choice="A")
        assert v["revealed"] and v["clock_stopped"] and not v["paused"] and v["time_left_ms"] == full - 60_000
        clock[0] += 2 * full  # reading past the deadline neither costs time nor ends the section
        v = c.get(f"/api/runs/{rid}").json()
        assert v["phase"] == "item" and v["time_left_ms"] == full - 60_000
        assert c.post(f"/api/runs/{rid}/pause").status_code == 400
        v = act("next")
        assert not v["clock_stopped"] and v["time_left_ms"] == full - 60_000
        clock[0] += 5_000
        assert c.get(f"/api/runs/{rid}").json()["time_left_ms"] == full - 65_000
        act("pause")
        clock[0] += 9_000
        assert act("pause")["time_left_ms"] == full - 65_000


def test_resuming_a_run_paused_on_a_shown_answer_keeps_the_clock_stopped(client, monkeypatch):
    """Runs saved before the clock stopped on answers could be paused there."""
    c = client
    import server.engine as engine
    clock = [engine.now_ms()]
    monkeypatch.setattr(engine, "now_ms", lambda: clock[0])
    rid = _practice(c, ["Q"], "structured", {"Q": 3}).json()["run_id"]
    c.post(f"/api/runs/{rid}/begin")
    left = c.post(f"/api/runs/{rid}/answer", json={"choice": "A"}).json()["time_left_ms"]
    with sqlite3.connect(c.db) as con:
        st = json.loads(con.execute("SELECT state_json FROM runs WHERE id=?", (rid,)).fetchone()[0])
        st["sec"]["Q"].pop("held_at")
        st["sec"]["Q"]["paused_at"] = clock[0]
        con.execute("UPDATE runs SET state_json=? WHERE id=?", (json.dumps(st), rid))
    clock[0] += 10_000
    v = c.post(f"/api/runs/{rid}/pause").json()
    assert not v["paused"] and v["clock_stopped"] and v["time_left_ms"] == left
    clock[0] += 10_000
    assert c.post(f"/api/runs/{rid}/next", json={}).json()["time_left_ms"] == left
