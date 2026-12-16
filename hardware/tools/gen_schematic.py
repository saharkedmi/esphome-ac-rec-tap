#!/usr/bin/env python3
"""Generate the REC-tap carrier schematic (KiCad 10) from the stock KiCad libraries.

The schematic is produced from this script so the design is reviewable as code and
reproducible. Run:   python gen_schematic.py <kicad-share-dir> <out-dir>
Writes <out-dir>/rec-tap-carrier.kicad_sch and <out-dir>/rec-tap-carrier.kicad_sym (project lib).
"""
from __future__ import annotations

import json
import re
import sys
import uuid
from pathlib import Path

KICAD = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"C:/Program Files/KiCad/10.0/share/kicad")
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[1] / "kicad"
PROJECT = "rec-tap-carrier"
ROOT_UUID = str(uuid.uuid5(uuid.NAMESPACE_URL, "rec-tap-carrier/root"))


def uid(tag: str) -> str:
    """Deterministic UUIDs so regenerating gives a stable diff."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "rec-tap-carrier/" + tag))


# ----------------------------------------------------------------- s-expression helpers
def sexpr_block(text: str, start: int) -> str:
    depth = 0
    in_str = False
    i = start
    while i < len(text):
        c = text[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
        i += 1
    raise ValueError("unbalanced")


_libcache: dict[str, str] = {}


def lib_text(lib: str) -> str:
    if lib not in _libcache:
        _libcache[lib] = (KICAD / "symbols" / f"{lib}.kicad_sym").read_text(encoding="utf-8")
    return _libcache[lib]


def find_symbol(lib: str, name: str) -> str:
    t = lib_text(lib)
    m = re.search(r'\n\t\(symbol "' + re.escape(name) + r'"\n', t)
    if not m:
        raise KeyError(f"{lib}:{name}")
    return sexpr_block(t, m.start() + 2)


def resolve(lib: str, name: str) -> str:
    """Return a flat symbol definition (handles `extends`)."""
    s = find_symbol(lib, name)
    m = re.search(r'\(extends "([^"]+)"\)', s)
    if not m:
        return s
    parent = resolve(lib, m.group(1))

    def prop_blocks(sym: str) -> dict[str, tuple[int, str]]:
        out = {}
        for mm in re.finditer(r'\(property "([^"]+)"', sym):
            out.setdefault(mm.group(1), (mm.start(), sexpr_block(sym, mm.start())))
        return out

    out = parent
    for k, (_, blk) in prop_blocks(s).items():   # child's properties win, whole block
        pb = prop_blocks(out)
        if k in pb:
            out = out.replace(pb[k][1], blk, 1)
        else:
            last = max(pos + len(b_) for pos, b_ in pb.values())
            out = out[:last] + "\n\t\t" + blk + out[last:]
    pname = m.group(1)
    out = out.replace(f'(symbol "{pname}"', f'(symbol "{name}"', 1)
    out = re.sub(r'\(symbol "' + re.escape(pname) + r'_(\d+)_(\d+)"', lambda mm: f'(symbol "{name}_{mm.group(1)}_{mm.group(2)}"', out)
    return out


def pins_of(sym: str) -> dict[str, tuple[float, float, int, str]]:
    """pin number -> (x, y, angle, name) in symbol coordinates (y up)."""
    res = {}
    for m in re.finditer(r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\).*?\(name "([^"]*)".*?\(number "([^"]*)"', sym, re.S):
        x, y, a, nm, num = float(m.group(1)), float(m.group(2)), int(m.group(3)), m.group(4), m.group(5)
        res[num] = (x, y, a, nm)
    return res


# ----------------------------------------------------------------- custom symbols (project lib)
def supermini_symbol() -> str:
    """ESP32-C3 SuperMini, numbered to match the socket footprint (see gen_pcb.py)."""
    left = [("1", "5V", "power_in"), ("2", "GND", "power_in"), ("3", "3V3", "power_out")]
    right = [("4", "GPIO4", "bidirectional"), ("5", "GPIO3", "bidirectional"), ("6", "GPIO2", "bidirectional"),
             ("7", "GPIO1", "bidirectional"), ("8", "GPIO0", "bidirectional"), ("9", "GPIO5", "bidirectional"),
             ("10", "GPIO6", "bidirectional"), ("11", "GPIO7", "bidirectional"), ("12", "GPIO8", "bidirectional"),
             ("13", "GPIO9", "bidirectional"), ("14", "GPIO10", "bidirectional"), ("15", "GPIO20", "bidirectional"),
             ("16", "GPIO21", "bidirectional")]
    pins = []
    for i, (num, nm, typ) in enumerate(left):
        y = 12.7 - i * 5.08
        pins.append(f'(pin {typ} line (at -12.7 {y:.2f} 0) (length 2.54) (name "{nm}" (effects (font (size 1.27 1.27)))) (number "{num}" (effects (font (size 1.27 1.27)))))')
    for i, (num, nm, typ) in enumerate(right):
        y = 15.24 - i * 2.54
        pins.append(f'(pin {typ} line (at 12.7 {y:.2f} 180) (length 2.54) (name "{nm}" (effects (font (size 1.27 1.27)))) (number "{num}" (effects (font (size 1.27 1.27)))))')
    return f'''(symbol "ESP32-C3_SuperMini"
		(exclude_from_sim no) (in_bom yes) (on_board yes)
		(property "Reference" "U" (at 0 20.32 0) (effects (font (size 1.27 1.27))))
		(property "Value" "ESP32-C3_SuperMini" (at 0 -20.32 0) (effects (font (size 1.27 1.27))))
		(property "Footprint" "rec-tap-carrier:ESP32-C3_SuperMini_Socket" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
		(property "Datasheet" "https://www.espboards.dev/esp32/esp32-c3-super-mini/" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
		(property "Description" "ESP32-C3 SuperMini module (2x8, 2.54 mm, rows 15.24 mm apart), plugged into two 1x08 sockets" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
		(symbol "ESP32-C3_SuperMini_0_1"
			(rectangle (start -10.16 17.78) (end 10.16 -17.78) (stroke (width 0.254) (type default)) (fill (type background)))
		)
		(symbol "ESP32-C3_SuperMini_1_1"
			{chr(10).join(pins)}
		)
		(embedded_fonts no)
	)'''


def tps22918_symbol() -> str:
    s = resolve("Power_Management", "TPS22917DBV")
    s = s.replace('(symbol "TPS22917DBV', '(symbol "TPS22918DBV')
    s = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "TPS22918DBV"', s, count=1)
    s = re.sub(r'\(property "Datasheet" "[^"]*"', '(property "Datasheet" "https://www.ti.com/lit/ds/symlink/tps22918.pdf"', s, count=1)
    s = re.sub(r'\(property "Description" "[^"]*"', '(property "Description" "5.5V 2A 52mOhm load switch, adjustable rise time (CT) and quick output discharge (QOD), SOT-23-6"', s, count=1)
    return s


# ----------------------------------------------------------------- the design
# (ref, lib_id, value, footprint, x, y, rot, {pin: net}, extra fields)
PARTS = [
    # --- power entry and clean power-up
    ("J1", "Connector_Generic:Conn_01x03", "AC CN1 tap", "Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical", 30.48, 60.96, 180,
     {"1": "+5V_IN", "2": "REC", "3": "GND"}, {"MPN": "JST B3B-XH-A", "Note": "1=+5V 2=REC 3=GND"}),
    ("C2", "Device:C", "10u", "Capacitor_SMD:C_0805_2012Metric", 50.8, 60.96, 0, {"1": "+5V_IN", "2": "GND"}, {"MPN": "X5R 10V 0805"}),
    ("C5", "Device:C", "100n", "Capacitor_SMD:C_0603_1608Metric", 63.5, 60.96, 0, {"1": "+5V_IN", "2": "GND"}, {"MPN": "X7R 16V 0603"}),
    ("U3", "Power_Supervisor:LM809", "LM809M3-4.38", "Package_TO_SOT_SMD:SOT-23", 83.82, 60.96, 0,
     {"1": "GND", "2": "PWR_EN", "3": "+5V_IN"}, {"MPN": "LM809M3X-4.38/NOPB (alt: MAX809MEUR)",
                                                  "Note": "push-pull active-low RESET, 4.38 V, 240 ms"}),
    ("U2", "rec-tap-carrier:TPS22918DBV", "TPS22918DBV", "Package_TO_SOT_SMD:SOT-23-6", 132.08, 60.96, 0,
     {"1": "+5V_IN", "2": "GND", "3": "PWR_EN", "4": "CT", "6": "+5V_SW"}, {"MPN": "TPS22918DBVR"}),
    ("C4", "Device:C", "2n2", "Capacitor_SMD:C_0603_1608Metric", 116.84, 83.82, 0, {"1": "CT", "2": "GND"},
     {"MPN": "X7R 25V 0603", "Note": "CT: ~5.4 ms rise at 5 V (TI table 2)"}),
    ("C1", "Device:C_Polarized", "100u", "Capacitor_SMD:CP_Elec_6.3x5.4", 165.1, 60.96, 0, {"1": "+5V_SW", "2": "GND"},
     {"MPN": "100uF 10V 6.3x5.4 SMD electrolytic", "Note": "Wi-Fi TX reservoir, inrush ~75 mA through U2"}),
    # --- REC interface
    ("D2", "Device:D_TVS", "PESD5V0S1BA", "Diode_SMD:D_SOD-323", 30.48, 111.76, 90, {"1": "REC", "2": "GND"},
     {"MPN": "Nexperia PESD5V0S1BA", "Note": "ESD on the wire that leaves the board"}),
    ("D1", "Device:D_Schottky", "BAT54WS", "Diode_SMD:D_SOD-323", 63.5, 104.14, 180, {"1": "REC", "2": "RX"},
     {"MPN": "BAT54WS (alt: 1N5819WS)", "Note": "cathode on REC: never loads the line"}),
    ("R1", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 83.82, 99.06, 0, {"1": "+3V3", "2": "RX"}, {"MPN": "1% 0603"}),
    ("Q1", "Transistor_FET:2N7002", "2N7002", "Package_TO_SOT_SMD:SOT-23", 58.42, 129.54, 0,
     {"1": "GATE", "2": "GND", "3": "REC"}, {"MPN": "2N7002 (alt: BSS138)", "Note": "open-drain injection on REC"}),
    ("R2", "Device:R", "100", "Resistor_SMD:R_0603_1608Metric", 91.44, 129.54, 90, {"1": "GATE", "2": "TX"}, {"MPN": "1% 0603"}),
    ("R3", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 43.18, 139.7, 0, {"1": "GATE", "2": "GND"},
     {"MPN": "1% 0603", "Note": "Q1 off while the ESP boots"}),
    # --- MCU
    ("U1", "rec-tap-carrier:ESP32-C3_SuperMini", "ESP32-C3_SuperMini", "rec-tap-carrier:ESP32-C3_SuperMini_Socket", 190.5, 116.84, 0,
     {"1": "+5V_SW", "2": "GND", "3": "+3V3", "4": "RX", "9": "TX"},
     {"MPN": "ESP32-C3 SuperMini + 2x PinSocket 1x08 2.54 mm", "Note": "GPIO4 = remote_receiver, GPIO5 = remote_transmitter"}),
    # --- test points and holes
    ("TP1", "Connector:TestPoint", "REC", "TestPoint:TestPoint_Pad_D1.0mm", 243.84, 71.12, 0, {"1": "REC"}, {}),
    ("H1", "Mechanical:MountingHole", "M2", "MountingHole:MountingHole_2.2mm_M2", 236.22, 91.44, 0, {}, {}),
    ("H2", "Mechanical:MountingHole", "M2", "MountingHole:MountingHole_2.2mm_M2", 251.46, 91.44, 0, {}, {}),
    # --- ERC power flags
    ("#FLG01", "power:PWR_FLAG", "PWR_FLAG", "", 25.4, 40.64, 0, {"1": "+5V_IN"}, {}),
    ("#FLG02", "power:PWR_FLAG", "PWR_FLAG", "", 38.1, 40.64, 0, {"1": "GND"}, {}),
]

FIELDS = {  # ref: (ref dx, dy, value dx, dy, justify) relative to the symbol
    "U1": (0, -20.32, 0, 20.32, None),
    "U2": (0, -8.89, 0, -6.35, None),
    "U3": (6.35, -5.08, 6.35, 5.08, "left"),
    "Q1": (5.08, -1.27, 5.08, 1.27, "left"),
    "TP1": (2.54, -1.27, 2.54, 1.27, "left"),
    "D2": (-6.35, -1.27, -10.16, 1.27, None),
}
NC_PINS = {"U1", "U2"}  # U2 pin 5 (QOD) left open = quick discharge disabled (datasheet option 3)

NOTES = [
    (20.32, 25.4, "Power entry: J1 is wired to the AC's CN1 (take +5V on the connector side of the receiver's 100R filter).\n"
                  "U3 keeps U2 off until +5V_IN > 4.38 V for 240 ms, then U2 ramps +5V_SW in ~5 ms.\n"
                  "This replaces the EN capacitor, which the SuperMini does not break out."),
    (20.32, 160.02, "REC interface. Idle: TX low, Q1 off, D1 reverse-biased -> the AC cannot see the carrier board.\n"
                  "RX: REC low pulls GPIO4 to ~0.35 V through D1; REC high leaves GPIO4 at 3V3 via R1.\n"
                  "TX: GPIO5 high turns Q1 on and pulls REC low (baseband, no carrier)."),
    (226.06, 55.88, "TP1 (bottom side), M2 holes.\n+5V, GND, 3V3: probe the\nsocket solder joints."),
]


def lib_id_split(lib_id: str) -> tuple[str, str]:
    return tuple(lib_id.split(":", 1))  # type: ignore[return-value]


def build() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    custom = {"ESP32-C3_SuperMini": supermini_symbol(), "TPS22918DBV": tps22918_symbol()}
    # project symbol library
    (OUT / f"{PROJECT}.kicad_sym").write_text(
        '(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "gen_schematic.py")\n\t(generator_version "10.0")\n\t'
        + "\n\t".join(custom.values()) + "\n)\n", encoding="utf-8")

    lib_defs: dict[str, str] = {}
    pinmaps: dict[str, dict] = {}
    for p in PARTS:
        lid = p[1]
        if lid in lib_defs:
            continue
        lib, name = lib_id_split(lid)
        s = custom[name] if lib == PROJECT else resolve(lib, name)
        pinmaps[lid] = pins_of(s)
        lib_defs[lid] = s.replace(f'(symbol "{name}"', f'(symbol "{lid}"', 1)

    items: list[str] = []
    for ref, lid, value, fp, x, y, rot, nets, extra in PARTS:
        su = uid("sym/" + ref)
        import math as _m
        _pins = pinmaps[lid]
        _rot = [(px * _m.cos(_m.radians(rot)) - py * _m.sin(_m.radians(rot)), px * _m.sin(_m.radians(rot)) + py * _m.cos(_m.radians(rot))) for px, py, _, _ in _pins.values()]
        if ref in FIELDS:
            rdx, rdy, vdx, vdy, jst = FIELDS[ref]
        elif len(_pins) == 2 and abs(_rot[0][0] - _rot[1][0]) < 0.1:      # vertical 2-pin part
            rdx, rdy, vdx, vdy, jst = 3.81, -1.27, 3.81, 1.27, "left"
        elif len(_pins) == 2:                                               # horizontal 2-pin part
            rdx, rdy, vdx, vdy, jst = 0, -3.18, 0, 3.18, None
        else:
            rdx, rdy, vdx, vdy, jst = 0, -6.35, 0, 6.35, None
        _j = f" (justify {jst})" if jst else ""
        props = [
            f'(property "Reference" "{ref}" (at {x + rdx} {y + rdy} {rot % 180}) (effects (font (size 1.27 1.27)){_j}))',
            f'(property "Value" "{value}" (at {x + vdx} {y + vdy} {rot % 180}) (effects (font (size 1.27 1.27)){_j}))',
            f'(property "Footprint" "{fp}" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            f'(property "Datasheet" "" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))',
        ]
        for k, v in extra.items():
            props.append(f'(property "{k}" {json.dumps(v)} (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        pins = pinmaps[lid]
        pin_uuid = "\n".join(f'(pin "{n}" (uuid "{uid(f"pin/{ref}/{n}")}"))' for n in pins)
        is_power = ref.startswith("#")
        items.append(f'''(symbol (lib_id "{lid}") (at {x} {y} {rot}) (unit 1) (exclude_from_sim no) (in_bom {"no" if is_power or ref.startswith(("TP", "H")) else "yes"}) (on_board {"no" if is_power else "yes"}) (dnp no)
		(uuid "{su}")
		{" ".join(props)}
		{pin_uuid}
		(instances (project "{PROJECT}" (path "/{ROOT_UUID}" (reference "{ref}") (unit 1))))
	)''')
        # wire stub + label on every connected pin
        for num, net in nets.items():
            px, py, ang, _ = pins[num]
            # rotate symbol coords (y up) by rot, then flip to schematic (y down)
            import math
            r = math.radians(rot)
            rx = px * math.cos(r) - py * math.sin(r)
            ry = px * math.sin(r) + py * math.cos(r)
            ax, ay = x + rx, y - ry
            a = (ang + rot) % 360
            # outward direction from the pin end (opposite to the pin's direction into the body)
            dx, dy = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[a]
            ex, ey = round(ax + dx * 2.54, 2), round(ay + dy * 2.54, 2)
            ax, ay = round(ax, 2), round(ay, 2)
            items.append(f'(wire (pts (xy {ax} {ay}) (xy {ex} {ey})) (stroke (width 0) (type default)) (uuid "{uid(f"w/{ref}/{num}")}"))')
            lang = {(-1, 0): 180, (1, 0): 0, (0, 1): 270, (0, -1): 90}[(dx, dy)]
            just = "right" if lang == 180 else "left"
            items.append(f'(global_label "{net}" (shape passive) (at {ex} {ey} {lang}) (fields_autoplaced yes) (effects (font (size 1.27 1.27)) (justify {just})) (uuid "{uid(f"l/{ref}/{num}")}") '
                         f'(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {ex} {ey} 0) (effects (font (size 1.27 1.27)) (hide yes))))')
        # no-connect flags on unused U1 pins
        if ref in NC_PINS:
            for num, (px, py, ang, _) in pins.items():
                if num not in nets:
                    items.append(f'(no_connect (at {round(x + px, 2)} {round(y - py, 2)}) (uuid "{uid(f"nc/{ref}/{num}")}"))')

    for i, (x, y, txt) in enumerate(NOTES):
        items.append(f'(text {json.dumps(txt)} (exclude_from_sim no) (at {x} {y} 0) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{uid(f"note/{i}")}"))')

    sch = f'''(kicad_sch
	(version 20250610)
	(generator "gen_schematic.py")
	(generator_version "10.0")
	(uuid "{ROOT_UUID}")
	(paper "A4")
	(title_block
		(title "REC-line tap carrier for ESP32-C3 SuperMini")
		(date "2026-12-16")
		(rev "1.0")
		(company "github.com/saharkedmi/esphome-ac-rec-tap")
		(comment 1 "Sniff the AC remote and inject frames on the IR receiver's demodulated REC line")
		(comment 2 "MIT license")
	)
	(lib_symbols
		{chr(10).join(lib_defs.values())}
	)
	{chr(10).join(items)}
	(sheet_instances (path "/" (page "1")))
	(embedded_fonts no)
)
'''
    (OUT / f"{PROJECT}.kicad_sch").write_text(sch, encoding="utf-8")
    # net list for the PCB generator
    nets = {p[0]: {"fp": p[3], "value": p[2], "nets": p[7], "uuid": uid("sym/" + p[0]), "fields": p[8]}
            for p in PARTS if not p[0].startswith("#")}
    (OUT / "netlist.json").write_text(json.dumps(nets, indent=1), encoding="utf-8")
    libs = sorted({p[1].split(":")[0] for p in PARTS} - {PROJECT})
    fplibs = sorted({p[3].split(":")[0] for p in PARTS if p[3]} - {PROJECT})
    sym = ['(sym_lib_table', '  (version 7)', f'  (lib (name "{PROJECT}")(type "KiCad")(uri "${{KIPRJMOD}}/{PROJECT}.kicad_sym")(options "")(descr "Project symbols"))']
    sym += [f'  (lib (name "{l}")(type "KiCad")(uri "${{KICAD10_SYMBOL_DIR}}/{l}.kicad_sym")(options "")(descr ""))' for l in libs]
    fp = ['(fp_lib_table', '  (version 7)', f'  (lib (name "{PROJECT}")(type "KiCad")(uri "${{KIPRJMOD}}/{PROJECT}.pretty")(options "")(descr "Project footprints"))']
    fp += [f'  (lib (name "{l}")(type "KiCad")(uri "${{KICAD10_FOOTPRINT_DIR}}/{l}.pretty")(options "")(descr ""))' for l in fplibs]
    (OUT / "sym-lib-table").write_text("\n".join(sym + [")"]) + "\n", encoding="utf-8")
    (OUT / "fp-lib-table").write_text("\n".join(fp + [")"]) + "\n", encoding="utf-8")
    print("ok", OUT)


if __name__ == "__main__":
    build()
