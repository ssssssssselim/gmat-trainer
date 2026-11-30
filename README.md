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
`.venv/bin/python pipeline/run_phase0.py` rebuilds `data/trainer.db` from the book HTML, the lean PDF and the old app's archive. Reports go to `pipeline/review/`.

## Layout
- `server/` FastAPI app
- `web/` React + TypeScript (Vite)
- `pipeline/` extraction, checks, DB build
- `content/images/` images extracted from the book
- `data/trainer.db` real data (not committed; rebuildable)

## Private remote (later)
The repository is local only for now. Content comes from a licensed copy, so any remote must be **private**. Once a GitHub account is connected:
```
gh repo create gmat-trainer --private --source . --remote origin
git push -u origin main
```
