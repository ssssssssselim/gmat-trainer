"""FastAPI app. Run: .venv/bin/uvicorn server.main:app --port 8765"""
import sqlite3

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from server import config, engine, photos
from server.db import connect

app = FastAPI(title="GMAT Trainer")
app.include_router(photos.router)


@app.get("/api/health")
def health() -> dict:
    items = None
    db_ok = config.DB_PATH.exists()
    if db_ok:
        try:
            with sqlite3.connect(f"file:{config.DB_PATH}?mode=ro", uri=True) as con:
                items = con.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        except sqlite3.Error:
            db_ok = False
    return {"status": "ok", "db": db_ok, "items": items}


class NewRun(BaseModel):
    mode: str
    order: list[str] | None = None
    options: dict = {}


@app.post("/api/runs")
def new_run(body: NewRun) -> dict:
    try:
        rid = engine.create_run(body.mode, body.order, body.options)
        return engine.view(rid)
    except engine.EngineError as e:
        raise HTTPException(400, str(e))


@app.get("/api/runs")
def list_runs() -> list[dict]:
    with connect() as con:
        rows = con.execute("SELECT id, mode, section_order, started_at, ended_at, score_json FROM runs "
                           "ORDER BY id DESC LIMIT 50").fetchall()
        return [dict(r) for r in rows]


@app.get("/api/runs/{run_id}")
def get_run(run_id: int) -> dict:
    try:
        return engine.view(run_id)
    except engine.EngineError as e:
        raise HTTPException(404, str(e))


@app.post("/api/runs/{run_id}/{action}")
def run_action(run_id: int, action: str, body: dict | None = None) -> dict:
    try:
        return engine.act(run_id, action, body or {})
    except engine.EngineError as e:
        raise HTTPException(400, str(e))
    except sqlite3.IntegrityError as e:  # a pool rule refused the question
        raise HTTPException(409, str(e))


@app.get("/api/runs/{run_id}/review")
def run_review(run_id: int) -> dict:
    """After a run: every question with the answer, the choice made and the explanation."""
    from server.db import public_item
    with connect() as con:
        st = engine.load(con, run_id)
        if st["phase"] != "done":
            raise HTTPException(403, "review opens when the run is finished")
        out = {"score": engine._view(con, run_id, st).get("score"), "sections": []}
        for code in st["order"]:
            s = st["sec"].get(code)
            if not s:
                continue
            rows = []
            for n, iid in enumerate(s["items"], 1):
                it = public_item(con, iid, with_answer=True)
                rows.append({"n": n, "item": it, "choice": s["answers"].get(iid),
                             "first_choice": s["first_answers"].get(iid),
                             "correct": s["answers"].get(iid) == it["answer"],
                             "time_ms": s["times"].get(iid), "bookmarked": iid in s["bookmarks"],
                             "edited": iid in s["edited"], "assisted": iid in s.get("assisted", [])})
            out["sections"].append({"code": code, "name": engine.SECTION_NAMES[code], "items": rows,
                                    "score": s.get("score")})
        return out


@app.get("/api/stats")
def stats() -> dict:
    with connect() as con:
        pools = con.execute("SELECT section, type, pool, COUNT(*) n FROM items GROUP BY 1,2,3").fetchall()
        return {"pools": [dict(r) for r in pools]}


if (config.CONTENT_DIR / "images").exists():
    app.mount("/content", StaticFiles(directory=config.CONTENT_DIR), name="content")
if config.WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = (config.WEB_DIST / path).resolve()
        if path and f.is_file() and config.WEB_DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(config.WEB_DIST / "index.html")
