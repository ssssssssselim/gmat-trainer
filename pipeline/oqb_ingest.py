"""Local receiver for the Question Bank pull. The pull script runs inside the bank's page in the
Claude app's browser and posts each item here; nothing is shown to Mustafa.

Writes pipeline/oqb/raw/<seq>_<item code>.json and images into content/images/ (sha1 names).
Run: .venv/bin/python pipeline/oqb_ingest.py   (listens on 127.0.0.1:8798)
"""
import base64
import hashlib
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "pipeline" / "oqb" / "raw"
IMAGES = ROOT / "content" / "images"
ORIGIN = "https://www.starttest.com"
EXT = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/svg+xml": "svg", "image/webp": "webp"}


class H(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", ORIGIN)
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "content-type")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):  # progress check
        n = len(list(RAW.glob("*.json")))
        body = json.dumps({"items": n}).encode()
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        imgs = {}
        for url, uri in (data.pop("images", None) or {}).items():
            m = re.match(r"data:([^;]+);base64,(.*)", uri or "", re.S)
            if not m:
                continue
            raw = base64.b64decode(m.group(2))
            name = hashlib.sha1(raw).hexdigest()[:16] + "." + EXT.get(m.group(1), "bin")
            (IMAGES / name).write_bytes(raw)
            imgs[url] = name
        data["image_map"] = imgs
        code = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("code") or "x"))
        (RAW / f"{int(data.get('seq', 0)):04d}_{code}.json").write_text(json.dumps(data, ensure_ascii=False))
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    IMAGES.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer(("127.0.0.1", 8798), H).serve_forever()
