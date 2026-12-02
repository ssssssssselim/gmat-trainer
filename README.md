# GMAT Trainer

Local web app for GMAT Focus Edition practice and exam simulation. See `CLAUDE.md` for rules and the build plan link.

## Run
Double-click `Start GMAT Trainer.command`. It builds the front end if needed, starts the server on port 8765 and opens a Chrome app-mode window.

Development:
```
.venv/bin/uvicorn server.main:app --reload --port 8765
cd web && npm run dev        # http://localhost:5173, proxies /api to 8765
.venv/bin/pytest
```

## Content pipeline
```
.venv/bin/python pipeline/decode_ebook.py   # eBook pages -> pipeline/cache/
.venv/bin/python pipeline/extract_book.py   # 850 items -> pipeline/out/book_items.json, images -> content/images/
.venv/bin/python pipeline/build_db.py       # -> data/trainer.db (keeps history and pool states), report in pipeline/review/
```
The reserve split is frozen in `pipeline/reserve_split.json` (ids only). Delete it only to re-split on purpose.

## Layout
- `server/` FastAPI app
- `web/` React + TypeScript (Vite)
- `pipeline/` extraction, checks, DB build
- `content/images/` images extracted from the book
- `data/trainer.db` real data (not committed; rebuildable)

## Remote
Private GitHub repository `gmat-trainer`. Question content, images, the database and the exam reference files are gitignored.
