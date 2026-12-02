"""Decode the Wiley eReader srcdoc of each eBook page into pipeline/cache/<n>.html."""
import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EBOOK = ROOT.parent / "GMAT Book" / "eBook"
CACHE = ROOT / "pipeline" / "cache"


def chapter_key(name: str) -> str:
    return name.split(" ", 1)[0]  # e.g. "4.4"


def decode_all() -> dict[str, Path]:
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {}
    for f in sorted(EBOOK.glob("*.html")):
        raw = f.read_text(encoding="utf-8")
        i = raw.find("id=wiley-ereader-frame")
        if i < 0:
            i = raw.find('id="wiley-ereader-frame"')
        if i < 0:
            raise SystemExit(f"No reader iframe in {f.name}")
        s = re.compile(r'srcdoc="([^"]*)"').search(raw, i)
        if not s:
            raise SystemExit(f"No srcdoc in {f.name}")
        key = chapter_key(f.name)
        p = CACHE / f"{key}.html"
        p.write_text(html.unescape(s.group(1)), encoding="utf-8")
        out[key] = p
    return out


if __name__ == "__main__":
    for k, p in decode_all().items():
        print(k, p.stat().st_size)
