"""Working photos: taken on the phone (opened from a QR code on the home Wi-Fi), stored per run."""
import os
import socket
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from server import config
from server.db import connect

router = APIRouter()
WORKING = Path(os.environ.get("GMAT_WORKING", config.ROOT / "data" / "working"))
MAX_BYTES = 25 * 1024 * 1024


def lan_ip() -> str:
    """This Mac's address on the local network (no traffic is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


@router.get("/api/lan")
def lan() -> dict:
    return {"ip": lan_ip(), "port": 8765}


@router.post("/api/photos")
async def upload(run_id: int = Form(...), item_id: str | None = Form(None), file: UploadFile = File(...)) -> dict:
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "photo too large")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".heic", ".webp"):
        ext = ".jpg"
    with connect() as con:
        if not con.execute("SELECT 1 FROM runs WHERE id=?", (run_id,)).fetchone():
            raise HTTPException(404, "no such run")
        if item_id and not con.execute("SELECT 1 FROM items WHERE id=?", (item_id,)).fetchone():
            raise HTTPException(404, "no such question")
        d = WORKING / str(run_id)
        d.mkdir(parents=True, exist_ok=True)
        name = uuid.uuid4().hex[:12] + ext
        (d / name).write_bytes(data)
        cur = con.execute("INSERT INTO photos(run_id, item_id, path, match_method) VALUES (?,?,?,?)",
                          (run_id, item_id, f"{run_id}/{name}", "manual" if item_id else None))
        return {"id": cur.lastrowid}


@router.get("/api/runs/{run_id}/photos")
def list_photos(run_id: int) -> list[dict]:
    with connect() as con:
        rows = con.execute("SELECT id, item_id, path, match_method, created_at FROM photos WHERE run_id=? ORDER BY id",
                           (run_id,)).fetchall()
        return [dict(r) for r in rows]


@router.get("/photos/{run_id}/{name}")
def photo_file(run_id: int, name: str):
    p = (WORKING / str(run_id) / name).resolve()
    if WORKING.resolve() not in p.parents or not p.is_file():
        raise HTTPException(404)
    return FileResponse(p)


PHONE_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Working photos</title>
<style>body{font:17px -apple-system,sans-serif;margin:24px;color:#111}button,label.b{display:block;width:100%%;
padding:16px;margin:14px 0;font-size:18px;border-radius:10px;border:0;background:rgb(10,140,189);color:#fff;text-align:center}
#log p{margin:6px 0}</style></head><body>
<h2>Working photos</h2><p>%(what)s</p>
<label class="b">Take or choose photos<input id="f" type="file" accept="image/*" capture="environment" multiple hidden></label>
<div id="log"></div>
<script>
const f=document.getElementById('f'),log=document.getElementById('log');
f.onchange=async()=>{for(const file of f.files){const p=document.createElement('p');p.textContent='Uploading '+file.name+'…';log.prepend(p);
const fd=new FormData();fd.append('run_id','%(run)s');%(item_js)s fd.append('file',file);
try{const r=await fetch('/api/photos',{method:'POST',body:fd});p.textContent=(r.ok?'Saved ':'Failed ')+file.name;}catch(e){p.textContent='Failed '+file.name;}}
f.value='';};
</script></body></html>"""


@router.get("/phone", response_class=HTMLResponse)
def phone(run: int, item: str | None = None) -> str:
    what = (f"For question {item}. Photos go straight to that question." if item else
            "For the whole run. Each photo is matched to its question by the number highlighted in orange "
            "at the top left; if that can't be read, by the order you took them.")
    item_js = f"fd.append('item_id','{item}');" if item and item.isalnum() else ""
    return PHONE_PAGE % {"what": what, "run": int(run), "item_js": item_js}
