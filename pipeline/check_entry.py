"""Check every item was entered correctly: answer present and valid, choices/statements/options complete,
every image file exists, no empty stems, no stray '\\$'. Writes pipeline/review/entry_check.md (ids only)."""
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "trainer.db"
IMG = re.compile(r'src="/content/images/([^"]+)"')


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    probs = []
    n = 0
    for r in con.execute("SELECT * FROM items ORDER BY id"):
        n += 1
        c = json.loads(r["content_json"])
        a = json.loads(r["answer_json"])
        iid = r["id"]
        if not re.sub(r"<[^>]+>", "", r["stem_html"]).strip() and "<img" not in r["stem_html"]:
            probs.append(f"{iid}: empty stem")
        if r["type"] == "TPA":
            opts = c.get("options", [])
            if not (isinstance(a, list) and len(a) == 2 and all(isinstance(x, int) and 0 <= x < len(opts) for x in a)):
                probs.append(f"{iid}: TPA answer {a} not within {len(opts)} options")
            if len(c.get("columns", [])) != 2:
                probs.append(f"{iid}: TPA needs 2 columns")
        else:
            ch = c.get("choices", [])
            if len(ch) != 5 or any(not x.strip() for x in ch):
                probs.append(f"{iid}: {len(ch)} choices or an empty one")
            if a not in list("ABCDE"):
                probs.append(f"{iid}: answer {a!r} not A–E")
            if r["type"] == "DS" and len(c.get("statements", [])) != 2:
                probs.append(f"{iid}: DS needs 2 statements")
        # the explanation's stated answer must match the stored answer
        exp = r["explanation_html"] or ""
        if r["type"] != "TPA":
            said = re.findall(r"The correct answer is\s*(?:</b>\s*<b>)?\s*([A-E])\b", re.sub(r"<[^>]+>", " ", exp))
            if not said or said[-1] != a:
                probs.append(f"{iid}: explanation says {said[-1] if said else 'nothing'}, stored {a}")
        blob = r["stem_html"] + json.dumps(c) + exp
        for f in IMG.findall(blob.replace('\\"', '"')):
            if not (ROOT / "content" / "images" / f).exists():
                probs.append(f"{iid}: missing image {f}")
        if "\\$" in blob:
            probs.append(f"{iid}: stray \\$")
    for s in con.execute("SELECT id FROM sets WHERE passage_html IS NULL OR passage_html = ''"):
        probs.append(f"{s['id']}: empty passage")
    out = ROOT / "pipeline" / "review" / "entry_check.md"
    out.write_text(f"# Entry check\n\nItems checked: {n}\n\n" + ("\n".join(f"- {p}" for p in probs) or "No problems.") + "\n")
    print(n, "items,", len(probs), "problems")
    print("\n".join(probs[:40]))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
