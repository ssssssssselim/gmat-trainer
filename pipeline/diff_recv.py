"""Receives (difficulty, section, codes) lists from the bank's review pages and merges them into
pipeline/out/oqb_difficulty.json (bank code -> E/M/H). Run: .venv/bin/python pipeline/diff_recv.py"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OUT = Path(__file__).resolve().parent / "out" / "oqb_difficulty.json"
RAW = Path(__file__).resolve().parent / "out" / "oqb_difficulty_batches.jsonl"
O = "https://www.starttest.com"


class H(BaseHTTPRequestHandler):
    def _c(self):
        for k, v in (("Access-Control-Allow-Origin", O), ("Access-Control-Allow-Methods", "POST, GET, OPTIONS"),
                     ("Access-Control-Allow-Headers", "content-type"), ("Access-Control-Allow-Private-Network", "true")):
            self.send_header(k, v)

    def do_OPTIONS(self):
        self.send_response(204); self._c(); self.end_headers()

    def do_GET(self):
        d = json.loads(OUT.read_text()) if OUT.exists() else {}
        self.send_response(200); self._c(); self.end_headers(); self.wfile.write(json.dumps({"n": len(d)}).encode())

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        d = json.loads(OUT.read_text()) if OUT.exists() else {}
        for c in b["codes"]:
            d[c] = b["d"]
        OUT.write_text(json.dumps(d))
        with RAW.open("a") as f:
            f.write(json.dumps({"d": b["d"], "sec": b.get("sec"), "n": len(b["codes"])}) + "\n")
        self.send_response(200); self._c(); self.end_headers(); self.wfile.write(b'{"ok":true}')

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8797), H).serve_forever()
