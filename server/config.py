"""Paths and settings. GMAT_DB overrides the database path (tests use a temp DB)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("GMAT_DB", ROOT / "data" / "trainer.db"))
WEB_DIST = ROOT / "web" / "dist"
CONTENT_DIR = ROOT / "content"
