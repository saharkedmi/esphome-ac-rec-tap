#!/usr/bin/env python3
"""Grouped BOM (CSV for ordering + Markdown for the repo) from netlist.json."""
import csv
import json
import re
import sys
from collections import OrderedDict

src, out_csv, out_md = sys.argv[1:4]
parts = json.load(open(src, encoding="utf-8"))

DESC = {
    "U1": "ESP32-C3 SuperMini module (plugs into 2x 1x08 female headers)",
    "U2": "Load switch 5.5 V / 2 A, adjustable rise time",
    "U3": "Reset supervisor 4.38 V, push-pull active-low, SOT-23",
    "Q1": "N-MOSFET 60 V, logic-level, SOT-23",
    "D1": "Schottky diode 30 V, SOD-323",
    "D2": "Bidirectional ESD/TVS diode, VRWM 5 V, SOD-323",
    "J1": "JST XH 3-pin vertical header, 2.50 mm",
    "C1": "Aluminium electrolytic, SMD 6.3x5.4 mm",
    "C2": "MLCC X5R",
    "C4": "MLCC X7R",
    "C5": "MLCC X7R",
    "R1": "Resistor 1 %",
    "R2": "Resistor 1 %",
    "R3": "Resistor 1 %",
    "TP1": "Test pad (bottom), not a part",
    "H1": "M2 mounting hole, not a part",
    "H2": "M2 mounting hole, not a part",
}
LCSC = {"U3": "C544520"}  # verified on lcsc.com; others: search by MPN

groups: "OrderedDict[tuple, list]" = OrderedDict()
order = lambda r: (re.match(r"[A-Z]+", r).group(), int(re.search(r"\d+", r).group()))
for ref in sorted(parts, key=order):
    p = parts[ref]
    if ref.startswith(("TP", "H")):
        continue
    fp = p["fp"].split(":")[1]
    key = (p["value"], fp, p["fields"].get("MPN", ""))
    groups.setdefault(key, []).append(ref)

rows = []
for (value, fp, mpn), refs in groups.items():
    rows.append({
        "Qty": len(refs), "References": " ".join(refs), "Value": value,
        "Description": DESC.get(refs[0], ""), "Footprint": fp, "MPN / alternatives": mpn,
        "LCSC": LCSC.get(refs[0], ""), "Notes": parts[refs[0]]["fields"].get("Note", ""),
    })
# off-board items needed to finish the assembly
extra = [
    {"Qty": 2, "References": "(U1)", "Value": "1x08 female header", "Description": "2.54 mm female header, 8.5 mm tall",
     "Footprint": "PinSocket_1x08_P2.54mm_Vertical", "MPN / alternatives": "any 2.54 mm 1x08 / 1x40 cut to length", "LCSC": "", "Notes": "solder to the carrier; the module plugs in"},
    {"Qty": 1, "References": "(U1)", "Value": "2x 1x08 male header", "Description": "comes with the SuperMini", "Footprint": "-",
     "MPN / alternatives": "-", "LCSC": "", "Notes": "solder to the module, long side down"},
    {"Qty": 1, "References": "(J1 mate)", "Value": "XHP-3 + 3x SXH-001T-P0.6", "Description": "JST XH housing + crimp contacts",
     "Footprint": "-", "MPN / alternatives": "JST XHP-3, SXH-001T-P0.6", "LCSC": "", "Notes": "or a pre-crimped 3-pin XH pigtail"},
    {"Qty": 2, "References": "(H1 H2)", "Value": "M2 x 5 screw + M2 nylon standoff", "Description": "mounting", "Footprint": "-",
     "MPN / alternatives": "-", "LCSC": "", "Notes": "optional; double-sided foam tape works too"},
]
fields = list(rows[0].keys())
with open(out_csv, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows + extra)

md = ["# Bill of materials - REC-tap carrier v1.0", "",
      "Generated from the schematic by `hardware/tools/make_bom.py`. CSV for ordering: "
      "[`fab/rec-tap-carrier-bom.csv`](fab/rec-tap-carrier-bom.csv). Placement file: "
      "[`fab/rec-tap-carrier-pos.csv`](fab/rec-tap-carrier-pos.csv).", "",
      "## On the board", "",
      "| Qty | Ref | Value | Description | Footprint | MPN / alternatives | Notes |",
      "|---:|---|---|---|---|---|---|"]
for r in rows:
    mpn = r["MPN / alternatives"] + (f" (LCSC {r['LCSC']})" if r["LCSC"] else "")
    md.append(f"| {r['Qty']} | {r['References']} | {r['Value']} | {r['Description']} | `{r['Footprint']}` | {mpn} | {r['Notes']} |")
md += ["", "## To finish the assembly", "", "| Qty | For | Item | Notes |", "|---:|---|---|---|"]
for r in extra:
    md.append(f"| {r['Qty']} | {r['References']} | {r['Value']} - {r['Description']} | {r['Notes']} |")
md += ["", f"Unique line items on the board: **{len(rows)}**, placements: **{sum(r['Qty'] for r in rows)}** "
       "(all SMD on the top side except J1 and the two headers). Passives are 0603 except C2 (0805)."]
open(out_md, "w", encoding="utf-8").write("\n".join(md) + "\n")
print("bom", len(rows), "lines")
