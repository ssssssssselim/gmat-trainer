"""Print compact item text (stem, choices, answer) for writing practice hints. Usage: hint_feed.py TYPE FROM TO"""
import json, re, sqlite3, sys, html
from lxml import html as LH
DB = "data/trainer.db"
def txt(h):
    if not h: return ""
    e = LH.fromstring("<div>" + h + "</div>")
    for i in e.xpath(".//img"):
        i.tail = " [" + (i.get("alt") or "img") + "] " + (i.tail or "")
    return re.sub(r"\s+", " ", e.text_content()).strip()
t, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
con = sqlite3.connect(DB)
for iid, stem, c, ans, sid in con.execute("SELECT id, stem_html, content_json, answer_json, set_id FROM items WHERE type=? AND book_no BETWEEN ? AND ? ORDER BY book_no", (t, a, b)):
    c = json.loads(c)
    ch = " | ".join(f"{'ABCDE'[i]}) {txt(x)}" for i, x in enumerate(c.get("choices", []))) if t != "DS" else ""
    st = " (1) " + txt(c["statements"][0]) + " (2) " + txt(c["statements"][1]) if t == "DS" else ""
    if t == "CR":
        print(f"{iid} :: {txt(stem)[:700]}")
    else:
        print(f"{iid} ans={json.loads(ans)} :: {txt(stem)}{st} :: {ch}")
