#!/usr/bin/env python3
"""Build the REC-tap carrier PCB with KiCad's own pcbnew API.

Run with KiCad's bundled Python:
    "<KiCad>/bin/python.exe" gen_pcb.py <kicad-share-dir> <project-dir>

Reads netlist.json (written by gen_schematic.py), creates the project footprint
library (ESP32-C3 SuperMini socket), places every part, routes it, pours GND on
both layers and saves rec-tap-carrier.kicad_pcb.

Board coordinates (mm): origin = SuperMini pin "5V" (socket pin 1), +x right,
+y toward the antenna end. Top view = component side, module plugs in on top.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pcbnew as pn

SHARE = Path(sys.argv[1])
PRJ = Path(sys.argv[2])
FP = SHARE / "footprints"
NAME = "rec-tap-carrier"
ORG = (100.0, 100.0)  # place the design away from the sheet corner


def V(x: float, y: float) -> pn.VECTOR2I:
    return pn.VECTOR2I(pn.FromMM(ORG[0] + x), pn.FromMM(ORG[1] + y))


def mm(v: int) -> float:
    return pn.ToMM(v)


# ------------------------------------------------------------------ board outline
# 19 x 34 mm: the module's own width, a 14 mm "balcony" past the USB end for the
# connector and screws, and the far edge stopping just past the last pin row so
# there is no copper under the module's chip antenna.
BX0, BX1 = -9.5, 9.5
BY0, BY1 = -15.0, 19.4
CORNER = 1.0

# ------------------------------------------------------------------ the SuperMini socket footprint
PITCH = 2.54
ROW_X = 7.62  # rows are 15.24 mm apart


def make_socket_fp() -> pn.FOOTPRINT:
    fp = pn.FOOTPRINT(None)
    fp.SetFPID(pn.LIB_ID(NAME, "ESP32-C3_SuperMini_Socket"))
    fp.SetAttributes(pn.FP_THROUGH_HOLE)
    fp.SetLibDescription("ESP32-C3 SuperMini on two 1x08 2.54 mm female headers (rows 15.24 mm). "
                         "Pins 1-8: 5V GND 3V3 IO4 IO3 IO2 IO1 IO0 (right column, USB end first); "
                         "pins 9-16: IO5 IO6 IO7 IO8 IO9 IO10 IO20 IO21 (left column).")
    fp.SetKeywords("ESP32-C3 SuperMini socket header")
    for i in range(16):
        col = 0 if i < 8 else 1
        row = i % 8
        x = ROW_X if col == 0 else -ROW_X
        pad = pn.PAD(fp)
        pad.SetNumber(str(i + 1))
        pad.SetAttribute(pn.PAD_ATTRIB_PTH)
        pad.SetShape(pn.F_Cu, pn.PAD_SHAPE_RECTANGLE if i == 0 else pn.PAD_SHAPE_OVAL)
        pad.SetSize(pn.F_Cu, pn.VECTOR2I(pn.FromMM(1.7), pn.FromMM(1.7)))
        pad.SetDrillSize(pn.VECTOR2I(pn.FromMM(1.0), pn.FromMM(1.0)))
        pad.SetLayerSet(pad.PTHMask())
        pad.SetPosition(pn.VECTOR2I(pn.FromMM(x), pn.FromMM(row * PITCH)))
        fp.Add(pad)

    def line(layer, x0, y0, x1, y1, w=0.12):
        s = pn.PCB_SHAPE(fp, pn.SHAPE_T_SEGMENT)
        s.SetLayer(layer)
        s.SetStart(pn.VECTOR2I(pn.FromMM(x0), pn.FromMM(y0)))
        s.SetEnd(pn.VECTOR2I(pn.FromMM(x1), pn.FromMM(y1)))
        s.SetWidth(pn.FromMM(w))
        fp.Add(s)

    def rect(layer, x0, y0, x1, y1, w=0.12):
        line(layer, x0, y0, x1, y0, w); line(layer, x1, y0, x1, y1, w)
        line(layer, x1, y1, x0, y1, w); line(layer, x0, y1, x0, y0, w)

    # module body (fab), USB plug outline, antenna area
    rect(pn.F_Fab, -9.0, -1.6, 9.0, 20.9, 0.1)
    rect(pn.F_Fab, -4.5, -3.4, 4.5, 3.9, 0.1)          # USB-C receptacle
    rect(pn.F_Fab, -3.0, 18.6, 3.0, 20.6, 0.1)          # ceramic antenna
    # sockets (silk) - pin-1 mark
    for x in (ROW_X, -ROW_X):
        rect(pn.F_SilkS, x - 1.33, -1.33, x + 1.33, 19.11)
    # courtyard: both socket strips
    for x in (ROW_X, -ROW_X):
        rect(pn.F_CrtYd, x - 1.8, -1.8, x + 1.8, 19.6, 0.05)
    # 3D: two stock sockets + a simple module model shipped with the project
    for x in (ROW_X, -ROW_X):
        m = pn.FP_3DMODEL()
        m.m_Filename = "${KICAD10_3DMODEL_DIR}/Connector_PinSocket_2.54mm.3dshapes/PinSocket_1x08_P2.54mm_Vertical.step"
        m.m_Offset = pn.VECTOR3D(x, 0, 0)
        fp.Models().push_back(m)
    m = pn.FP_3DMODEL()
    m.m_Filename = "${KIPRJMOD}/3d/ESP32-C3_SuperMini.wrl"
    m.m_Offset = pn.VECTOR3D(0, 0, 8.5)  # sits on 8.5 mm female headers
    fp.Models().push_back(m)
    ref = fp.Reference()
    ref.SetPosition(pn.VECTOR2I(0, pn.FromMM(9)))
    ref.SetLayer(pn.F_Fab)
    fp.Value().SetPosition(pn.VECTOR2I(0, pn.FromMM(11)))
    fp.Value().SetLayer(pn.F_Fab)
    return fp


# ------------------------------------------------------------------ placement (x, y, rotation deg, side)
PLACE = {
    "U1": (0.0, 0.0, 0, "F"),
    "J1": (2.5, -6.2, 180, "F"),
    "H1": (-6.6, -12.4, 0, "F"),
    "H2": (6.6, -12.4, 0, "F"),
    # power path: +5V_IN bus runs straight down x = 2.5 from J1.1 to U2.VIN
    "C2": (3.45, -2.0, 0, "F"),
    "C5": (3.325, -0.15, 0, "F"),
    "U3": (-0.45, 1.9, 0, "F"),
    "U2": (3.6375, 2.4, 0, "F"),
    "C4": (3.95, 5.0, 180, "F"),
    "C1": (0.0, 12.85, 180, "F"),
    # REC interface
    "D2": (-1.25, -2.3, 0, "F"),
    "R2": (-5.0, 0.9, 90, "F"),
    "R3": (-3.4, 0.9, 90, "F"),
    "Q1": (-3.2, 5.5, 0, "F"),
    "D1": (2.5, 8.225, 0, "F"),
    "R1": (5.0, 7.4, 270, "F"),
    # REC test point on the bottom, on the REC trunk
    "TP1": (0.0, -1.0, 0, "B"),
}


def load_fp(fpid: str) -> pn.FOOTPRINT:
    lib, name = fpid.split(":")
    path = PRJ / f"{NAME}.pretty" if lib == NAME else FP / f"{lib}.pretty"
    fp = pn.PCB_IO_KICAD_SEXPR().FootprintLoad(str(path), name)
    if fp is None:
        raise RuntimeError(fpid)
    fp.SetFPID(pn.LIB_ID(lib, name))
    return fp


def build() -> None:
    parts = json.loads((PRJ / "netlist.json").read_text(encoding="utf-8"))

    # footprint library
    lib = PRJ / f"{NAME}.pretty"
    lib.mkdir(exist_ok=True)
    pn.PCB_IO_KICAD_SEXPR().FootprintSave(str(lib), make_socket_fp())

    board = pn.CreateEmptyBoard()
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    ds.m_TrackMinWidth = pn.FromMM(0.15)
    ds.m_MinClearance = pn.FromMM(0.15)
    ds.m_ViasMinSize = pn.FromMM(0.5)
    ds.m_MinThroughDrill = pn.FromMM(0.3)
    ds.m_HoleToHoleMin = pn.FromMM(0.5)
    ds.m_CopperEdgeClearance = pn.FromMM(0.3)
    ds.SetBoardThickness(pn.FromMM(1.6))
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(pn.FromMM(0.2))
    nc.SetTrackWidth(pn.FromMM(0.25))
    nc.SetViaDiameter(pn.FromMM(0.6))
    nc.SetViaDrill(pn.FromMM(0.3))

    tb = board.GetTitleBlock()
    tb.SetTitle("REC-line tap carrier for ESP32-C3 SuperMini")
    tb.SetRevision("1.0")
    tb.SetDate("2026-12-16")
    tb.SetCompany("github.com/saharkedmi/esphome-ac-rec-tap")

    # nets
    import re as _re
    netlist = (PRJ / f"{NAME}.net").read_text(encoding="utf-8")
    padnet = {}
    for blk in netlist.split("\n\t\t(net\n")[1:]:
        name = _re.search(r'\(name "((?:[^"\\]|\\.)*)"\)', blk).group(1)
        for r_, p_ in _re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', blk):
            padnet[(r_, p_)] = name
    netnames = sorted(set(padnet.values()))
    nets = {}
    for n in netnames:
        ni = pn.NETINFO_ITEM(board, n)
        board.Add(ni)
        nets[n] = ni

    # outline with rounded corners
    def edge_line(x0, y0, x1, y1):
        s = pn.PCB_SHAPE(board, pn.SHAPE_T_SEGMENT)
        s.SetLayer(pn.Edge_Cuts); s.SetWidth(pn.FromMM(0.1))
        s.SetStart(V(x0, y0)); s.SetEnd(V(x1, y1)); board.Add(s)

    def edge_arc(cx, cy, a0):
        import math
        s = pn.PCB_SHAPE(board, pn.SHAPE_T_ARC)
        s.SetLayer(pn.Edge_Cuts); s.SetWidth(pn.FromMM(0.1))
        pt = lambda a: V(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
        s.SetArcGeometry(pt(a0), pt(a0 + 45), pt(a0 + 90))
        board.Add(s)

    r = CORNER
    edge_line(BX0 + r, BY0, BX1 - r, BY0); edge_line(BX1, BY0 + r, BX1, BY1 - r)
    edge_line(BX1 - r, BY1, BX0 + r, BY1); edge_line(BX0, BY1 - r, BX0, BY0 + r)
    edge_arc(BX1 - r, BY0 + r, 270); edge_arc(BX1 - r, BY1 - r, 0)
    edge_arc(BX0 + r, BY1 - r, 90); edge_arc(BX0 + r, BY0 + r, 180)

    fps = {}
    for ref, p in parts.items():
        fp = load_fp(p["fp"])
        fp.SetReference(ref)
        fp.SetValue(p["value"])
        fp.SetPath(pn.KIID_PATH("/" + p["uuid"]))
        for k, v in p["fields"].items():
            fp.SetField(k, v)
            f = fp.GetField(k) if hasattr(fp, "GetField") else fp.GetFieldByName(k)
            f.SetVisible(False)
            f.SetLayer(pn.F_Fab)
        board.Add(fp)
        x, y, rot, side = PLACE[ref]
        fp.SetPosition(V(x, y))
        if side == "B":
            fp.Flip(fp.GetPosition(), pn.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            n = padnet.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(nets[n])
        # tidy silk reference: small, outside the module area where possible
        # reference designators live on the Fab layer (assembly drawing): the module
        # covers the top side and the parts sit too close for readable silk labels
        fp.Reference().SetLayer(pn.B_Fab if side == "B" else pn.F_Fab)
        fp.Reference().SetTextSize(pn.VECTOR2I(pn.FromMM(0.6), pn.FromMM(0.6)))
        fp.Reference().SetTextThickness(pn.FromMM(0.1))
        fp.Reference().SetPosition(fp.GetPosition())
        fp.Value().SetVisible(False)
        fps[ref] = fp

    def pad(ref: str, num: str) -> tuple[float, float]:
        for pd in fps[ref].Pads():
            if pd.GetNumber() == num:
                p = pd.GetPosition()
                return (round(mm(p.x) - ORG[0], 4), round(mm(p.y) - ORG[1], 4))
        raise KeyError(ref + "." + num)

    # dump pad positions for routing work
    dump = {f"{r}.{pd.GetNumber()}": (pad(r, pd.GetNumber()), pd.GetNetname()) for r, f in fps.items() for pd in f.Pads()}
    (PRJ / "pads.json").write_text(json.dumps(dump, indent=0), encoding="utf-8")

    # ---------------------------------------------------------------- routing
    def track(pts, net, w=0.25, layer=pn.F_Cu):
        pts = [pad(*p.split(".")) if isinstance(p, str) else p for p in pts]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            t = pn.PCB_TRACK(board)
            t.SetStart(V(x0, y0)); t.SetEnd(V(x1, y1))
            t.SetWidth(pn.FromMM(w)); t.SetLayer(layer); t.SetNet(nets[net])
            board.Add(t)

    def via(x, y, net):
        v = pn.PCB_VIA(board)
        v.SetPosition(V(x, y)); v.SetDrill(pn.FromMM(0.3)); v.SetWidth(pn.F_Cu, pn.FromMM(0.6))
        v.SetNet(nets[net]); board.Add(v)

    for route in ROUTES:
        kind = route[0]
        if kind == "t":
            _, net, w, layer, pts = route
            track(pts, net, w, pn.F_Cu if layer == "F" else pn.B_Cu)
        elif kind == "v":
            _, net, x, y = route
            via(x, y, net)

    # ---------------------------------------------------------------- GND pours (both layers)
    for layer in (pn.F_Cu, pn.B_Cu):
        z = pn.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(nets["GND"])
        z.SetLocalClearance(pn.FromMM(0.25))
        z.SetMinThickness(pn.FromMM(0.2))
        z.SetPadConnection(pn.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(pn.FromMM(0.25))
        z.SetThermalReliefSpokeWidth(pn.FromMM(0.35))
        ol = z.Outline()
        ol.NewOutline()
        for (x, y) in [(BX0, BY0), (BX1, BY0), (BX1, ANT_KEEPOUT_Y), (BX0, ANT_KEEPOUT_Y)]:
            ol.Append(V(x, y))
        z.SetAssignedPriority(0)
        board.Add(z)

    # keep-out: no copper pour toward the module's antenna end
    ko = pn.ZONE(board)
    ko.SetIsRuleArea(True)
    ko.SetDoNotAllowZoneFills(True)
    ko.SetDoNotAllowTracks(True)
    ko.SetDoNotAllowVias(True)
    ko.SetDoNotAllowPads(False)
    ko.SetDoNotAllowFootprints(False)
    ko.SetLayerSet(pn.LSET.AllCuMask())
    ko.SetZoneName("antenna keep-out")
    ol = ko.Outline(); ol.NewOutline()
    for (x, y) in [(BX0 + 2.6, ANT_KEEPOUT_Y), (BX1 - 2.6, ANT_KEEPOUT_Y), (BX1 - 2.6, BY1), (BX0 + 2.6, BY1)]:
        ol.Append(V(x, y))
    board.Add(ko)

    # silkscreen texts (bottom: name, pinout, revision)
    def text(s, x, y, size=0.8, layer=pn.B_SilkS, mirror=True, bold=False, angle=0):
        t = pn.PCB_TEXT(board)
        t.SetTextAngleDegrees(angle)
        t.SetText(s); t.SetPosition(V(x, y)); t.SetLayer(layer)
        t.SetTextSize(pn.VECTOR2I(pn.FromMM(size), pn.FromMM(size)))
        t.SetTextThickness(pn.FromMM(size * 0.15 if not bold else size * 0.2))
        t.SetMirrored(mirror)
        board.Add(t)

    text("REC-TAP C3 v1.0", 0, -13.4, 0.8, bold=True)
    text("1=5V 2=REC 3=GND", 0, -9.2, 0.8)
    text("TP1=REC", 0, -2.6, 0.8)
    text("esphome-ac-rec-tap", 0, 16.3, 0.8)
    for lbl, x in (("5V", 2.5), ("REC", 0.0), ("GND", -2.5)):
        text(lbl, x, -11.6, 0.8, pn.F_SilkS, False, angle=90)

    filler = pn.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    out = PRJ / f"{NAME}.kicad_pcb"
    board.Save(str(out))
    print("saved", out)


ANT_KEEPOUT_Y = 16.6

# ("t", net, width, layer, [points])  points are "REF.PAD" or (x, y)
# ("v", net, x, y)
ROUTES: list = []
ROUTES_FILE = Path(__file__).with_name("routes.py")
if ROUTES_FILE.exists():
    exec(ROUTES_FILE.read_text(encoding="utf-8"))

if __name__ == "__main__":
    build()
