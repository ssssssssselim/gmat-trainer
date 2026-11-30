"""FastAPI app. Run: .venv/bin/uvicorn server.main:app --port 8765"""
import sqlite3

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from server.config import CONTENT_DIR, DB_PATH, WEB_DIST

app = FastAPI(title="GMAT Trainer")


@app.get("/api/health")
def health() -> dict:
    items = None
    db_ok = DB_PATH.exists()
    if db_ok:
        try:
            with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
                items = con.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        except sqlite3.Error:
            db_ok = False
    return {"status": "ok", "db": db_ok, "items": items}


if (CONTENT_DIR / "images").exists():
    app.mount("/content", StaticFiles(directory=CONTENT_DIR), name="content")
if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
