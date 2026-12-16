"""Summarise KiCad ERC/DRC JSON reports: counts per severity/type, then details."""
import collections
import json
import sys

for path in sys.argv[1:]:
    d = json.load(open(path, encoding="utf-8"))
    rows = []
    for s in d.get("sheets", []):
        rows += s["violations"]
    for k in ("violations", "unconnected_items", "schematic_parity"):
        rows += d.get(k, [])
    c = collections.Counter((v["severity"], v["type"]) for v in rows)
    print(f"== {path}: {len(rows)} items", dict(c) or "clean")
    seen = set()
    for v in rows:
        key = (v["type"], tuple(i["description"] for i in v["items"]))
        if key in seen:
            continue
        seen.add(key)
        print("  ", v["severity"], v["type"], "|", v["description"][:60], "|",
              "; ".join(i["description"][:55] + (f" @({i['pos']['x']-100:.2f},{i['pos']['y']-100:.2f})" if "pos" in i else "") for i in v["items"]))
