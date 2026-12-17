#!/usr/bin/env python3
"""Place a key board (M2 step 1): outline, footprints and nets from layout/keys.json and the schematic.

Run with KiCad's Python (it needs pcbnew):
    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/pcb_keys.py left
`--force` overwrites a board that already has tracks (routing is lost).

What it does, all from data (a changed layout or decision is a re-run):
- reads the schematic's netlist (kicad-cli), loads every footprint, sets nets and the schematic link (parity);
- per key: hotswap socket footprint at the key centre (front side; the socket itself is on the back), and on the
  back the LED (reverse mount, window south of the switch, as the M0 test cell, DIN on the west side), the matrix diode east of the LED
  and the LED's 100 n west of it; stabiliser holes for keys of 2u and more;
- board outline with straight edges (user, 2026-11-13): outer, front (parallel to the bottom row), inner (along
  the split) and rear (parallel to the F-row chord, REAR mm behind the caps: the full-width rear strip);
- a board whose schematic has the USB-C port (every key board since 2026-12-17; tools/sch_keys.py port_on_board): its parts on the back of the bay (PORT);
- rear strip: port bay at the inner end (2x6 header on the FRONT side, pins up, user 2026-11-13), expander,
  LED rail switch, passives, spare header; provisional M2 holes (user: place now, the case may move them at M3);
- writes the board-house rules (D6: JLCPCB, they assemble; all SMD parts on the back) into the .kicad_pro.

Mirror rule for mated headers (M1 review): the lower board carries a PinHeader footprint on its top side, the
upper board a PinSocket footprint on its BOTTOM side. KiCad's 2-row PinSocket footprints have the columns
swapped against PinHeader, so flipped to the bottom they put pin 1 on pin 1. Any other arrangement (socket on a
top side, entered from below, or two boards face to face) needs one footprint mirrored by hand and a check.
BAY below is the frozen bay geometry; the port board (and later pods) must use the same numbers.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parent.parent
HW = ROOT / "hardware"
KICAD = Path("/Applications/KiCad/KiCad.app/Contents")
CLI = KICAD / "MacOS" / "kicad-cli"
STOCK = KICAD / "SharedSupport" / "footprints"
PROJECT_LIBS = {
    "keyboard": HW / "lib" / "keyboard.pretty",
    "Switch_Keyboard_Hotswap_Kailh": HW / "lib" / "kiswitch" / "Switch_Keyboard_Hotswap_Kailh.pretty",
    "Mounting_Keyboard_Stabilizer": HW / "lib" / "kiswitch" / "Mounting_Keyboard_Stabilizer.pretty",
}

# ---- parameters (mm) ----------------------------------------------------------------------------
PITCH = 19.05
CAP_GAP = 1.05          # keycap = cell - 1.05 (layout/keys.json convention)
MARGIN_SIDE = 4.0       # outer and inner edge, beyond the caps
MARGIN_FRONT = 6.0      # front edge: room for the M2 holes
REAR = 25.0             # rear strip depth behind the F-row caps
FILLET = 3.0
LED_AT = (0.0, 4.7)     # as mech/testcell (window south of the switch)
DIODE_AT = (6.9, 4.2)   # east of the LED, long axis north-south, anode north (towards socket pad 2)
CAP_AT = (4.7, 3.7)     # the LED's 100 n: between LED and diode, +5V pad 1.5 mm from the LED's VDD pad (PCB review; was west, 9.5 mm of track)
CHIP_T = 9.0            # expander centre line in the strip
DECOUPLE_T = 3.2        # expander decoupling: mm in front of its front pin row
TP_AT = (10.0, 4.6)     # LED_DOUT test pad, in the last LED's cell, east of its diode
STAB_FP = ("Mounting_Keyboard_Stabilizer", "Stabilizer_Cherry_MX_2.00u")   # Cherry: same spacing for 2u-2.75u
HOLE_FP = ("MountingHole", "MountingHole_2.2mm_M2")
SCREW_KEEP = 7.0        # screw seat (user, 2026-11-23): a circle of this diameter round every mounting hole stays free of tracks,
                        # vias, pads and parts on both outer layers (largest seat: 6.5 mm boss + 0.25); GND pour may stay.
                        # Rule area SCREW (tracks and vias: DRC and the autorouter); everything by tools/screw_clear.py
# Port bay, frozen: local frame (a along the rear edge towards the inner end, t rearwards from the F-row cap
# line), origin on the bay centre line. Port board about 30 x 25 mm; its receptacle looks out of the rear edge.
BAY = {"width": 30.0, "header": (0.0, 7.0), "screws": ((-11.5, 20.0), (9.0, 20.0))}
# The USB-C port on the key board itself (user, 2026-12-16; every key board since 2026-12-17, read here from
# the netlist). Receptacle under the board with every other SMD part, between the two bay screws, mouth to the rear. Frame
# PORT: x from its centre line (bay a = x + REC_A), t as the bay's. (ref prefix, nets, x, t, angle). The ESD arrays stand
# left and right of the wiring that leaves the receptacle, the regulator's group on the split side of the header, away
# from the expander on `left`. Copper: tools/route_keys.py port_copper.
REC_A = -1.25
REC_T = REAR - 3.26     # footprint origin: mouth 0.53 mm past the board edge (RECEPTACLE_EDGE in tools/pcb_hub.py)
PORT = [
    ("U", ("INT_CONN", "LED_DIN", "CS_CONN", "CC1", "GND"), -5.0, 11.55, 0),
    ("U", ("MISO_CONN", "SCK", "MOSI", "CC2", "GND"), 9.0, 13.1, 0),
    ("D", ("+5V", "+5V", "+5V", "GND", "GND", "GND", "GND"), -9.2, 12.55, 0),      # VBUS TVS
    ("R", ("CC1", "GND"), -7.6, 14.9, 180),
    ("R", ("CC2", "GND"), 13.3, 14.05, 0),
    ("R", ("CS", "CS_CONN"), 2.2, 10.4, 0),
    ("R", ("MISO", "MISO_CONN"), 6.1, 10.2, 0),
    ("R", ("INT", "INT_CONN"), -9.35, 10.2, 180),
    ("R", ("+3V3", "INT"), -12.3, 9.3, 90),
    ("C", ("+3V3", "GND"), -12.6, 13.0, 0),
    ("U", ("+5V", "+5V", "GND", "+3V3_LDO"), 12.8, 8.6, 0),
    ("C", ("+5V", "GND"), 13.1, 11.5, 0),
    ("C", ("+3V3_LDO", "GND"), 12.8, 5.7, 180),
    ("D", ("+3V3", "+3V3_LDO"), 12.8, 3.4, 0),
    ("R", ("+3V3", "CS"), 4.0, 3.3, 180),
    ("C", ("CS", "GND"), -0.1, 3.3, 180),
]
# `right` (2026-12-16): the chips are on the header's other side, so the two parts of the port that hang on INT and +3V3 there
# move with them: (ref prefix, nets) -> x, t, angle
PORT_MOVED = {"right": {("C", ("+3V3", "GND")): (8.26, 3.3, 180), ("R", ("+3V3", "INT")): (20.5, 4.4, 0),
                        ("R", ("+3V3", "CS")): (4.3, 3.3, 180)}}                      # 0.3 mm aside for a via beside its CS pad
# `right`: its LED supply enters the key field at the split edge. With the port in the bay, +5V to a rail switch beside the chips
# and +5V_LED back would cross the port twice; the switch, its parts and the 220 R stand between the bay header and the split
# edge instead. (ref prefix, nets, value or None, x, t, angle), frame as PORT. Copper: tools/route_keys.py RIGHT_TRACKS.
RAIL = {"right": [
    ("U", ("+5V", "GND", "LED_EN", "LED_CT", "+5V_LED", "+5V_LED"), None, -10.7, 7.2, 180),
    ("C", ("+5V", "GND"), "10u", -7.35, 7.1, 270),
    ("R", ("LED_EN", "GND"), None, -8.0, 4.0, 0),
    ("C", ("LED_CT", "GND"), None, -13.3, 4.45, 180),
    ("C", ("+5V_LED", "GND"), "100u", -12.9, 1.8, 0),
    ("C", ("+5V_LED", "GND"), "10u", -13.2, 10.2, 0),
    ("R", ("LED_D0", "LED_DIN"), None, -3.9, 2.2, 180),
]}

# The dial on `right` (user, 2026-12-17; was hardware/dial on top of the plate): encoder on the key board's front side with a 15 mm
# shaft, everything else on the back. Dial frame = its key's frame (x, y to the front). The encoder stands turned by 180
# degrees: A / C / B to the rear (A at x +2.5), S1 (x +2.5) / S2 to the front. Filter parts behind it, diode and the
# unfitted ESD footprint between its pins. (reference prefix, nets, x, y, angle). Copper: tools/route_keys.py DIAL_TRACKS.
DIAL = [
    ("R", ("DIAL_A_SW", "DIAL_A"), 2.5, -11.1, 90),
    ("C", ("DIAL_A", "GND"), 5.0, -11.1, 270),
    ("R", ("DIAL_B_SW", "DIAL_B"), -2.5, -11.1, 90),
    ("C", ("DIAL_B", "GND"), -5.0, -11.1, 270),
    ("U", ("DIAL_A_SW", "DIAL_B_SW", "N_R0C10", "COL10", "GND"), 0.0, -2.2, 180),
]
DIAL_DIODE = (0.0, 3.2, 0)                                      # cathode to the west

# D6 (user, 2026-11-13): JLCPCB makes and assembles. Their 2-layer limits with margin.
RULES = {"min_clearance": 0.15, "min_track_width": 0.15, "min_via_diameter": 0.5, "min_via_annular_width": 0.13,
         "min_through_hole_diameter": 0.3, "min_hole_to_hole": 0.5, "min_hole_clearance": 0.25,
         "min_copper_edge_clearance": 0.3, "min_silk_clearance": 0.0, "min_resolved_spokes": 1}
DEFAULT_CLASS = {"name": "Default", "clearance": 0.2, "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3,
                 "priority": 2147483647, "schematic_color": "rgba(0, 0, 0, 0.000)", "pcb_color": "rgba(0, 0, 0, 0.000)",
                 "bus_width": 12, "wire_width": 6, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                 "diff_pair_width": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25}

# Supply nets: wide tracks for the LED rail (up to 36 mA per LED), larger vias. GND tracks only tie the pads to
# the GND pours on both sides (tools/route_keys.py), so they stay narrower: 0.8 mm GND tracks wall the router in.
POWER_CLASS = dict(DEFAULT_CLASS, name="Power", track_width=0.8, via_diameter=0.8, via_drill=0.4, priority=0)
GND_CLASS = dict(DEFAULT_CLASS, name="Ground", track_width=0.4, priority=1)
CLASS_OF = {"GND": "Ground", "/+5V": "Power", "/+5V_LED": "Power"}

mm = pcbnew.FromMM


def vec(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def rot(dx, dy, deg):
    """Offset (dx, dy) in a frame turned `deg` clockwise seen from above (y down)."""
    a = math.radians(deg)
    return dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)


# ---- schematic ----------------------------------------------------------------------------------
def read_netlist(sch):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "n.xml"
        subprocess.run([str(CLI), "sch", "export", "netlist", "--format", "kicadxml", "-o", str(out), str(sch)],
                       check=True, capture_output=True)
        root = ET.parse(out).getroot()
    comps = {}
    for c in root.find("components"):
        props = {p.get("name"): p.get("value") for p in c.findall("property")}
        fields = {f.get("name"): f.text or "" for f in c.findall("fields/field")
                  if f.get("name") not in ("Footprint", "Datasheet", "Description")}
        comps[c.get("ref")] = {"value": c.findtext("value"), "fp": c.findtext("footprint"), "fields": fields,
                               "uuid": c.findtext("tstamps"), "key": fields.get("KeyID"), "nets": {},
                               "no_bom": "exclude_from_bom" in props, "dnp": "dnp" in props, "no_pos": "exclude_from_board" in props}
    for net in root.find("nets"):
        for node in net.findall("node"):
            comps[node.get("ref")]["nets"][node.get("pin")] = net.get("name")
    return comps


def load_fp(fpid):
    lib, name = fpid.split(":", 1) if isinstance(fpid, str) else fpid
    path = PROJECT_LIBS.get(lib, STOCK / f"{lib}.pretty")
    fp = pcbnew.FootprintLoad(str(path), name)
    if fp is None:
        sys.exit(f"footprint not found: {lib}:{name}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def screw_seat(b, x, y, d=None):
    """Rule area SCREW round a mounting hole at x, y (mm): no tracks, no vias, F.Cu and B.Cu; a 24-gon round the circle."""
    r = (d or SCREW_KEEP) / 2 / math.cos(math.pi / 24)
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    ls = pcbnew.LSET()
    ls.AddLayer(pcbnew.F_Cu)
    ls.AddLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    z.SetZoneName("SCREW")
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowZoneFills(False)
    z.SetDoNotAllowFootprints(False)
    o = z.Outline()
    o.NewOutline()
    for k in range(24):
        o.Append(pcbnew.FromMM(x + r * math.cos(k * math.pi / 12)), pcbnew.FromMM(y + r * math.sin(k * math.pi / 12)))
    b.Add(z)


class Board:
    def __init__(self, name, force):
        self.name = name
        self.path = HW / name / f"{name}.kicad_pcb"
        old = self.path.read_text() if self.path.exists() else ""
        if ("(segment" in old or "(via" in old or "(zone" in old) and not force:
            sys.exit(f"{self.path.name} has tracks or zones; --force would discard the routing")
        # always a fresh board (2 layers, 1.6 mm: KiCad's defaults); emptying a loaded one upsets the Python bindings
        self.b = pcbnew.CreateEmptyBoard()
        self.comps = read_netlist(self.path.with_suffix(".kicad_sch"))
        self.nets, self.placed, self.extra = {}, {}, 0

    def net(self, name):
        if name not in self.nets:
            ni = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(ni)
            self.nets[name] = ni
        return self.nets[name]

    def _put(self, fp, x, y, angle, back):
        self.b.Add(fp)
        fp.SetPosition(vec(x, y))
        if back:
            fp.Flip(vec(x, y), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(angle)

    def place(self, ref, x, y, angle=0.0, back=False):
        """Schematic part `ref` at x, y; angle in KiCad's sense (counter-clockwise seen from above)."""
        c = self.comps[ref]
        if ref in self.placed:
            sys.exit(f"{ref} placed twice")
        fp = load_fp(c["fp"])
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH(c["uuid"] if c["uuid"].startswith("/") else "/" + c["uuid"]))
        for fname, text in c["fields"].items():                # symbol fields, hidden (schematic parity, BOM)
            fp.SetField(fname, text)
            fp.GetField(fname).SetVisible(False)
        bom = pcbnew.FP_EXCLUDE_FROM_BOM                         # the symbol decides, not the library footprint
        if c["dnp"]:
            fp.SetDNP(True)
        fp.SetAttributes(fp.GetAttributes() | bom if c["no_bom"] else fp.GetAttributes() & ~bom)
        if ref.startswith(("LED", "CL", "D")) and c["key"] or ref.startswith("CL"):
            fp.Reference().SetVisible(False)                   # under-key parts: no room for silk; the fab layer names them
        for pad in fp.Pads():
            n = c["nets"].get(pad.GetNumber())
            if n:
                pad.SetNet(self.net(n))
        self._put(fp, x, y, angle, back)
        self.placed[ref] = fp
        return fp

    def mech(self, fpid, prefix, x, y, angle=0.0):
        """Board-only footprint (holes): not in the schematic."""
        fp = load_fp(fpid)
        self.extra += 1
        fp.SetReference(f"{prefix}{self.extra}")
        fp.Reference().SetVisible(False)
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        self._put(fp, x, y, angle, False)
        if "MountingHole" in fpid[1]:
            screw_seat(self.b, x, y)
        return fp

    def pad_xy(self, ref, pad):
        p = self.placed[ref].FindPadByNumber(pad).GetPosition()
        return pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)

    def find(self, prefix, *nets):
        """Unplaced parts with this reference prefix whose pins sit on exactly these nets (netlist names end with them)."""
        out = []
        for ref, c in self.comps.items():
            if ref in self.placed or ref.rstrip("0123456789") != prefix:
                continue
            have = sorted(n.lstrip("/") for n in c["nets"].values())
            if have == sorted(nets):
                out.append(ref)
        return sorted(out, key=lambda r: int(r[len(prefix):]))

    def by_key(self, prefix, key):
        got = [r for r, c in self.comps.items() if c["key"] == key and r.rstrip("0123456789") == prefix]
        if len(got) != 1:
            sys.exit(f"{prefix} for key {key}: {got}")
        return got[0]

    def line(self, p, q, layer=pcbnew.Edge_Cuts, width=0.1):
        s = pcbnew.PCB_SHAPE(self.b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(*p)); s.SetEnd(vec(*q))
        s.SetLayer(layer); s.SetWidth(mm(width))
        self.b.Add(s)

    def arc(self, p, m, q):
        s = pcbnew.PCB_SHAPE(self.b)
        s.SetShape(pcbnew.SHAPE_T_ARC)
        s.SetArcGeometry(vec(*p), vec(*m), vec(*q))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
        self.b.Add(s)


# ---- geometry -----------------------------------------------------------------------------------
def cap_corners(k):
    w, h = k["w"] * PITCH - CAP_GAP, k["h"] * PITCH - CAP_GAP
    return [(k["x"] + ox, k["y"] + oy) for ox, oy in (rot(sx * w / 2, sy * h / 2, k["rot"])
                                                        for sx in (-1, 1) for sy in (-1, 1))]


def hull(points):
    pts = sorted(set(points))
    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    return half(pts) + half(reversed(pts))


def support(points, n, margin):
    """Line n.p = d just outside all points, moved out by margin."""
    return n, max(p[0] * n[0] + p[1] * n[1] for p in points) + margin


def meet(l1, l2):
    (a, b), e = l1
    (c, d), f = l2
    det = a * d - b * c
    return (e * d - b * f) / det, (a * f - e * c) / det


def inner_normal(pts, inner_sign):
    """Outward normal of the longest convex-hull edge that faces the split."""
    h = hull(pts)
    best = None
    for i, p in enumerate(h):
        q = h[(i + 1) % len(h)]
        ln = math.hypot(q[0] - p[0], q[1] - p[1])
        n = ((q[1] - p[1]) / ln, -(q[0] - p[0]) / ln)
        if sum(n[0] * c[0] + n[1] * c[1] for c in pts) / len(pts) > n[0] * p[0] + n[1] * p[1]:
            n = (-n[0], -n[1])
        if n[0] * inner_sign > 0.8 and (best is None or ln > best[0]):
            best = (ln, n)
    return best[1]


def outline(keys, inner_sign, inner_n=None):
    """Four straight edges. inner_sign = +1 if the split (inner) edge is on the +x side (left), -1 on `right`.
    inner_n: direction of the inner edge's normal if it is not taken from this module's own keys."""
    pts = [p for k in keys for p in cap_corners(k)]
    frow = sorted((k for k in keys if k["prow"] == 0), key=lambda k: k["x"])
    brow = [k for k in keys if k["prow"] == max(q["prow"] for q in keys)]
    phi = math.degrees(math.atan2(frow[-1]["y"] - frow[0]["y"], frow[-1]["x"] - frow[0]["x"]))
    front_rot = sum(k["rot"] for k in brow) / len(brow)
    inner_n = inner_n or inner_normal(pts, inner_sign)
    rear = support(pts, rot(0, -1, phi), 0.0)                 # the F-row cap line; the board edge is REAR behind it
    lines = {"outer": support(pts, (-inner_sign, 0), MARGIN_SIDE), "rear": (rear[0], rear[1] + REAR),
             "inner": support(pts, inner_n, MARGIN_SIDE), "front": support(pts, rot(0, 1, front_rot), MARGIN_FRONT)}
    order = ["outer", "rear", "inner", "front"]
    corners = [meet(lines[order[i - 1]], lines[order[i]]) for i in range(4)]   # outer/front... each: previous x this
    origin = meet(lines["outer"], rear)                        # strip frame origin: cap line at the outer board edge
    return lines, corners, origin, phi, front_rot


def draw_outline(bd, corners):
    n = len(corners)
    cut = []
    for i, p in enumerate(corners):
        a, c = corners[i - 1], corners[(i + 1) % n]
        d1 = (a[0] - p[0], a[1] - p[1]); d2 = (c[0] - p[0], c[1] - p[1])
        l1, l2 = math.hypot(*d1), math.hypot(*d2)
        d1 = (d1[0] / l1, d1[1] / l1); d2 = (d2[0] / l2, d2[1] / l2)
        half = math.acos(max(-1, min(1, d1[0] * d2[0] + d1[1] * d2[1]))) / 2
        t = FILLET / math.tan(half)
        bis = (d1[0] + d2[0], d1[1] + d2[1]); bl = math.hypot(*bis)
        m = FILLET / math.sin(half) - FILLET
        cut.append(((p[0] + d1[0] * t, p[1] + d1[1] * t), (p[0] + bis[0] / bl * m, p[1] + bis[1] / bl * m),
                    (p[0] + d2[0] * t, p[1] + d2[1] * t)))
    for i, (p, m, q) in enumerate(cut):
        bd.arc(p, m, q)
        bd.line(q, cut[(i + 1) % n][0])


def inside(lines, p, margin):
    return all(n[0] * p[0] + n[1] * p[1] <= d - margin for n, d in lines.values())


# ---- placement ----------------------------------------------------------------------------------
def place_keys(bd, keys):
    errors = []
    leds = sorted((k for k in keys if k.get("led") is not None and k["kind"] == "switch"), key=lambda k: k["led"])
    for k in keys:
        if k["kind"] != "switch":
            continue
        x, y, r = k["x"], k["y"], k["rot"]
        at = lambda off: (x + rot(*off, r)[0], y + rot(*off, r)[1])
        north = lambda p: rot(p[0] - x, p[1] - y, -r)          # board point back into the key frame
        bd.place(bd.by_key("SW", k["id"]), x, y, -r)
        if k["stab"]:
            bd.mech(STAB_FP, "ST", x, y, -r + (90 if k["h"] > k["w"] else 0))
        d = bd.by_key("D", k["id"])
        bd.place(d, *at(DIODE_AT), -r + 90, back=True)
        if north(bd.pad_xy(d, "2"))[1] > north(bd.pad_xy(d, "1"))[1]:      # anode (pad 2) must be the north pad
            bd.placed[d].SetOrientationDegrees(-r + 270)
        if not north(bd.pad_xy(d, "2"))[1] < north(bd.pad_xy(d, "1"))[1]:
            errors.append(f"{d}: anode is not north")
    for i, k in enumerate(leds):
        x, y, r = k["x"], k["y"], k["rot"]
        at = lambda off: (x + rot(*off, r)[0], y + rot(*off, r)[1])
        led = bd.by_key("LED", k["id"])
        fp = bd.place(led, *at(LED_AT), -r, back=True)
        # DIN (2) is on the west side: every row runs west to east (tools/route_keys.py)
        if rot(bd.pad_xy(led, "2")[0] - x, bd.pad_xy(led, "2")[1] - y, -r)[0] > 0:
            fp.SetOrientationDegrees(-r + 180)
        cap = "CL" + led[3:]
        bd.place(cap, *at(CAP_AT), -r + 90, back=True)
        # self-check: LED centre where the test cell has the window
        cx, cy = pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)
        if math.hypot(cx - at(LED_AT)[0], cy - at(LED_AT)[1]) > 0.001 or not fp.IsFlipped():
            errors.append(f"{led}: not at the window on the back")
    last = leds[-1]
    tp = bd.find("TP", "LED_DOUT")
    if tp:
        bd.place(tp[0], last["x"] + rot(*TP_AT, last["rot"])[0], last["y"] + rot(*TP_AT, last["rot"])[1], 0, back=True)
    return errors


def strip_frame(lines, origin, phi, inner_sign):
    """The rear strip's frame and the bay centre (also used by tools/pcb_plate.py): at(s, t) with s along the rear
    edge from the outer board edge towards the split and t rearwards from the F-row cap line; the bay sits as far
    towards the split as the 30 mm wide port board fits."""
    def at(s, t):
        dx, dy = rot(inner_sign * s, -t, phi)
        return origin[0] + dx, origin[1] + dy
    half = BAY["width"] / 2
    sb = 400.0
    while not all(inside(lines, at(sb + e * half, t), 1.5) for e in (-1, 1) for t in (1.0, REAR - 2.0)):
        sb -= 0.5
        if sb < half:
            sys.exit("the port bay does not fit in the rear strip")
    return at, sb


def place_port(bd, at, sb, A, inner_sign):
    """The USB-C port's parts, on the back (PORT); nothing on a board whose schematic has no receptacle."""
    j = next((r for r, c in bd.comps.items() if c["value"].startswith("USB-C 24P")), None)
    if j is None:
        return []
    P = lambda x, t: at(sb + inner_sign * (x + REC_A), t)
    bd.place(j, *P(0.0, REC_T), A, back=True)
    for prefix, nets, x, t, ang in PORT:
        x, t, ang = PORT_MOVED.get(bd.name, {}).get((prefix, nets), (x, t, ang))
        got = [r for r in bd.comps if r not in bd.placed and r.rstrip("0123456789") == prefix
               and sorted(n.lstrip("/") for n in bd.comps[r]["nets"].values() if not n.startswith("unconnected")) == sorted(nets)]
        if prefix == "C" and nets == ("+3V3", "GND") or prefix == "C" and nets == ("+5V", "GND"):
            got = [r for r in got if bd.comps[r]["value"] == "1u"]             # not the expander's 100 n, the rail's 10 u
        if len(got) != 1:
            sys.exit(f"port part {prefix} on {nets}: {got}")
        bd.place(got[0], *P(x, t), A + ang, back=True)
    for prefix, nets, value, x, t, ang in RAIL.get(bd.name, []):
        got = [r for r in bd.find(prefix, *nets) if value in (None, bd.comps[r]["value"])]
        if len(got) != 1:
            sys.exit(f"rail part {prefix} on {nets}: {got}")
        bd.place(got[0], *P(x, t), A + ang, back=True)
    a1, want = bd.pad_xy(j, "A1"), P(-2.75, REC_T - 4.92)
    z = pcbnew.ZONE(bd.b)                                       # rule area PORT forbids nothing: the board's rules allow 0.15 mm in it
    z.SetIsRuleArea(True)
    z.SetLayerSet(pcbnew.LSET.AllCuMask())
    z.SetZoneName("PORT")
    for f in (z.SetDoNotAllowTracks, z.SetDoNotAllowVias, z.SetDoNotAllowPads, z.SetDoNotAllowZoneFills, z.SetDoNotAllowFootprints):
        f(False)
    z.Outline().NewOutline()
    for x, t in ((-6.9, 9.4), (11.0, 9.4), (11.0, REAR - 0.5), (-6.9, REAR - 0.5)):
        z.Outline().Append(vec(*P(x, t)))
    bd.b.Add(z)
    return [] if math.dist(a1, want) < 0.01 else [f"{j}: A1 at {a1}, want {want}"]


def place_dial(bd, keys):
    """The dial of `right` (DIAL above); nothing on a board without one. Returns errors."""
    k = next((k for k in keys if k["kind"] == "encoder"), None)
    if k is None:
        return []
    at = lambda x, y: (k["x"] + rot(x, y, k["rot"])[0], k["y"] + rot(x, y, k["rot"])[1])
    enc = bd.by_key("SW", k["id"])
    bd.place(enc, *at(0, 0), 180 - k["rot"])
    for prefix, nets, x, y, ang in DIAL:
        got = [r for r in bd.comps if r not in bd.placed and r.rstrip("0123456789") == prefix
               and sorted(n.lstrip("/") for n in bd.comps[r]["nets"].values() if not n.startswith("unconnected")) == sorted(nets)]
        if len(got) != 1:
            sys.exit(f"dial part {prefix} on {nets}: {got}")
        bd.place(got[0], *at(x, y), ang - k["rot"], back=True)
    x, y, ang = DIAL_DIODE
    bd.place(bd.by_key("D", k["id"]), *at(x, y), ang - k["rot"], back=True)
    want = {(enc, "A"): (2.5, -7.5), (enc, "S2"): (-2.5, 7.0), (bd.by_key("D", k["id"]), "1"): (-1.65, 3.2)}
    return [f"dial: {r}.{p} at {bd.pad_xy(r, p)}, want {at(*xy)}" for (r, p), xy in want.items() if math.dist(bd.pad_xy(r, p), at(*xy)) > 0.02]


def place_strip(bd, lines, origin, phi, inner_sign, keys):
    """Rear strip. Local frame: s along the rear edge from the outer board edge towards the split, t rearwards."""
    at, sb = strip_frame(lines, origin, phi, inner_sign)
    A = -phi                                                    # KiCad angle of the strip's s axis
    half = BAY["width"] / 2
    hx, ht = BAY["header"]
    j1 = bd.find("J", *(["+5V", "+5V", "GND", "GND", "LED_DIN", "+3V3", "SPARE", "INT", "CS", "MISO", "MOSI", "SCK"]))[0]
    # 2x6 header, long axis along s, on the FRONT side (pins up); centred on the bay centre line
    fp = bd.place(j1, *at(sb + hx, ht), A + 90)
    c = fp.GetBoundingBox(False).Centre()
    want = at(sb + hx, ht)
    fp.Move(vec(want[0] - pcbnew.ToMM(c.x), want[1] - pcbnew.ToMM(c.y)))
    for a, t in BAY["screws"]:                                  # one port board for all modules: the bay itself is
        bd.mech(HOLE_FP, "H", *at(sb + inner_sign * a, t))      # never mirrored, only its place in the strip is
    for e in place_port(bd, at, sb, A, inner_sign):
        sys.exit(e)
    # expander(s), outwards of the bay, long axis along s. Where the rows start at the bay end (`right`: the LED supply
    # enters the field at the split edge) the rail switch sits between the bay and the first chip, so +5V does not
    # cross the strip and come back
    at_bay = inner_sign < 0
    s = sb - (46.0 if at_bay else 33.0)
    chips = sorted(r for r in bd.comps if r.startswith("U") and "MCP23S17" in bd.comps[r]["value"])
    first_chip = s
    for u in chips:
        bd.place(u, *at(s, CHIP_T), A + 90, back=True)
        n_reset = f"RESET_{u}"
        col = s - 13.5
        for ref, t in ((bd.find("R", "+3V3", n_reset)[0], 8.0), (bd.find("C", "GND", n_reset)[0], 11.0)):
            bd.place(ref, *at(col, t), A, back=True)
        # decoupling 100 n in front of the chip's VDD / VSS pins (9, 10; front pin row), pad on pin, 1.5 mm of track
        # (PCB review: it sat 13 mm away at s - 13.5); tools/route_keys.py decouple() draws the two links
        cap = next(c for c in bd.find("C", "+3V3", "GND") if c not in bd.placed)
        (x9, y9), (x10, y10) = bd.pad_xy(u, "9"), bd.pad_xy(u, "10")
        dx, dy = rot(0, DECOUPLE_T, phi)
        fp = bd.place(cap, (x9 + x10) / 2 + dx, (y9 + y10) / 2 + dy, A, back=True)
        if math.dist(bd.pad_xy(cap, "1"), (x9, y9)) > math.dist(bd.pad_xy(cap, "2"), (x9, y9)):
            fp.SetOrientationDegrees(A + 180)
        last_chip = s
        s -= 36.0
    # column (and dial) pull-ups in a row behind the first chip(s)
    pull = sorted((r for r, c in bd.comps.items() if r not in bd.placed and r.startswith("R") and c["value"] == "10k"
                   and "+3V3" in [n.lstrip("/") for n in c["nets"].values()]), key=lambda r: int(r[1:]))
    for i, r in enumerate(pull):
        # `right` (13 in a row): signal pads towards the chip, +3V3 pads at the rear, so the +3V3 link along the row
        # does not wall the signal pads in (the strip router left 7 of them open the other way round); the first eight
        # centred on the chip's rear pin row they go to (tools/route_keys.py draws that fan and the +3V3 link)
        # `numpad` (2026-12-17): signal pads towards the chip too, in the order of the expander's pins, so the fan is short and crosses
        # nothing; 1.2 mm further forward, clear of the spare header's pins behind them
        if bd.name == "numpad":
            bd.place(r, *at(first_chip - 4.65 + i * 2.6, 18.3), A + 270, back=True)
        else:
            bd.place(r, *at(first_chip + (5.3 if at_bay else 8.0) - i * 2.6, 19.5), A + (270 if at_bay else 90), back=True)
    # LED rail switch and its parts: outwards of the last chip, or beside the bay (above)
    s = sb - 26.0 if at_bay else last_chip - 22.0
    if bd.name not in RAIL:                                     # (RAIL: place_port has put them between the header and the split)
        bd.place(next(r for r in bd.comps if "TPS22918" in bd.comps[r]["value"]), *at(s, 8.0), A, back=True)
        bd.place(bd.find("C", "+5V_LED", "GND")[-1] if len(bd.find("C", "+5V_LED", "GND")) > 1 else bd.find("C", "+5V_LED", "GND")[0],
                 *at(s, 14.0), A, back=True)
    rest = [r for r in ("C", "R") for r in bd.find(r, "+5V", "GND") + bd.find(r, "+5V_LED", "GND") + bd.find(r, "GND", "LED_CT")
            + bd.find(r, "GND", "LED_EN")]
    for i, r in enumerate(rest):
        bd.place(r, *at(s - 7.0, 5.0 + 3.0 * i), A, back=True)
    # spare-pin header on the front side, long axis along s: outwards of the rail switch, its near pin 14.92 mm
    # from it (outwards of the last chip where the switch is beside the bay); where the strip is too short for that (numpad), along the rear edge outwards of the pull-ups
    j2 = next(r for r, c in bd.comps.items() if r.startswith("J") and c["value"] == "SPARE")
    span = (len(bd.comps[j2]["nets"]) - 1) * 2.54
    want, narrow = ((last_chip - 2.6 if at_bay else s) - 14.92 - span / 2, 10.0), False
    if not inside(lines, at(want[0] - span / 2, want[1]), 3.0):
        want, narrow = (12.5 + span / 2, 21.5), True
    fp = bd.place(j2, *at(*want), A + (270 if narrow else 90))   # numpad (2026-12-17): pin 1 (SPARE, then 3.3 V) at the bay's end
    c = fp.GetBoundingBox(False).Centre()
    w = at(*want)
    fp.Move(vec(w[0] - pcbnew.ToMM(c.x), w[1] - pcbnew.ToMM(c.y)))
    # 220 R in front of the first LED: in the strip behind that key
    first = min((k for k in keys if k.get("led") is not None), key=lambda k: k["led"])
    r220 = bd.find("R", "LED_D0", "LED_DIN")
    fx, fy = first["x"] - origin[0], first["y"] - origin[1]
    s_first = inner_sign * rot(fx, fy, -phi)[0]
    if abs(s_first - sb) < half + 2.0:                          # the first LED is behind the bay (right): beside the header
        s_first = sb - half - 2.0
    if r220:                                                    # (RAIL: already placed)
        bd.place(r220[0], *at(s_first, 4.0), A, back=True)
    # provisional M2 holes in the strip: outer end, beside the bay, and one between them where there is room
    # numpad (user, 2026-11-23): its outer-end hole is 2.0 mm further back (4.0 mm from the rear edge), out of the +5V_LED
    # lane's way (the lane at t 16.9 lay 1.60 mm from its centre; a rear lane is blocked by the spare header's pins)
    for sh in (7.0, sb - 19.5) + (() if narrow else ((7.0 + sb - 19.5) / 2,)):
        bd.mech(HOLE_FP, "H", *at(sh, 21.0 if bd.name == "numpad" and sh == 7.0 else 19.0))
    return sb


def front_holes(bd, lines, corners, front_rot, inner_sign, keys):
    """Two provisional M2 holes in the front margin, 3 mm from the front edge, 12 mm in from the side edges
    (the nearest spot to that which is clear of a stabiliser's holes)."""
    n, d = lines["front"]
    u = rot(1, 0, front_rot)
    stabs = [k for k in keys if k["kind"] == "switch" and k["stab"]]
    def clear(x, y):
        for k in stabs:
            kx, ky = rot(x - k["x"], y - k["y"], -k["rot"] - (90 if k["h"] > k["w"] else 0))
            if abs(kx) < 16.5 and abs(ky) < 14.0:
                return False
        return True
    for corner, sgn in ((corners[0], inner_sign), (corners[3], -inner_sign)):   # front-outer, inner-front
        for dist in sorted((6.0 + 0.5 * i for i in range(60)), key=lambda v: abs(v - 12.0)):
            x, y = corner[0] + u[0] * dist * sgn - n[0] * 3.0, corner[1] + u[1] * dist * sgn - n[1] * 3.0
            if clear(x, y):
                break
        bd.mech(HOLE_FP, "H", x, y)


DRU = """(version 1)
# Written by tools/pcb_keys.py. Two places where the footprint itself is closer than the board-wide rule:
# the reverse-mount LED's pads sit 0.25 mm from its own window, and the MX socket's hole is 0.44 mm from the
# switch's locating-peg hole (fixed by the switch; every hotswap board has it).
(rule "LED window to its own pads"
  (condition "A.Type == 'Pad' && A.memberOfFootprint('LED*')")
  (constraint edge_clearance (min 0.2mm)))
(rule "MX switch holes"
  (condition "A.memberOfFootprint('SW*') && B.memberOfFootprint('SW*')")
  (constraint hole_to_hole (min 0.4mm)))
"""


DRU_PORT = """# The USB-C port on the key board: the receptacle's own land pattern (0.16 mm between its through-pins, 0.125 mm annular
# ring, 0.40 mm hole to hole; as on the former port-module) and 0.15 mm (D6, JLCPCB) in place of the net classes' 0.2 in rule area PORT.
(rule "port wiring"
  (condition "A.intersectsArea('PORT') && B.intersectsArea('PORT')")
  (constraint clearance (min 0.15mm)))
(rule "module port receptacle pins"
  (condition "A.memberOfFootprint('J4')")
  (constraint annular_width (min 0.1mm))
  (constraint hole_to_hole (min 0.2mm))
  (constraint edge_clearance (min 0.2mm)))
(rule "connector silk may reach the board edge"
  (condition "A.Type == 'Graphic' && A.memberOfFootprint('J4') && B.Layer == 'Edge.Cuts'")
  (constraint silk_clearance (min -1mm)))
"""


def as_kicad(classes):
    """Net classes as KiCad itself saves them (Default first, the rest by name; keys in alphabetical order, with its empty
    "tuning_profile"): written any other way, opening and saving a project in KiCad changes the .kicad_pro without
    changing a value (hub-conn, 2026-11-24)."""
    return [dict(sorted({"tuning_profile": "", **c}.items())) for c in sorted(classes, key=lambda c: (c["name"] != "Default", c["name"]))]


def write_rules(name, port=False):
    (HW / name / f"{name}.kicad_dru").write_text(DRU + (DRU_PORT if port else ""))
    p = HW / name / f"{name}.kicad_pro"
    pro = json.loads(p.read_text())
    pro.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rules", {}).update(RULES)
    pro.setdefault("net_settings", {})["classes"] = as_kicad([DEFAULT_CLASS, POWER_CLASS, GND_CLASS])
    pro["net_settings"]["netclass_patterns"] = [{"netclass": c, "pattern": n} for n, c in CLASS_OF.items()]
    p.write_text(json.dumps(pro, indent=2) + "\n")


def frame(name):
    """Keys, inner_sign and the outline data of a module (also used by tools/route_keys.py)."""
    mods = json.loads((ROOT / "layout" / "keys.json").read_text())["modules"]
    keys = mods[name]["keys"]
    inner_sign = -1 if name == "right" else 1
    sw = lambda ks: [k for k in ks if k["kind"] == "switch"]
    inner_n = None
    if name == "right":       # user, 2026-11-13: the split edge of `right` mirrors left's angle (its own keys would give 13 deg)
        ln = inner_normal([p for k in sw(mods["left"]["keys"]) for p in cap_corners(k)], 1)
        inner_n = (-ln[0], ln[1])
    return keys, inner_sign, outline(sw(keys), inner_sign, inner_n)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    name = args[0]
    keys, inner_sign, (lines, corners, origin, phi, front_rot) = frame(name)
    bd = Board(name, "--force" in sys.argv)
    # corners come as front x outer, outer x rear, rear x inner, inner x front
    draw_outline(bd, corners)
    errors = place_keys(bd, keys) + place_dial(bd, keys)
    sb = place_strip(bd, lines, origin, phi, inner_sign, keys)
    front_holes(bd, lines, corners, front_rot, inner_sign, keys)
    missing = sorted(set(bd.comps) - set(bd.placed))
    if missing:
        errors.append(f"not placed: {missing}")
    for ref, fp in bd.placed.items():
        p = fp.GetPosition()
        if not inside(lines, (pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)), 1.0):
            errors.append(f"{ref} is outside the outline")
    pcbnew.SaveBoard(str(bd.path), bd.b)
    write_rules(name, any(c["value"].startswith("USB-C 24P") for c in bd.comps.values()))
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    print(f"{name}: {len(bd.placed)} schematic parts + {bd.extra} board-only (stabilisers, holes); "
          f"outline {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} mm bounding box, "
          f"rear strip at {phi:.2f} deg, front edge at {front_rot:.2f} deg, bay centre {sb:.1f} mm from the outer edge")
    print("corners:", ", ".join(f"({x:.2f}, {y:.2f})" for x, y in corners))
    for e in errors:
        print("ERROR", e)
    # leave without interpreter shutdown: pcbnew's objects crash Python's final garbage collection (segfault, macOS crash dialog)
    sys.stdout.flush()
    os._exit(1 if errors else 0)


if __name__ == "__main__":
    main()
