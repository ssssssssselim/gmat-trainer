"""Unpack the Safari Web Archives in reference/ope/ into browsable folders under reference/ope/unpacked/<name>/.

Each archive becomes index.html (the outer exam shell) with every frame saved as frame_<n>.html and every
subresource (CSS, JS, images, fonts) saved under res/, with URLs rewritten to the local copies.
"""
from __future__ import annotations

import hashlib
import plistlib
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
REF = ROOT / "reference" / "ope"
OUT = REF / "unpacked"

EXT = {"text/css": ".css", "application/javascript": ".js", "text/javascript": ".js",
       "application/x-javascript": ".js", "image/png": ".png", "image/gif": ".gif", "image/jpeg": ".jpg",
       "image/svg+xml": ".svg", "font/woff": ".woff", "font/woff2": ".woff2", "application/font-woff": ".woff",
       "text/html": ".html"}


def safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")[:80]


def unpack(path: Path) -> Path:
    arc = plistlib.loads(path.read_bytes())
    dest = OUT / safe(path.stem)
    (dest / "res").mkdir(parents=True, exist_ok=True)
    urlmap: dict[str, str] = {}

    def add_resources(a: dict) -> None:
        for r in a.get("WebSubresources", []):
            url = r.get("WebResourceURL", "")
            mime = r.get("WebResourceMIMEType", "")
            p = Path(urlparse(url).path).name or "res"
            ext = EXT.get(mime, Path(p).suffix or "")
            name = safe(Path(p).stem) + "_" + hashlib.sha1(url.encode()).hexdigest()[:6] + ext
            (dest / "res" / name).write_bytes(r.get("WebResourceData", b""))
            urlmap[url] = "res/" + name
        for s in a.get("WebSubframeArchives", []):
            add_resources(s)

    add_resources(arc)
    frames: list[tuple[str, bytes, str]] = []

    def collect(a: dict) -> None:
        mr = a["WebMainResource"]
        frames.append((mr.get("WebResourceURL", ""), mr.get("WebResourceData", b""),
                       mr.get("WebResourceTextEncodingName", "utf-8")))
        for s in a.get("WebSubframeArchives", []):
            collect(s)

    collect(arc)
    for i, (url, _, _) in enumerate(frames):
        urlmap.setdefault(url, "index.html" if i == 0 else f"frame_{i}.html")

    def rewrite(text: str, base: str) -> str:
        def sub(m: re.Match) -> str:
            raw = m.group(2)
            full = urljoin(base, raw.replace("&amp;", "&"))
            return m.group(1) + urlmap.get(full, urlmap.get(full.split("#")[0], raw)) + m.group(3)
        text = re.sub(r'((?:src|href)=["\'])([^"\']+)(["\'])', sub, text)
        text = re.sub(r"(url\(['\"]?)([^)'\"]+)(['\"]?\))", sub, text)
        return text

    for i, (url, data, enc) in enumerate(frames):
        html = rewrite(data.decode(enc or "utf-8", "replace"), url)
        # Static snapshot: the archive holds the rendered DOM, and the exam's scripts would try to
        # reach starttest.com, so scripts and inline handlers are removed.
        html = re.sub(r"(?is)<script\b.*?</script>", "", html)
        html = re.sub(r'(?i)\son[a-z]+=("[^"]*"|\'[^\']*\')', "", html)
        if i == 0:
            # Frames whose saved URL differs from the shell's iframe src (cmd=next vs cmd=item): the archive
            # stores subframes in iframe order, so give each unresolved itd.aspx iframe the next unused frame.
            used = set(re.findall(r'src=["\'](frame_\d+\.html)', html))
            spare = iter(f for f in (f"frame_{k}.html" for k in range(1, len(frames))) if f not in used)
            html = re.sub(r'(<iframe\b[^>]*?src=["\'])itd\.aspx[^"\']*(["\'])',
                          lambda m: m.group(1) + next(spare, "about:blank") + m.group(2), html)
        (dest / urlmap[url]).write_text(html, encoding="utf-8")
    for url, local in list(urlmap.items()):
        if local.endswith(".css"):
            p = dest / local
            css = p.read_text(encoding="utf-8", errors="replace")
            # css-relative urls resolve against the css url; our files sit next to each other in res/
            p.write_text(rewrite(css, url).replace('url("res/', 'url("').replace("url(res/", "url(")
                         .replace("url('res/", "url('"), encoding="utf-8")
    (dest / "frames.txt").write_text("\n".join(f"{urlmap[u]}\t{u[:200]}" for u, _, _ in frames))
    return dest


def main() -> int:
    for p in sorted(REF.glob("*.webarchive")):
        d = unpack(p)
        print(d.name, len(list((d / "res").iterdir())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
