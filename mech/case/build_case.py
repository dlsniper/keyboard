"""Key-module shell (M3 step 1): tray, port-bay cover, spacers and fit-print pieces for one key module.

Run (from the repo root; numpad is the default, CASE_MODULE=left|right|numpad picks another):
  /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd mech/case/build_case.py
Input: build/case/<name>.json, written by tools/case_dump.py (KiCad's Python) from layout/keys.json, the routed key
board and the plate. Re-run case_dump.py after a key board is placed again.
Output: build/case/<name>/ (report.txt, <name>-case.FCStd, STEP of the assembly, STL per printed part and fit piece).
In the FreeCAD GUI (MCP: execute_python_file) the same code fills the document "case_<name>" with coloured parts.

Frame: X = KiCad x - centre, Y = -(KiCad y - centre) (rear = +Y for an unrotated module), Z = 0 on the desk side of
the tray (feet not counted). The bay parts are built in the bay frame (a along the rear edge, t rearwards from the
F-row cap line; tools/pcb_keys.py BAY) and placed with it, so a rotated rear strip (left, right) needs no change.

Stack, from the desk up: floor, cavity for the back-side parts, key board on bosses (heat-set M2 inserts) and
posts, printed spacers, plate; tray wall to just above the plate. Port bay: the port board stands PORT_GAP above
the key board on its 2x6 header, on two printed sleeves; one long M2 screw at each bay hole goes through cover
pillar, port board, sleeve and key board into the tray's insert. The cover carries the cable opening and prints
upside down without supports.

Port merged into the key board (MERGED; left since PCB session 2 of the cost study, right since session 3, both
2026-12-16; numpad follows): the USB-C receptacle (Shou Han TYPE-C 24P QCHT) hangs under the key board, mouth to the
rear, REC_OUT past the board's rear edge. Wired: a CLOSED window in the tray's rear wall (WIN_H high on the
receptacle's axis, WIN_IN to the split side, WIN_IN + WIN_ANGLED to the outer side, so a side-angled plug's head
fits) and a GROOVE in the wall's inside face from there to the wall top, so the board drops in past the wall with the
mouth standing out. The bay header stays fitted and the cover stays as tall as before, its cable opening closed; the
sleeves are PORT_T longer (they stand where the port board stood), so the cover, its pillars and the M2 x 22 screws
do not change. Pod: the receptacle is dead behind the battery rail: the groove only, no window. Posts and the bosses
from below keep clear of the receptacle's body (REC_KEEP) and, through the dump, of every back-side pad. The bay is
never mirrored, only its place: on right (inner_sign -1) the split side is at -a, so the window's long reach and the
angled head go to +a.
"""
import json
import math
import os

import FreeCAD as App
import Part
import MeshPart

V = App.Vector
ROOT = os.getcwd()
NAME = os.environ.get("CASE_MODULE", "numpad")
VARIANT = os.environ.get("CASE_VARIANT", "wired")      # "pod" = the wireless variant (spec 2b): output in build/case/<name>-pod/

# ---------------- parameters (mm) ----------------
FLOOR = 2.4            # tray floor
CAVITY = 4.0           # under the key board: SOIC-28W 2.65, 1210 capacitor 2.5, hotswap socket 1.85, header tails 1.4
PCB_T = 1.6
PLATE_T = 1.6
WALL = 2.4
CLEAR = 0.3            # board and plate to the wall, all round
LIP = 1.0              # wall top above the plate top (hides the FR4 edge; caps stay 5 mm above it)
BOSS_D = 6.4           # Ruthex RX-M2x4 insert: 3.2 mm hole, 1.6 mm of ASA round it
INSERT_D = 3.2
INSERT_DEPTH = 5.2     # from the boss top (insert 4.0 + screw run-out)
POST_D = 4.0           # support posts under the key field
POST_GAP = 0.2         # posts end this far under the board (the bosses carry it)
POST_CLEAR = 0.7       # post to any pad
SPACER_D = 5.0         # printed sleeve between board and plate
SCREW_D = 2.3
FOOT_D = 8.4           # 3M Bumpon SJ5302 (7.9 x 2.2 mm) recess
FOOT_DEPTH = 0.4
FOOT_INSET = 10.0
PORT_GAP = 11.04       # key board top to port board underside: 2.54 mm header body + 8.5 mm socket (check on parts)
PORT_T = 1.6
REC_A = -1.25          # receptacle centre line in the bay (tools/pcb_port.py REC_A)
REC_W, REC_H, REC_L = 8.94, 3.26, 7.3      # USB-C receptacle shell on the port board (check on the Amphenol part)
COVER_TOP = 1.6
COVER_AIR = 0.6        # above the receptacle
SKIRT_A = (-17.3, -15.3)   # cover side wall in the bay frame: overlaps the plate's notch edge (a = -16.5)
SKIRT_T = (0.45, 1.25)     # cover front wall: between the F-row caps (t = 0) and the port board (t = 1.5)
SKIRT_GAP = 0.3        # skirts end this far above the plate
PLUG_W, PLUG_H = 13.5, 7.5     # cable opening: lets a 12.35 x 6.5 mm USB-C overmould in
PILLAR_D0, PILLAR_D1 = 4.6, 6.4    # cover pillar on the port board / under the cover top
HEAD_D, HEAD_H = 4.2, 2.2      # M2 socket head recess
# ---- port merged into the key board (user, 2026-12-16, PCB sessions 2 and 3): per module; numpad keeps the port board
MERGED = {"left", "right"}
REC_OUT, REC_PEG = 0.53, 8.15  # receptacle under the key board: mouth past the board's rear edge; pegs to mouth (Shou Han TYPE-C 24P QCHT)
WIN_H, WIN_IN, WIN_ANGLED, WIN_R = 7.5, 6.75, 12.0, 1.2   # rear-wall window: height on the axis; reach from the centre line to the split
                               # side; extra reach to the outer side for a side-angled plug's head; corner radius (2.0 would touch
                               # the head's box corners: 0.25 mm of air above and below it)
GROOVE_W, MOUTH_AIR, WALL_MIN = 9.6, 0.3, 1.2   # groove in the wall's inside face: width; air in front of the mouth; least wall behind it
PLUG = (12.35, 6.5, 20.0)      # straight plug's overmould (USB Type-C at most), length modelled for the checks
HEAD = (7.0, 6.2, 18.0, 12.0)  # side-angled plug's head as a box: height on the axis, reach to the split / outer side, length from the mouth
HDR_BODY, HDR_PIN = 2.54, 8.54  # bay header on a merged board: plastic body, pin tops above the board top
TILT = (4.0, 7.0)      # negative tilt: screwed-on front foot bars, swappable (user, 2026-11-14); flat = no bar
BUMP_H = 2.2           # Bumpon height: the bar's underside is the desk plane less its own Bumpons
BAR_DEPTH = 18.0
BAR_UNDER = 3.0        # ASA under the bar screw's head (M2 x 6 into an insert set from below)
BAR_ALT = 20.0         # second hole pair in the tilt bars, this far inward of the first: the tent base has its inserts there (pose_case.py)
FOOT_INSERT = 4.6      # insert hole from the tray's underside, in a boss that ends POST_GAP under the board
# ---- wireless variant (CASE_VARIANT=pod; user decisions 2026-11-14, spec 2b "Shell")
RAIL_SIDE, RAIL_REAR, RAIL_H = 19.0, 27.0, 19.0    # battery rail: outer side leg, rear leg, top (one piece with the tray)
RAIL_WALL, RAIL_FLOOR = 2.0, 2.0
AA_D, AA_LMAX, AA_LMIN = 14.5, 50.5, 49.2
POCKET_W = 15.0
RAIL_OUT, COL_FWD = 3.0, 0.3   # numpad only (user, 2026-11-23, antenna rule 20 mm to the steel cells): rear leg's west end out past the tray;
                               # side column forward (its front wall is 1.7 mm there, not 2.0)
PLATE = (11.2, 12.0, 0.51)     # Keystone 5201 (coil spring, 10.5 mm high) / 5223 (button, dome 1.4): build/ds/contacts/
SLOT, RIB, WINDOW, BACK = 0.6, 0.7, 7.0, 1.0       # plate slot, retaining rib in front of it, opening for the spring, wall behind
SPRING_COL, SPRING_ONE, DOME = 3.75, 4.5, 1.4      # spring height with cells of full length: column (a spring at each end), rear cell
PB = (48.0, 22.0)              # power board (tools/pcb_pod.py PW, NOTCH, NOTCH_W, POWER_HOLES): u from its west end, v from its rear edge
PB_OUT = [(0, 0), (48, 0), (48, 15.4), (32.5, 15.4), (32.5, 22), (4, 22), (4, 9), (0, 9)]
PB_HOLES = [(6.8, 19.3), (18.25, 20.2)]     # H2 1.75 mm west (2026-11-23, screw seat)
PB_POSTS = [(3.0, 4.0), (15.0, 3.0), (38.0, 3.4), (46.0, 3.4), (46.0, 12.5)]    # under the plugs and the east end, clear of through-hole tails
PB_Z = 6.0                     # board underside: 4 mm bosses on the rail floor take a whole M2 insert
PB_TALL = [("can", 12.75, 22.25, 0.9, 8.1, 5.8), ("lead", 35.8, 47.8, 0.1, 6.7, 8.5), ("pack", -0.5, 12.1, 0.5, 9.0, 7.0), ("conv", 21.0, 30.0, 11.0, 16.0, 2.1)]
SW_U, SW_SLOT = 28.5, (8.0, 3.4)   # slide switch centre on the board's rear edge, slot in the rear wall (check on the C&K part)
POD_T1 = 52.19                 # pod rear edge in the bay frame (tools/pcb_pod.py POD_REAR)
POD_USB_A, POD_MOD_A = -9.0, 7.0   # POD_USB_A: the service port's centre line until 2026-11-23; still places the tray's tooth
POD_ANT = (6.2, 5.36, 0.36)    # the module's antenna rule areas on the pod: half width about POD_MOD_A, from / to in front of the pod's rear edge (tools/antenna_clear.py compares with the board)
POD_USB_T = 42.9               # service port on the pod's WEST edge (user, 2026-11-23: Raytac's 3.8 mm band free over the whole width): centre along t, mouth at a = -15
POD_LEAD_T = (25.5, 37.5)      # the lead's connector J2 along t (moved 1.5 mm to the front for the port)
USB_SHELL = (8.94, 3.31, 0.0)  # GCT USB4105 (cost session D, drawing in build/ds/usbc-smd): width, top above the pod, shell beyond the pod's rear edge
USB_DEPTH, USB_MID = 7.35, 1.73   # its body depth; tongue centre above the pod (the mouth is 2.51 mm inside the cover's rear face)
USB_BOOT = (13.0, 7.0)         # opening in the cover for the plug's boot (USB Type-C: 12.35 x 6.5 mm at most)
DECK = 16.5                    # rail walls under the pod: 2.5 mm under its underside (set by the USB4085's tails; kept)
POD_TOOTH = (6.0, 2.5)         # support under the pod's rear edge: width along the rear wall, depth from its inner face (pod_case.py)
LID_Z, LID_T, LID_EDGE, GROOVE = 17.2, 1.6, 1.0, 0.7    # sliding lids: seat, body, edge flange in the groove, groove depth in the walls
HOOD_X0 = -22.9                # cover's west end over the rail in the bay frame: room for the lead's plug beside the pod
# ---- printed plate (cost session C, 2026-11-15; geometry from tools/pcb_plate.py "printed"): a skin with the test cell's
# cut-outs and ribs under it down to the key board; bosses at the plate screws stand on the board (no loose spacers).
# Same outline, top face and holes as the FR4 plate, so the tray takes either.
RIB_GAP = 0.2          # ribs end this far above the key board; the bosses carry
PRINT_BOSS = 6.0
PRINT_HOLE = 2.4       # M2 through a printed hole
ASA_E, FR4_E = 2.0, 22.0       # GPa, estimates (printed ASA in the layer plane; FR4)
FLAT = {}              # part name -> the shape as it lies on the printer bed, where that is not the assembly position
CAP_Z = (6.5, 17.5)    # keycap envelope above the plate top (for the picture and the clash checks only)

Z_BOARD = FLOOR + CAVITY
Z_BTOP = Z_BOARD + PCB_T
Z_PLATE = Z_BTOP + 5.0 - PLATE_T       # plate top 5.0 above the board top (Cherry MX)
Z_PTOP = Z_PLATE + PLATE_T
Z_WALL = Z_PTOP + LIP
Z_PORT = Z_BTOP + PORT_GAP
Z_PORT_TOP = Z_PORT + PORT_T
Z_COVER_IN = max(Z_PORT_TOP + REC_H + COVER_AIR, Z_PORT_TOP + REC_H / 2 + PLUG_H / 2)   # the plug's overmould is taller than the receptacle
Z_COVER = Z_COVER_IN + COVER_TOP


def log(s):
    App.Console.PrintMessage(s + "\n")


def offs(P, dist):
    """Quad P (front x outer, outer x rear, rear x inner, inner x front) with its edges (outer, rear, inner, front) moved out by dist."""
    cen = (P[0] + P[1] + P[2] + P[3]) * 0.25
    lines = []
    for i in range(4):
        a, b = P[i], P[(i + 1) % 4]
        u = b - a; u.normalize()
        n = V(u.y, -u.x, 0)
        if n.dot(a - cen) < 0:
            n = n * -1
        lines.append((a + n * dist[i], u))
    Q = []
    for i in range(4):
        (p, u), (q, w) = lines[i - 1], lines[i]
        Q.append(p + u * (((q.x - p.x) * w.y - (q.y - p.y) * w.x) / (u.x * w.y - u.y * w.x)))
    return Q


def build(name):
    d = json.load(open(os.path.join(ROOT, "build", "case", name + ".json")))
    xs = [c[0] for c in d["corners"]]; ys = [c[1] for c in d["corners"]]
    xc, yc = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    c = lambda p: V(p[0] - xc, -(p[1] - yc), 0)

    def poly(pts, z=0.0):
        vs = [V(p.x, p.y, z) for p in pts]
        return Part.Face(Part.makePolygon(vs + [vs[0]]))

    def prism(face, z0, z1):
        f = face.copy(); f.translate(V(0, 0, z0))
        return f.extrude(V(0, 0, z1 - z0))

    def cyl(p, dia, z0, z1):
        return Part.makeCylinder(dia / 2, z1 - z0, V(p.x, p.y, z0))

    # ---- outlines
    core = poly([c(p) for p in d["corners"]]).makeOffset2D(-d["fillet"], join=2)
    board_f = core.makeOffset2D(d["fillet"])
    cavity_f = core.makeOffset2D(d["fillet"] + CLEAR)
    outer_f = core.makeOffset2D(d["fillet"] + CLEAR + WALL)
    holes = [c(h) for h in d["holes"]]
    plate_holes = [c(h) for h in d["plate"]["holes"]]
    bay = d["bay"]
    b0 = c(bay["origin"])
    ua = V(bay["a"][0], -bay["a"][1], 0); ut = V(bay["t"][0], -bay["t"][1], 0)
    B = lambda a, t: b0 + ua * a + ut * t
    bay_screws = [B(*s) for s in ((-11.5, 20.0), (9.0, 20.0))]
    for s in bay_screws:
        assert min((s - h).Length for h in holes) < 0.02, "bay screw is not on a key board hole"
    FAR = 400.0
    P = [c(p) for p in d["corners"]]              # front x outer, outer x rear, rear x inner, inner x front
    side = 2 if name == "numpad" else 0           # the rail's side leg: on the numpad's bay side (its right), on left / right the outer side
    Tq = offs(P, [CLEAR + WALL] * 4)
    sg = d.get("inner_sign", 1)                   # the bay is at the inner end: +sg points to the split side
    merged = name in MERGED
    t_mouth = d["rear"] + REC_OUT
    z_rec = Z_BOARD - REC_H / 2                   # merged: receptacle axis (under the key board)
    rec_keep = [(REC_A - REC_W / 2, REC_A + REC_W / 2, t_mouth - REC_PEG, t_mouth)] if merged else []

    # ---- board, plate, port board, caps (reference solids)
    board = prism(board_f, Z_BOARD, Z_BTOP)
    for h in holes:
        board = board.cut(cyl(h, 2.2, Z_BOARD - 1, Z_BTOP + 1))
    plate = prism(poly([c(p) for p in d["plate"]["outline"]]), Z_PLATE, Z_PTOP)
    cuts = [prism(poly([c(p) for p in q]), Z_PLATE - 1, Z_PTOP + 1) for q in d["plate"]["cuts"]]
    cuts += [cyl(h, d["plate"]["hole_d"], Z_PLATE - 1, Z_PTOP + 1) for h in plate_holes + [c(h) for h in d["plate"].get("dial_holes", [])]]
    plate = plate.cut(Part.makeCompound(cuts))
    pa0, pa1, pt0, pt1 = bay["port"]
    port = prism(poly([B(pa0, pt0), B(pa1, pt0), B(pa1, pt1), B(pa0, pt1)]), Z_PORT, Z_PORT_TOP)
    rec = prism(poly([B(REC_A - REC_W / 2, pt1 - REC_L), B(REC_A + REC_W / 2, pt1 - REC_L), B(REC_A + REC_W / 2, pt1),
                      B(REC_A - REC_W / 2, pt1)]), Z_PORT_TOP, Z_PORT_TOP + REC_H)
    hdr = prism(poly([B(-7.7, 4.4), B(7.7, 4.4), B(7.7, 9.6), B(-7.7, 9.6)]), Z_BTOP, Z_PORT)
    port = Part.makeCompound([port, rec, hdr])
    bbox = lambda a0, a1, t0, t1, z0, z1: prism(poly([B(min(a0, a1), min(t0, t1)), B(max(a0, a1), min(t0, t1)),
                                                     B(max(a0, a1), max(t0, t1)), B(min(a0, a1), max(t0, t1))]), z0, z1)
    mref = {}
    if merged:                                    # receptacle under the key board; wired: the bay header alone and two plugs
        mref["usb"] = bbox(REC_A - REC_W / 2, REC_A + REC_W / 2, t_mouth - REC_PEG, t_mouth, Z_BOARD - REC_H, Z_BOARD)
        if VARIANT != "pod":
            port = Part.makeCompound([bbox(-7.7, 7.7, 4.4, 9.6, Z_BTOP, Z_BTOP + HDR_BODY),
                                      bbox(-6.67, 6.67, 5.41, 8.59, Z_BTOP + HDR_BODY, Z_BTOP + HDR_PIN)])
            mref["plug"] = bbox(REC_A - PLUG[0] / 2, REC_A + PLUG[0] / 2, t_mouth, t_mouth + PLUG[2], z_rec - PLUG[1] / 2, z_rec + PLUG[1] / 2)
            mref["plug-angled"] = bbox(REC_A + sg * HEAD[1], REC_A - sg * HEAD[2], t_mouth, t_mouth + HEAD[3], z_rec - HEAD[0] / 2, z_rec + HEAD[0] / 2)
    caps = []
    for k in d["keys"]:
        if k["kind"] != "switch":
            continue
        w, h = k["w"] * 19.05 - 1.05, k["h"] * 19.05 - 1.05
        box = Part.makeBox(w, h, CAP_Z[1] - CAP_Z[0], V(-w / 2, -h / 2, Z_PTOP + CAP_Z[0]))
        box.rotate(V(0, 0, 0), V(0, 0, 1), -k["rot"]); box.translate(c((k["x"], k["y"])))
        caps.append(box)
    caps = Part.makeCompound(caps)

    # ---- tray
    tray = prism(outer_f, 0, Z_WALL).cut(prism(cavity_f, FLOOR, Z_WALL + 1))
    inside = prism(outer_f, 0, Z_WALL)
    for h in holes:
        tray = tray.fuse(cyl(h, BOSS_D, FLOOR - 0.1, Z_BOARD).common(inside))
    # support posts at key cell corners, clear of every pad and of the bosses
    pads_b = [(c(p), p[3]) for f in d["footprints"] for p in f["pads"] if f["back"] or p[2] > 0]
    boxes = []
    for f in d["footprints"]:
        if f["back"] and f["pads"]:
            ps = [c(p) for p in f["pads"]]
            boxes.append((min(p.x for p in ps), max(p.x for p in ps), min(p.y for p in ps), max(p.y for p in ps)))
    cand = {}
    for k in d["keys"]:
        for sx in (-1, 1):
            for sy in (-1, 1):
                t = math.radians(-k["rot"])
                u, v = sx * k["w"] * 9.525, sy * k["h"] * 9.525
                p = c((k["x"], k["y"])) + V(u * math.cos(t) - v * math.sin(t), u * math.sin(t) + v * math.cos(t), 0)
                cand[(round(p.x), round(p.y))] = p
    def free(p, m):
        if not core.isInside(p, 0.01, True):
            return False
        if any((p - q).Length - s / 2 < m for q, s in pads_b) or any((p - h).Length < m + BOSS_D / 2 for h in holes):
            return False
        if any(a0 - m < aa(p) < a1 + m and t0 - m < tt(p) < t1 + m for a0, a1, t0, t1 in rec_keep):
            return False                          # merged: the receptacle's body (its pads come with the next dump)
        return not any(x0 - m < p.x < x1 + m and y0 - m < p.y < y1 + m for x0, x1, y0, y1 in boxes)
    aa = lambda p: (p - b0).dot(ua)
    tt = lambda p: (p - b0).dot(ut)
    posts = [p for p in cand.values() if free(p, POST_D / 2 + POST_CLEAR)]
    # two of the front-most spots become bosses with an insert from below: the tilt bar (later the tent base) screws there
    t_front = min(tt(c(p)) for p in d["corners"])
    bbx = board_f.BoundBox
    grid = [V(bbx.XMin + i, bbx.YMin + j, 0) for i in range(int(bbx.XLength) + 1) for j in range(int(bbx.YLength) + 1)]
    cen = V(0, 0, 0)
    feet = []
    for p in d["corners"]:
        q = c(p); n = cen - q; n.normalize()
        feet.append(q + n * (FOOT_INSET * math.sqrt(2)))
    off_feet = lambda p: all((p - q).Length > (FOOT_D + BOSS_D) / 2 + 0.5 for q in feet)
    wide = [p for p in grid if tt(p) < t_front + 16.0 and free(p, BOSS_D / 2 + 0.5) and off_feet(p)]
    foot_boss = [min(wide, key=lambda p: (round(aa(p)), tt(p))), max(wide, key=lambda p: (round(aa(p)), -tt(p)))]
    assert aa(foot_boss[1]) - aa(foot_boss[0]) > 30.0, "no two places for the tilt bar inserts"
    rear_boss = []
    if name != "numpad":                          # tent base (user, 2026-11-14): four screws from below, so two more inserts near the rear edge
        t_back = max(tt(p) for p in P)
        back = [p for p in grid if tt(p) > t_back - 16.0 and free(p, BOSS_D / 2 + 0.5) and off_feet(p)]
        rear_boss = [min(back, key=lambda p: (round(aa(p)), -tt(p))), max(back, key=lambda p: (round(aa(p)), -tt(p)))]
        assert aa(rear_boss[1]) - aa(rear_boss[0]) > 30.0, "no two places for the tent base's rear inserts"
    under = foot_boss + rear_boss
    posts = [p for p in posts if all((p - q).Length > POST_D / 2 + BOSS_D / 2 for q in under)]
    for p in posts:
        tray = tray.fuse(cyl(p, POST_D, FLOOR - 0.1, Z_BOARD - POST_GAP))
    for p in under:
        tray = tray.fuse(cyl(p, BOSS_D, FLOOR - 0.1, Z_BOARD - POST_GAP)).cut(cyl(p, INSERT_D, -1, FOOT_INSERT))
    for h in holes:
        tray = tray.cut(cyl(h, INSERT_D, Z_BOARD - INSERT_DEPTH, Z_BOARD + 1))
    dial = next((k for k in d["keys"] if k["kind"] == "encoder"), None)
    if dial:                                      # the dial's five wires: from the plate down to J3 under the key board, in the rear wall's inner face
        a_d = aa(c((dial["x"], dial["y"])))
        tray = tray.cut(prism(poly([B(a_d - 8.5, d["rear"]), B(a_d - 1.5, d["rear"]), B(a_d - 1.5, d["rear"] + CLEAR + 1.4),
                                    B(a_d - 8.5, d["rear"] + CLEAR + 1.4)]), FLOOR, Z_WALL + 1))
    if merged:                                    # groove (both variants) and, wired, the closed window in the rear wall
        tw_ = d["rear"] + CLEAR
        tray = tray.cut(bbox(REC_A - GROOVE_W / 2, REC_A + GROOVE_W / 2, tw_ - 0.5, t_mouth + MOUTH_AIR, FLOOR, Z_WALL + 1))
        if VARIANT != "pod":
            w0, w1 = sorted((REC_A + sg * WIN_IN, REC_A - sg * (WIN_IN + WIN_ANGLED)))
            win = Part.makeBox(w1 - w0, WALL + 1.0, WIN_H, V(w0, tw_, z_rec - WIN_H / 2))
            win = win.makeFillet(WIN_R, [e for e in win.Edges if abs(e.tangentAt(e.FirstParameter).y) > 0.99])
            win.rotate(V(0, 0, 0), V(0, 0, 1), math.degrees(math.atan2(ua.y, ua.x))); win.translate(b0)
            tray = tray.cut(win)
        assert (d["rear"] + CLEAR + WALL) - (t_mouth + MOUTH_AIR) >= WALL_MIN, "too little wall behind the groove"
    tray0 = tray
    if VARIANT == "pod":
        dist = [CLEAR + WALL] * 4
        dist[1] += RAIL_REAR; dist[side] += RAIL_SIDE
        Rq = offs(P, dist)                        # the module's outline with the rail
        Rpts = list(Rq)
        if side != 2:                             # left / right (user, 2026-11-14): behind the tray the rail ends square to the rear edge, not
            Rq[2] = Tq[2] + ut * RAIL_REAR        # along the leaning split line (the pod's rear corner would meet that line); two wireless
            Rpts = [Rq[0], Rq[1], Rq[2], Tq[2], Rq[3]]    # halves pushed together stay about 7 mm apart
        rail_out = RAIL_OUT if side == 2 else 0.0
        if rail_out:                              # numpad (user, 2026-11-23): the rear leg's west end stands out past the tray, so the rear
            q = Tq[1] - ut * 3.0                  # cell is 20 mm from the pod's antenna; the shoulder begins 3 mm in front of the tray's rear face
            Rpts = [Rq[0], q, q - ua * rail_out, Rq[1] - ua * rail_out, Rq[2], Rq[3]]
        R = poly(Rpts).makeOffset2D(-5.7, join=2).makeOffset2D(5.7)
        feet = []
        for i in range(4):
            u0 = Rq[i - 1] - Rq[i]; u0.normalize()
            u1 = Rq[(i + 1) % 4] - Rq[i]; u1.normalize()
            feet.append(Rq[i] + (u0 + u1) * FOOT_INSET)
    for q in feet:
        tray = tray.cut(cyl(q, FOOT_D, -1, FOOT_DEPTH))
    tray = tray.removeSplitter()

    # ---- tilt bars: tray on its rear Bumpons, the bar under the front; the bar's underside is parallel to the desk
    t_rear = max(tt(q) for q in feet)
    a0, a1 = aa(foot_boss[0]) - 9.0, aa(foot_boss[1]) + 9.0
    if VARIANT == "pod":                          # the bar runs on under the side leg of the rail
        if aa(Rq[side]) + aa(Rq[(side + 1) % 4]) > 2 * aa(cen):
            a1 = max(aa(q) for q in Rq)
        else:
            a0 = min(aa(q) for q in Rq)
    t0, t1 = min(tt(p) for p in foot_boss) - BAR_DEPTH / 2, max(tt(p) for p in foot_boss) + BAR_DEPTH / 2
    bar_f = poly([B(a0, t0), B(a1, t0), B(a1, t1), B(a0, t1)]).common(
        outer_f if VARIANT != "pod" else R)
    bar_alt = [] if name == "numpad" else [foot_boss[0] + ua * BAR_ALT, foot_boss[1] - ua * BAR_ALT]
    assert all((p - q).Length > (FOOT_D + 1.2 + HEAD_D) / 2 + 0.8 for p in bar_alt for q in feet), "second bar hole meets a foot"
    bars = {}
    for ang in TILT:
        k_ = math.tan(math.radians(ang))
        zz = lambda t: -(t_rear - t) * k_
        prof = [B(a0 - 5, t0 - 5) + V(0, 0, 1), B(a0 - 5, t1 + 5) + V(0, 0, 1), B(a0 - 5, t1 + 5) + V(0, 0, zz(t1 + 5)),
                B(a0 - 5, t0 - 5) + V(0, 0, zz(t0 - 5))]
        keep = Part.Face(Part.makePolygon(prof + [prof[0]])).extrude(ua * (a1 - a0 + 10))
        bar = prism(bar_f, -80, 0).common(keep)
        for p in foot_boss + bar_alt:
            bar = bar.cut(cyl(p, SCREW_D, -90, 1)).cut(cyl(p, HEAD_D, -90, -BAR_UNDER))
        for p in rear_boss:                       # (a deep bar may reach a rear insert: keep it open)
            bar = bar.cut(cyl(p, INSERT_D, -90, 1))
        for q in feet:
            bar = bar.cut(cyl(q, FOOT_D + 1.2, -(BUMP_H + 0.5), 1))
        bars[f"tilt{ang:.0f}"] = (bar.removeSplitter(), -zz(min(tt(p) for p in foot_boss)))

    # ---- bay cover
    half = lambda a0, t0: poly([B(sg * a0, t0), B(sg * FAR, t0), B(sg * FAR, FAR), B(sg * a0, FAR)])
    region = outer_f.common(half(SKIRT_A[0], SKIRT_T[0]))
    void = cavity_f.common(half(SKIRT_A[1], SKIRT_T[1]))
    ring = region.cut(cavity_f)
    z_skirt = Z_PTOP + SKIRT_GAP
    cover = prism(region, z_skirt, Z_COVER).cut(prism(void, z_skirt - 1, Z_COVER_IN)).cut(prism(ring, z_skirt - 1, Z_WALL))
    for s in bay_screws:
        cover = cover.fuse(Part.makeCone(PILLAR_D0 / 2, PILLAR_D1 / 2, Z_COVER_IN - Z_PORT_TOP + 0.1, V(s.x, s.y, Z_PORT_TOP)))
    for s in bay_screws:
        cover = cover.cut(cyl(s, SCREW_D, Z_PORT_TOP - 1, Z_COVER + 1)).cut(cyl(s, HEAD_D, Z_COVER - HEAD_H, Z_COVER + 1))
    zc = Z_PORT_TOP + REC_H / 2
    if not merged:                                # merged: the cable opening is closed (plain rear wall)
        win = Part.makeBox(PLUG_W, 12.0, PLUG_H, V(REC_A - PLUG_W / 2, pt1 - 3.0, zc - PLUG_H / 2))
        win = win.makeFillet(2.0, [e for e in win.Edges if abs(e.tangentAt(e.FirstParameter).y) > 0.99])
        ang = math.degrees(math.atan2(ua.y, ua.x))
        win.rotate(V(0, 0, 0), V(0, 0, 1), ang); win.translate(b0)
        cover = cover.cut(win)
    cover = cover.removeSplitter()

    # ---- dial (right; user, 2026-11-14): the dial board (hardware/dial, 20 x 34 mm) lies on the plate, long end to the
    # rear; two M2 screws (front M2 x 6, rear M2 x 10 through the hood) into nuts held by a printed frame between key
    # board and plate; a hood over its rear end, its plug and the wires. Dial frame: x east, y rear, from the encoder.
    dparts, dref = {}, None
    if dial:
        assert abs(dial["rot"]) < 0.01, "the dial parts are drawn for an unrotated dial cell"
        D = c((dial["x"], dial["y"]))
        dbx = lambda x0, x1, y0, y1, z0, z1: Part.makeBox(x1 - x0, y1 - y0, z1 - z0, D + V(x0, y0, z0))
        dh = [c(h) for h in d["plate"]["dial_holes"]]          # front (H901), rear (H902)
        zt = Z_PTOP + 1.6
        dboard = dbx(-10, 10, -14.1, 21.3, Z_PTOP, zt)          # 20 x 35.4 mm (2026-11-23: 1.4 mm more at the front, H901's screw seat)
        for h in dh:
            dboard = dboard.cut(cyl(h, 2.2, Z_PTOP - 1, zt + 1))
        pins = [dbx(-3.4, 3.4, 6.6, 8.4, Z_PTOP - 2.0, Z_PTOP), dbx(-3.4, 3.4, -7.9, -6.1, Z_PTOP - 2.0, Z_PTOP),
                dbx(-8.0, -5.2, -1.8, 1.8, Z_PTOP - 2.0, Z_PTOP), dbx(5.2, 8.0, -1.8, 1.8, Z_PTOP - 2.0, Z_PTOP)]
        dref = Part.makeCompound([dboard, dbx(-6.25, 6.25, -6.7, 6.7, zt, zt + 6.5), cyl(D, 6.0, zt + 6.5, zt + 15.0),
                                  dbx(-7.4, 3.4, 16.0, 21.0, zt, zt + 4.25),
                                  cyl(dh[0], 3.8, zt, zt + 2.0)] + pins)      # encoder, 15 mm shaft, plug J901 (1.5 mm west of centre line - 0.5), front screw's socket head
        zf0, zf1 = Z_BTOP, Z_PLATE - 0.2
        frame = dbx(-11.3, 11.3, -14.8, 21.4, zf0, zf1).cut(dbx(-8.7, 8.7, -8.2, 8.9, zf0 - 1, zf1 + 1))
        for h in dh:                              # nut pockets from the plate side (M2 nut: 4.0 across flats, 1.6 high)
            hexp = Part.Face(Part.makePolygon([h + V(2.37 * math.cos(math.radians(60 * i)), 2.37 * math.sin(math.radians(60 * i)), zf1 - 1.8)
                                               for i in range(7)])).extrude(V(0, 0, 3))
            frame = frame.cut(cyl(h, SCREW_D, zf0 - 1, zf1 + 1)).cut(hexp)
        zh = Z_PTOP + 9.0
        hood = dbx(-11.6, 11.6, 10.0, 80.0, Z_PTOP + 0.1, zh).common(prism(outer_f, 0, 99))
        hood = hood.cut(dbx(-10.4, 10.4, 9.0, 80.0, 0, zh - 1.2).common(prism(cavity_f, -1, 99))).cut(prism(outer_f.cut(cavity_f), 0, Z_WALL + 0.2))
        hood = hood.fuse(cyl(dh[1], 3.6, zt + 0.1, zh - 1.2)).fuse(cyl(dh[1], 6.8, zt + 4.4, zh))
        hood = hood.cut(cyl(dh[1], SCREW_D, 0, 99)).cut(cyl(dh[1], HEAD_D, zh - HEAD_H, 99)).removeSplitter()
        dparts = {"dial-hood": hood, "dial-frame": frame.removeSplitter()}

    # ---- printed plate
    pp = d["plate"]["printed"]
    zs = Z_PTOP - pp["thickness"]
    pout = poly([c(p) for p in d["plate"]["outline"]])
    all_holes = plate_holes + [c(h) for h in d["plate"].get("dial_holes", [])]
    thru = [prism(poly([c(p) for p in q]), Z_BTOP - 1, Z_PTOP + 1) for q in pp["switch"] + pp["other"]]
    thru += [cyl(h, PRINT_HOLE, Z_BTOP - 1, Z_PTOP + 1) for h in all_holes]
    ribs = prism(pout, Z_BTOP + RIB_GAP, zs).cut([prism(poly([c(p) for p in q]), Z_BTOP - 1, zs) for q in pp["pocket"]])
    if dial:                                      # the dial frame keeps its place between board and skin
        ribs = ribs.cut(dbx(-11.6, 11.6, -15.1, 21.7, 0, zs))
    pplate = prism(pout, zs, Z_PTOP).fuse([ribs] + [cyl(h, PRINT_BOSS, Z_BTOP, zs) for h in plate_holes]).cut(thru).removeSplitter()
    turned = pplate.copy(); turned.rotate(V(0, 0, 0), V(1, 0, 0), 180)
    FLAT["plate-print"] = turned                  # top face on the bed, ribs up, no supports
    stab_keys = [k for k in d["keys"] if k["kind"] == "switch" and k["w"] >= 2 and k["h"] == 1]
    fk = c((stab_keys[0]["x"], stab_keys[0]["y"]))
    fit_plate = pplate.common(Part.makeBox(64, 46, 60, V(fk.x - 32, fk.y - 23, -1)))
    turned = fit_plate.copy(); turned.rotate(V(0, 0, 0), V(1, 0, 0), 180)
    FLAT["fit-plate"] = turned
    # full-length strip through the two plate holes that lie farthest apart (the report's scale-check distance): shows
    # curl and shrink of a long ASA print before the whole plate is printed (review 2026-11-21)
    ha, hb = max(((p, q) for p in plate_holes for q in plate_holes), key=lambda pq: (pq[0] - pq[1]).Length)
    su = hb - ha; su.normalize(); sv = V(-su.y, su.x, 0)
    strip_f = poly([ha - su * 6 - sv * 8, hb + su * 6 - sv * 8, hb + su * 6 + sv * 8, ha - su * 6 + sv * 8])
    fit_strip = pplate.common(prism(strip_f, -1, 60))
    turned = fit_strip.copy(); turned.rotate(V(0, 0, 0), V(1, 0, 0), 180)
    FLAT["fit-plate-strip"] = turned

    # ---- small printed parts
    tube = lambda p, dia, z0, z1: cyl(p, dia, z0, z1).cut(cyl(p, SCREW_D, z0 - 1, z1 + 1))
    spacers = Part.makeCompound([tube(h, SPACER_D, Z_BTOP, Z_PLATE) for h in plate_holes])
    z_sleeve = Z_PORT_TOP if merged and VARIANT != "pod" else Z_PORT      # merged, wired: the sleeves stand where the port board stood
    sleeves = Part.makeCompound([tube(s, PILLAR_D0, Z_BTOP, z_sleeve) for s in bay_screws])

    # ---- fit-print pieces (cut from the tray)
    bb = tray.BoundBox
    fit_bay = tray.common(prism(half(-24, -8), -1, 60))
    q = c(d["corners"][0])
    n = cen - q; n.normalize()                    # front outer corner: a 38 mm square reaching 4 mm outside the board corner
    p0, p1 = q - n * (4 * math.sqrt(2)), q + n * (34 * math.sqrt(2))
    fit_front = tray.common(Part.makeBox(abs(p1.x - p0.x), abs(p1.y - p0.y), 60, V(min(p0.x, p1.x), min(p0.y, p1.y), -1)))

    parts = {"tray": tray, "cover": cover, "plate-print": pplate, "spacers": spacers, "sleeves": sleeves}
    parts.update({k_: v[0] for k_, v in bars.items()})
    parts.update(dparts)
    refs = {"board": board, "plate": plate, "port": port, "caps": caps}
    refs.update(mref)
    if dref:
        refs["dial"] = dref
    fits = {"fit-bay": fit_bay, "fit-front": fit_front, "fit-plate": fit_plate, "fit-plate-strip": fit_strip}
    extra = []
    if VARIANT == "pod":
        import importlib.util
        spec = importlib.util.spec_from_file_location("pod_case", os.path.join(ROOT, "mech", "case", "pod_case.py"))
        pc = importlib.util.module_from_spec(spec); spec.loader.exec_module(pc)
        extra = pc.build(dict(globals(), **locals()), parts, refs, fits)

    # ---- report
    rep = []
    bb = parts["tray"].BoundBox
    rep.append(f"{name}: tray {bb.XLength:.1f} x {bb.YLength:.1f} x {bb.ZLength:.1f} mm; cover top at {Z_COVER:.2f}, "
               f"plate top {Z_PTOP:.2f}, cap tops about {Z_PTOP + CAP_Z[1]:.1f}")
    if merged and VARIANT != "pod":
        rep.append(f"levels: board {Z_BOARD:.2f}-{Z_BTOP:.2f}, plate {Z_PLATE:.2f}-{Z_PTOP:.2f}, wall top {Z_WALL:.2f}, "
                   f"bay header pins to {Z_BTOP + HDR_PIN:.2f}, receptacle axis {z_rec:.2f} (under the key board)")
    else:
        rep.append(f"levels: board {Z_BOARD:.2f}-{Z_BTOP:.2f}, plate {Z_PLATE:.2f}-{Z_PTOP:.2f}, wall top {Z_WALL:.2f}, "
                   f"port board {Z_PORT:.2f}-{Z_PORT_TOP:.2f}, receptacle axis {zc:.2f}")
    rep.append(f"{len(holes)} bosses with inserts from the top ({len(plate_holes)} through the plate, 2 in the bay), {len(under)} with inserts from below "
               f"(2 at the front for the tilt bar{', 2 at the rear for the tent base' if rear_boss else ''}), {len(posts)} support posts, 4 feet")
    if dref:
        rep.append(f"dial: board on the plate {Z_PTOP:.2f}-{zt:.2f}, shaft top {zt + 15.0:.1f} (15 mm shaft), hood top {zh:.1f}; screws M2 x 6 (front) and "
                   f"M2 x 10 (rear, through the hood) into nuts in the frame ({zf0:.2f}-{zf1:.2f}); wire notch 7.0 x 1.4 mm in the rear wall")
    rep.append(f"screws: plate M2 x {PLATE_T + (Z_PLATE - Z_BTOP) + PCB_T + 4:.1f} for a full insert (M2 x 10); "
               f"bay M2 x {(Z_COVER - HEAD_H - Z_PORT_TOP) + PORT_T + PORT_GAP + PCB_T + 4:.1f} for a full insert (M2 x 22)"
               + (" (through cover pillar, sleeve and key board)" if merged and VARIANT != "pod" else ""))
    rep.append("tilt bars (M2 x 6 into 2 inserts set from below): " + ", ".join(f"{k_} {v[1]:.1f} mm at the screws" for k_, v in bars.items()))
    rep.append(f"spacers {Z_PLATE - Z_BTOP:.2f} mm, bay sleeves {z_sleeve - Z_BTOP:.2f} mm")
    bb = pplate.BoundBox
    far = max(((a - b).Length, i, j) for i, a in enumerate(plate_holes) for j, b in enumerate(plate_holes))
    wa, wb, tk, hr = 19.05 - 14.1, 19.05 - 15.6, pp["thickness"], zs - Z_BTOP - RIB_GAP      # weakest section: through a row of cut-outs
    yb = (wa * tk * tk / 2 + wb * hr * (tk + hr / 2)) / (wa * tk + wb * hr)
    it = wa * tk ** 3 / 12 + wa * tk * (yb - tk / 2) ** 2 + wb * hr ** 3 / 12 + wb * hr * (tk + hr / 2 - yb) ** 2
    ei = (ASA_E * it, ASA_E * wa * tk ** 3 / 12, FR4_E * (19.05 - 14.0) * PLATE_T ** 3 / 12)
    rep.append(f"printed plate: {bb.XLength:.1f} x {bb.YLength:.1f} x {bb.ZLength:.2f} mm, skin {tk} mm, ribs to {RIB_GAP} mm above the board, "
               f"{pplate.Volume / 1000:.1f} cm3 (about {pplate.Volume / 1000 * 1.07:.0f} g of ASA solid); bending stiffness per key pitch at a row of "
               f"cut-outs, estimate: ribbed {ei[0]:.0f}, skin alone {ei[1]:.1f}, FR4 1.6 mm {ei[2]:.0f} kN mm2")
    rep.append(f"printed plate, scale check: holes {far[1] + 1} and {far[2] + 1} must be {far[0]:.2f} mm apart on the print "
               f"(0.1 % of shrink error = {far[0] / 1000:.2f} mm)")
    bad = 0
    pairs = [("plate-print", pplate, "tray", tray), ("plate-print", pplate, "board", board), ("plate-print", pplate, "port", port),
             ("plate-print", pplate, "cover", cover), ("plate-print", pplate, "caps", caps),
             ("tray", tray, "board", board), ("tray", tray, "plate", plate), ("tray", tray, "port", port),
             ("cover", cover, "port", port), ("cover", cover, "plate", plate), ("cover", cover, "caps", caps),
             ("cover", cover, "tray", tray), ("cover", cover, "board", board), ("cover", cover, "sleeves", sleeves),
             ("spacers", spacers, "plate", plate), ("spacers", spacers, "board", board), ("tray", tray, "caps", caps)]
    pairs += [(k_, v[0], "tray", parts["tray"]) for k_, v in bars.items()]
    if dref:
        hood, frame = dparts["dial-hood"], dparts["dial-frame"]
        pairs += [("plate-print", pplate, "dial-frame", frame), ("plate-print", pplate, "dial-hood", hood), ("plate-print", pplate, "dial", dref),
                  ("dial-hood", hood, "caps", caps), ("dial-hood", hood, "plate", plate), ("dial-hood", hood, "dial", dref),
                  ("dial-hood", hood, "tray", tray), ("dial-hood", hood, "cover", cover), ("dial-frame", frame, "board", board),
                  ("dial-frame", frame, "plate", plate), ("dial-frame", frame, "dial", dref), ("dial-frame", frame, "spacers", spacers),
                  ("dial", dref, "caps", caps), ("dial", dref, "plate", plate), ("dial", dref, "tray", tray)]
    if VARIANT == "pod":
        pairs = [(na, parts.get(na, a), nb, parts.get(nb, refs.get(nb, b))) for na, a, nb, b in pairs] + extra[0]
        rep += extra[1]
    if name != "numpad":                          # pose parts of an alpha half: palm rest, its tilt bars, tent bases
        import importlib.util
        spec = importlib.util.spec_from_file_location("pose_case", os.path.join(ROOT, "mech", "case", "pose_case.py"))
        ps = importlib.util.module_from_spec(spec); spec.loader.exec_module(ps)
        pose = ps.build(dict(globals(), **locals()), parts, refs)
        pairs += pose[0]
        rep += pose[1]
    if merged:                                    # receptacle (and wired: the plugs) against every part near or under the tray
        tr = parts["tray"]

        def probe(a0, t0, z0, a1, t1, z1):
            """Material of the tray along a line, as (from, to) distances from its start."""
            p0, p1 = B(a0, t0) + V(0, 0, z0), B(a1, t1) + V(0, 0, z1)
            return sorted(tuple(sorted(((v.Point - p0).Length for v in e_.Vertexes))) for e_ in tr.common(Part.makeLine(p0, p1)).Edges)

        def gap(mat, x):                          # the air interval round x between material intervals
            lo = max([m[1] for m in mat if m[1] <= x], default=float("nan"))
            return lo, min([m[0] for m in mat if m[0] >= x], default=float("nan"))
        tw_ = d["rear"] + CLEAR
        z_up = (z_rec + WIN_H / 2 + Z_WALL) / 2 if VARIANT != "pod" else Z_WALL - 2.0
        g_t = [m for m in probe(REC_A, 20.0, z_up, REC_A, 80.0, z_up) if m[1] > 4.0]
        g_a = gap(probe(-40.0, tw_ + 0.2, z_up, 40.0, tw_ + 0.2, z_up), REC_A + 40.0)
        gb = 20.0 + g_t[0][0]
        line = (f"USB-C on the key board (merged): receptacle a = {REC_A - REC_W / 2:.2f} .. {REC_A + REC_W / 2:.2f}, t = {t_mouth - REC_PEG:.2f} .. "
                f"{t_mouth:.2f} (mouth {REC_OUT} past the board edge), z {Z_BOARD - REC_H:.2f} .. {Z_BOARD:.2f}, axis {z_rec:.2f}; groove in the rear wall's "
                f"inside face a = {g_a[0] - 40.0:.2f} .. {g_a[1] - 40.0:.2f} ({g_a[1] - g_a[0]:.2f} wide), {gb - tw_:.2f} deep, {gb - t_mouth:.2f} mm of air "
                f"in front of the mouth, wall behind it {g_t[0][1] - g_t[0][0]:.2f} mm (at z {z_up:.1f})")
        if VARIANT != "pod":
            wa = gap(probe(-60.0, tw_ + WALL / 2, z_rec, 60.0, tw_ + WALL / 2, z_rec), REC_A + 60.0)
            wz = gap(probe(REC_A, tw_ + WALL / 2, -1.0, REC_A, tw_ + WALL / 2, 30.0), z_rec + 1.0)
            line += (f"; closed window a = {wa[0] - 60.0:.2f} .. {wa[1] - 60.0:.2f} ({wa[1] - wa[0]:.2f} wide: {abs(REC_A - (wa[0] if sg < 0 else wa[1]) + 60.0):.2f} "
                     f"to the split side, {abs(REC_A - (wa[1] if sg < 0 else wa[0]) + 60.0):.2f} to the outer side), z {wz[0] - 1.0:.2f} .. {wz[1] - 1.0:.2f} "
                     f"(corners r {WIN_R}); wall {Z_WALL - (wz[1] - 1.0):.2f} high over it ({g_t[0][1] - g_t[0][0]:.2f} thick at the groove), "
                     f"{wz[0] - 1.0:.2f} under it; bay cover's cable opening closed")
            hd = mref["plug-angled"]
            ins = Part.makeCompound([cyl(p, INSERT_D, -1, FOOT_INSERT) for p in rear_boss])
            ft = Part.makeCompound([cyl(q, FOOT_D, -BUMP_H, FOOT_DEPTH) for q in feet])
            line += (f"; angled head (box {HEAD[0]} high, {HEAD[1]} / {HEAD[2]} mm to the split / outer side, {HEAD[3]} long): "
                     f"{hd.distToShape(ins)[0]:.1f} mm to the nearest rear-boss insert, {hd.distToShape(ft)[0]:.1f} to the nearest foot")
        else:
            line += "; no window (the rail stands behind the wall): wall from the groove to the next cavity " + ", ".join(
                f"{m[1] - m[0]:.2f} mm (t {20.0 + m[0]:.2f} .. {20.0 + m[1]:.2f})" for m in g_t[:1]) + \
                f"; receptacle {mref['usb'].distToShape(refs['power'])[0]:.1f} mm from the power board"
            mat = probe(REC_A, 20.0, z_rec, REC_A, 80.0, z_rec)
            line += f"; at the axis: wall {mat[0][1] - mat[0][0]:.2f} mm, then air from t {20.0 + mat[0][1]:.2f}" if mat else ""
        rep.append(line)
        near_ = ["tray", "cover"] + [k_ for k_ in parts if k_.startswith(("tilt", "tent", "palm"))]
        refs_ = ["usb", "plug", "plug-angled"] if VARIANT != "pod" else ["usb"]
        pairs += [(a_, parts[a_], r_, refs[r_]) for r_ in refs_ for a_ in near_]
        if VARIANT == "pod":
            pairs += [(r_, refs[r_], "usb", refs["usb"]) for r_ in ("power", "cells")] + [(a_, parts[a_], "usb", refs["usb"]) for a_ in ("lid-rear", "lid-side")]
    for na, a, nb, b in pairs:
        vol = a.common(b).Volume
        if vol > 0.01:
            bad += 1
            rep.append(f"CLASH {na} / {nb}: {vol:.2f} mm3")
    rep.append(f"clash checks: {len(pairs)} pairs, {bad} clashes")
    for n_, s in list(parts.items()) + list(fits.items()):
        rep.append(f"  {n_}: valid {s.isValid()}, volume {s.Volume / 1000:.1f} cm3")
    return parts, refs, fits, rep


COLOURS = {"tray": (0.25, 0.27, 0.30), "cover": (0.85, 0.45, 0.10), "spacers": (0.9, 0.8, 0.1), "sleeves": (0.9, 0.8, 0.1),
           "board": (0.05, 0.35, 0.15), "plate": (0.75, 0.70, 0.50), "plate-print": (0.80, 0.25, 0.25), "port": (0.10, 0.45, 0.25), "caps": (0.85, 0.85, 0.88), "dial-hood": (0.85, 0.45, 0.10), "dial-frame": (0.9, 0.8, 0.1), "dial": (0.10, 0.45, 0.25), "tilt4": (0.85, 0.45, 0.10), "tilt7": (0.6, 0.3, 0.1),
           "palm": (0.35, 0.55, 0.75), "tent7-long": (0.85, 0.45, 0.10), "usb": (0.75, 0.75, 0.78), "plug": (0.15, 0.15, 0.15),
           "plug-angled": (0.15, 0.15, 0.15)}
SHOWN = ("tent7-long",)    # of the pose parts that share a place (tent*, tiltp*), the GUI shows these


def main():
    parts, refs, fits, rep = build(NAME)
    out = os.path.join(ROOT, "build", "case", NAME + ("-pod" if VARIANT == "pod" else ""))
    os.makedirs(out, exist_ok=True)
    for r in rep:
        log(r)
    open(os.path.join(out, "report.txt"), "w").write("\n".join(rep) + "\n")
    dn = "case_" + NAME + ("_pod" if VARIANT == "pod" else "")
    if dn in App.listDocuments():
        App.closeDocument(dn)
    doc = App.newDocument(dn)
    for n_, s in list(parts.items()) + list(refs.items()):
        o = doc.addObject("Part::Feature", n_); o.Shape = s
        if App.GuiUp:
            o.ViewObject.ShapeColor = COLOURS.get(n_, (0.5, 0.5, 0.55))
            if n_ in ("caps", "plug", "plug-angled"):
                o.ViewObject.Transparency = 60
            if (n_.startswith("tent") or n_.startswith("tiltp")) and n_ not in SHOWN:
                o.ViewObject.Visibility = False
    doc.recompute()
    if App.GuiUp:
        import FreeCADGui as Gui
        Gui.ActiveDocument.ActiveView.viewIsometric(); Gui.SendMsgToActiveView("ViewFit")
        return
    for n_, s in list(parts.items()) + list(fits.items()):
        MeshPart.meshFromShape(Shape=FLAT.get(n_, s), LinearDeflection=0.05, AngularDeflection=0.3).write(os.path.join(out, f"{NAME}-{n_}.stl"))
    Part.makeCompound(list(parts.values()) + list(refs.values())).exportStep(os.path.join(out, f"{NAME}-case.step"))
    doc.saveAs(os.path.join(out, f"{NAME}-case.FCStd"))


main()
