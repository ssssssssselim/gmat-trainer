"""Merge hints into pipeline/hints/hints.json. Usage: add.py < lines of 'ID<TAB>hint'"""
import json, sys
from pathlib import Path
p = Path(__file__).with_name("hints.json")
h = json.loads(p.read_text()) if p.exists() else {}
n = 0
for line in sys.stdin:
    if "\t" in line:
        k, v = line.rstrip("\n").split("\t", 1)
        h[k.strip()] = v.strip(); n += 1
p.write_text(json.dumps(h, ensure_ascii=False, indent=0, sort_keys=True))
print(n, "added,", len(h), "total")
