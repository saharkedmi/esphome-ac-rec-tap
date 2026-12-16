#!/usr/bin/env bash
# Regenerate the whole hardware package: schematic -> ERC -> netlist -> PCB -> DRC.
# Usage: tools/build.sh [KiCad install dir]
set -euo pipefail
K="${1:-${KICAD_DIR:-$LOCALAPPDATA/Programs/KiCad/10.0}}"
CLI="$K/bin/kicad-cli.exe"; PY="$K/bin/python.exe"; SHARE="$K/share/kicad"
cd "$(dirname "$0")/.."
python -X utf8 tools/gen_schematic.py "$SHARE" kicad
"$CLI" sch erc --severity-all --exit-code-violations --format json -o kicad/erc.json kicad/rec-tap-carrier.kicad_sch || true
"$CLI" sch export netlist -o kicad/rec-tap-carrier.net kicad/rec-tap-carrier.kicad_sch
python -X utf8 tools/gen_module3d.py kicad/3d
"$PY" tools/gen_pcb.py "$SHARE" kicad
"$CLI" pcb drc --severity-all --schematic-parity --refill-zones --save-board --format json -o kicad/drc.json kicad/rec-tap-carrier.kicad_pcb
python -X utf8 tools/report.py kicad/erc.json kicad/drc.json

[ "${2:-}" = "--no-export" ] && exit 0
# ---------------------------------------------------------------- outputs
B=kicad/rec-tap-carrier.kicad_pcb; S=kicad/rec-tap-carrier.kicad_sch
rm -rf fab docs/img/hw && mkdir -p fab/gerbers docs/img/hw 3d
"$CLI" sch export pdf -o docs/rec-tap-carrier-schematic.pdf "$S"
"$CLI" sch export svg --exclude-drawing-sheet -o docs/img/hw "$S" && mv docs/img/hw/rec-tap-carrier.svg docs/img/hw/schematic.svg
"$CLI" pcb export pdf --layers "F.Cu,F.Silkscreen,F.Fab,Edge.Cuts" --mode-single -o docs/rec-tap-carrier-assembly-top.pdf "$B"
"$CLI" pcb export gerbers --layers "F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts" -o fab/gerbers/ "$B"
"$CLI" pcb export drill --format excellon --excellon-separate-th --generate-map --map-format gerberx2 -o fab/gerbers/ "$B"
( cd fab/gerbers && python -c "import zipfile,os; z=zipfile.ZipFile('../rec-tap-carrier-gerbers.zip','w',zipfile.ZIP_DEFLATED); [z.write(f) for f in sorted(os.listdir('.'))]" )
"$CLI" pcb export pos --side both --format csv --units mm --exclude-dnp -o fab/rec-tap-carrier-pos.csv "$B"
"$CLI" pcb export step --subst-models --include-tracks --include-zones --force -o 3d/rec-tap-carrier.step "$B"
# bare-board copy (module model removed) so the renders show the electronics
python - "$B" kicad/_bare.kicad_pcb <<'PY'
import re, sys
t = open(sys.argv[1], encoding="utf-8").read()
t = re.sub(r'\(model "\$\{KIPRJMOD\}/3d/ESP32-C3_SuperMini\.wrl".*?\n\t\t\)\n', "", t, flags=re.S)
open(sys.argv[2], "w", encoding="utf-8").write(t)
PY
R() { "$CLI" pcb render --quality high --background opaque "$@"; }
R --side top --width 1200 --height 2000 --zoom 0.92 -o docs/img/hw/pcb-top.png kicad/_bare.kicad_pcb
R --side bottom --width 1200 --height 2000 --zoom 0.92 -o docs/img/hw/pcb-bottom.png kicad/_bare.kicad_pcb
R --perspective --rotate "-50,0,30" --zoom 0.85 --width 1600 --height 1200 -o docs/img/hw/pcb-iso-bare.png kicad/_bare.kicad_pcb
R --perspective --rotate "-55,0,35" --zoom 0.8 --width 1600 --height 1200 -o docs/img/hw/pcb-iso.png "$B"
R --side right --zoom 0.9 --width 1600 --height 900 -o docs/img/hw/pcb-side.png "$B"
rm -f kicad/_bare.kicad_pcb
python -X utf8 tools/make_bom.py kicad/netlist.json fab/rec-tap-carrier-bom.csv BOM.md
echo "outputs done"
