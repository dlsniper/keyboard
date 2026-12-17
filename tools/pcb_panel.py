#!/usr/bin/env python3
"""left + numpad as one panel (cost study, PCB session 7, 2026-12-17), built from the two accepted boards.

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/pcb_panel.py

User, options UI, 2026-12-17: mouse bites (not chosen: V-cut, which only runs straight across the whole panel: left has
three slanted edges; tabs without holes); drawn by us (JLCPCB's own panel option is for copies of one design); frame on
all four sides, no strip between the boards (not chosen: rails at the rear and front with a strip in the middle);
5 panels, 2 assembled.

Writes build/panel/left-numpad/left-numpad.kicad_pcb (+ .kicad_pro, .kicad_dru; generated, not committed: the boards
in hardware/left and hardware/numpad stay the only source) and checks it:
 - every copper, mask, paste and silkscreen object and every hole of both boards is in the panel, moved by a whole
   number of nm and otherwise the same, and nothing else is except the panel's own fiducials, holes and rail text
   (compared object by object in the Gerber and drill files, not by eye; text strokes to 1 nm, holes to the file's 1 um);
 - both outlines are unchanged outside the tabs; nothing stands in front of a USB-C mouth;
 - the distance of the break-off holes to the boards' copper and parts; DRC 0 errors, 0 open.
The boards are moved as text: no board goes through pcbnew's load / save (that moves coordinates by 1 nm).
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import uuid
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
NAME = "left-numpad"
OUT = ROOT / "build" / "panel" / NAME
BOARDS = ("left", "numpad")
PREFIX = {"left": "L_", "numpad": "N_"}      # nets in the panel file; references in the placement file (tools/fab.py)

# One panel for either board house (user, 2026-12-17: PCBWay is an option beside JLCPCB). Their published numbers, read 2026-12-17:
#                  JLCPCB                                       PCBWay                                    here
#  milled gap      1.6 or 2 mm                                  1.6 mm                                    2
#  break-off holes 0.5 - 0.8 mm, 0.2 - 0.3 mm between them      0.55 - 0.6 mm, 0.35 mm or more, 5 - 6     0.55, 0.35 between, 6
#  tab             5 mm or wider                                2 mm or wider                             5
#  rails           5 mm                                         5 mm (3 at least)                         5
#  fiducials       1 mm, opening 2 mm, 3.35 mm or more in       1 mm, clear to 2 radii, 5 mm or more in   1, 2, 5.2 mm in
#  tooling holes   2 mm                                         2 mm, not plated                          2, not plated
#  assembled panel 250 x 250 mm at most                         not stated                                248.2 x 178.3
GAP, RAIL = 2.0, 5.0                         # milled gap round each board (between them: 2 mm at the front, wider at the rear); rails
TAB, BITE, PITCH, BITES = 5.0, 0.55, 0.9, 6  # tab width at its neck; hole, pitch, holes per tab
FID, FID_MASK, FID_IN, TOOL, TOOL_IN, TOOL_X = 1.0, 2.0, 5.2, 2.0, 2.5, 12.0
MAX = 250.0
MOUTH = 3.26 + 0.53                          # receptacle: footprint origin to its mouth (tools/pcb_keys.py REC_T; 0.53 past the edge)
MOUTH_W = 14.0                               # open window in front of a USB-C mouth (a plug's cover is 12.35 mm wide)
# Tabs: board, edge, position along it (x for rear / front, y for split / west; the board's own coordinates). Chosen away from
# chip capacitors, the receptacles and the screw holes at the front. None on left's split edge and numpad's outer edge: the ROW5
# track runs 0.57 mm inside both, along nearly the whole edge, and a break that tears would take it.
TABS = [("left", "rear", x) for x in (20, 67, 104.3, 129.8)] + [("left", "front", x) for x in (20, 57, 94, 123)] + \
       [("left", "west", y) for y in (15, 85)] + \
       [("numpad", "rear", x) for x in (3.2, 37, 72)] + [("numpad", "front", x) for x in (12, 37, 57)]


def nm(v):
    return int(round(v * 1e6))


def fmt(n):
    s = f"{n / 1e6:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ---- the boards as text -------------------------------------------------------------------------------------------
def blocks(name):
    """Top-level items of a board file: (kind, text), in file order."""
    out, cur = [], []
    lines = (ROOT / "hardware" / name / f"{name}.kicad_pcb").read_text().split("\n")
    for ln in lines[1:]:
        if ln == ")":
            break
        cur.append(ln)
        if (len(cur) == 1 and ln.startswith("\t(") and ln.count("(") == ln.count(")") and not ln.startswith("\t\t")) or ln == "\t)":
            out.append((re.match(r"\t\((\w+)", cur[0]).group(1), "\n".join(cur)))
            cur = []
    if cur:
        sys.exit(f"{name}: could not split the board file")
    return out


NUM = r"(-?\d+(?:\.\d+)?)"


def shift(kind, text, dx, dy):
    def mv(m):
        return f"({m.group(1)} {fmt(nm(float(m.group(2))) + dx)} {fmt(nm(float(m.group(3))) + dy)}"
    if kind == "footprint":                  # everything inside a footprint is relative to it
        if "\n\t\t(zone" in text:
            sys.exit("a footprint with its own zone (absolute coordinates): not handled")
        out, n = re.subn(rf"(?m)^\t\t\((at) {NUM} {NUM}", lambda m: "\t\t" + mv(m), text)
        if n != 1:
            sys.exit(f"footprint with {n} positions")
        return out
    if kind in ("segment", "via", "arc", "zone") or kind.startswith("gr_"):
        return re.sub(rf"\((at|start|mid|end|center|xy) {NUM} {NUM}", mv, text)
    sys.exit(f"unknown item {kind}: not handled")


def moved(name, dx, dy):
    """The board's items, moved, nets renamed, its outline left out (footprint windows stay)."""
    seen = []
    for kind, text in blocks(name):
        if kind in ("version", "generator", "generator_version", "general", "paper", "layers", "setup", "embedded_fonts", "title_block"):
            continue
        if kind.startswith("gr_") and '(layer "Edge.Cuts")' in text:
            continue
        text = re.sub(r'\(net "(?=[^"])', f'(net "{PREFIX[name]}', text)
        text = re.sub(r'\(uuid "([^"]+)"\)', lambda m: f'(uuid "{uuid.uuid5(uuid.NAMESPACE_URL, name + m.group(1))}")', text)
        seen.append(shift(kind, text, dx, dy))
    return seen


# ---- the panel's geometry -----------------------------------------------------------------------------------------
import pcbnew  # noqa: E402  (KiCad's Python)

ERR = 2000                                   # nm, arcs as polygons


def rect(x0, y0, x1, y1):
    return poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def poly(pts):
    ps = pcbnew.SHAPE_POLY_SET()
    ps.NewOutline()
    for x, y in pts:
        ps.Append(int(round(x)), int(round(y)))
    return ps


def grow(ps, d):
    q = pcbnew.SHAPE_POLY_SET(ps)
    q.Inflate(int(d), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, ERR)
    return q


def op(a, b, how):
    q = pcbnew.SHAPE_POLY_SET(a)
    getattr(q, {"+": "BooleanAdd", "-": "BooleanSubtract", "&": "BooleanIntersection"}[how])(b)
    return q


def points(chain):
    return [(chain.CPoint(i).x, chain.CPoint(i).y) for i in range(chain.PointCount())]


def outline(name):
    """Outer outline of a board: nm points, its straight edges by name {edge: (a, b)}."""
    b = pcbnew.LoadBoard(str(ROOT / "hardware" / name / f"{name}.kicad_pcb"))
    b.GetDesignSettings().m_MaxError = 100                     # nm: corner arcs as polygons (default 5 um: 1.4 um too close to the pours)
    ps = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(ps, False)
    pts = points(ps.COutline(0))
    lines = [(d.GetStart(), d.GetEnd()) for d in b.GetDrawings()
             if d.GetLayer() == pcbnew.Edge_Cuts and d.GetShape() == pcbnew.SHAPE_T_SEGMENT]
    lines = [sorted([(p.x, p.y), (q.x, q.y)]) for p, q in lines]
    flat = sorted((l for l in lines if abs(l[0][0] - l[1][0]) > abs(l[0][1] - l[1][1])), key=lambda l: l[0][1])
    tall = sorted((sorted(l, key=lambda p: p[1]) for l in lines if l not in flat), key=lambda l: l[0][0])
    port = next(f for f in b.GetFootprints() if f.GetReference() == "J4")           # the USB-C receptacle
    mouth = port.GetPosition()
    return pts, {"rear": flat[0], "front": flat[1], "west": tall[0], "split": tall[1]}, (mouth.x, mouth.y, port.GetOrientationDegrees()), b


def on_edge(edge, pos, along):
    (ax, ay), (bx, by) = edge
    t = (pos - (ax if along == "x" else ay)) / ((bx - ax) if along == "x" else (by - ay))
    if not 0 < t < 1:
        sys.exit("tab outside its edge")
    L = math.hypot(bx - ax, by - ay)
    return (ax + t * (bx - ax), ay + t * (by - ay)), ((bx - ax) / L, (by - ay) / L)


def plan():
    g = {n: outline(n) for n in BOARDS}
    pl, pn = g["left"][0], g["numpad"][0]
    box = lambda p: (min(x for x, _ in p), min(y for _, y in p), max(x for x, _ in p), max(y for _, y in p))
    bl, bn = box(pl), box(pn)
    up = lambda v: int(math.ceil(v / 1e5 - 1e-6) * 1e5)         # offsets on a 0.1 mm grid: whole nm
    dx = up(bl[2] + nm(GAP) - bn[0])
    dy = up(bl[3] - bn[3])                                     # both fronts on one line: numpad's mouth is 13 mm and more from the rail
    off = {"left": (0, 0), "numpad": (dx, dy)}
    x0, x1 = bl[0] - nm(GAP + RAIL), bn[2] + dx + nm(GAP + RAIL)
    y0, y1 = bl[1] - nm(GAP + RAIL), max(bl[3], bn[3] + dy) + nm(GAP + RAIL)
    whole = rect(x0, y0, x1, y1)
    boards = {n: poly([(x + off[n][0], y + off[n][1]) for x, y in g[n][0]]) for n in BOARDS}
    both = op(boards["left"], boards["numpad"], "+")
    slots = op(grow(both, nm(GAP)), both, "-")
    # the wedge between the boards is milled out whole (user: no strip)
    (ax, ay), (bx, by) = g["left"][1]["split"]
    w = bn[0] + dx
    slots = op(slots, op(poly([(ax, ay), (w, ay), (w, by), (bx, by)]), both, "-"), "+")
    tabs, zones, bites = [], [], []
    for n, e, pos in TABS:
        along = "x" if e in ("rear", "front") else "y"
        edge = [(x + off[n][0], y + off[n][1]) for x, y in g[n][1][e]]
        (cx, cy), (ux, uy) = on_edge(edge, nm(pos) + off[n][0 if along == "x" else 1], along)
        nx, ny = uy, -ux                                        # outwards
        if boards[n].Contains(pcbnew.VECTOR2I(int(cx + nx * 1e5), int(cy + ny * 1e5))):
            nx, ny = -nx, -ny
        w, a, b = nm(TAB) / 2, -nm(0.5), nm(GAP + 0.6)
        tabs.append(poly([(cx + s * w * ux + t * nx, cy + s * w * uy + t * ny) for s, t in ((-1, a), (1, a), (1, b), (-1, b))]))
        w += nm(GAP / 2 + 0.05)                                 # a tab widens by the cutter's radius at both ends
        zones.append(poly([(cx + s * w * ux + t * nx, cy + s * w * uy + t * ny) for s, t in ((-1, a), (1, a), (1, b), (-1, b))]))
        for i in range(BITES):
            s, t = nm(PITCH) * (i - (BITES - 1) / 2), nm(BITE) / 2
            bites.append((round(cx + s * ux + t * nx), round(cy + s * uy + t * ny), n))
    for t in tabs:
        slots = op(slots, t, "-")
    # open windows in front of the two mouths, as deep as the rail allows
    mouths, deep = {}, {}
    for n in BOARDS:
        mx, my, rot = g[n][2]
        mx, my = mx + off[n][0], my + off[n][1]
        a = math.radians(-rot)                                  # board Y down: the mouth looks to the rear, turned with the part
        ux, uy = math.cos(a), math.sin(a)
        nx, ny = uy, -ux
        h = nm(MOUTH_W) / 2
        far = (my - (y0 + nm(RAIL))) / -ny
        w = poly([(mx + s * h * ux + t * nx, my + s * h * uy + t * ny) for s, t in ((-1, 0), (1, 0), (1, 2 * far), (-1, 2 * far))])
        w = op(op(w, rect(x0, y0 + nm(RAIL), x1, y1), "&"), both, "-")
        mouths[n], deep[n] = w, (far - nm(MOUTH)) / 1e6
        slots = op(slots, w, "+")
    r = nm(GAP / 2) - 2000                                      # the cutter's radius: no slot end or inner corner is sharper
    slots = op(grow(grow(slots, -r), r), both, "-")
    panel = op(whole, slots, "-")
    return dict(off=off, g=g, box=(x0, y0, x1, y1), boards=boards, slots=slots, panel=panel, bites=bites, mouths=mouths, deep=deep, zones=zones,
                src={n: g[n][3] for n in BOARDS})


# ---- writing ------------------------------------------------------------------------------------------------------
def uid(s):
    return f'(uuid "{uuid.uuid5(uuid.NAMESPACE_URL, "panel" + s)}")'


def hole_fp(ref, name, x, y, pads):
    return (f'\t(footprint "panel:{name}" (layer "F.Cu") {uid(ref)} (at {fmt(x)} {fmt(y)})\n'
            f'\t\t(property "Reference" "{ref}" (at 0 0) (layer "F.Fab") (hide yes) {uid(ref + "r")} (effects (font (size 1 1) (thickness 0.15))))\n'
            f'\t\t(property "Value" "{name}" (at 0 0) (layer "F.Fab") (hide yes) {uid(ref + "v")} (effects (font (size 1 1) (thickness 0.15))))\n'
            f'\t\t(attr exclude_from_pos_files exclude_from_bom)\n' + "".join(f"\t\t{p}\n" for p in pads) + "\t)")


def write(p):
    x0, y0, x1, y1 = p["box"]
    own = []
    for k in range(p["panel"].OutlineCount()):
        for i, ch in enumerate([p["panel"].COutline(k)] + [p["panel"].CHole(k, h) for h in range(p["panel"].HoleCount(k))]):
            pts = " ".join(f"(xy {fmt(x)} {fmt(y)})" for x, y in points(ch))
            own.append(f'\t(gr_poly (pts {pts}) (stroke (width 0.1) (type default)) (fill no) (layer "Edge.Cuts") {uid(f"e{k}.{i}")})')
    for i, (x, y, _) in enumerate(p["bites"]):
        own.append(hole_fp(f"MB{i + 1}", "bite", x, y, [f'(pad "" np_thru_hole circle (at 0 0) (size {BITE} {BITE}) (drill {BITE}) (layers "*.Mask") {uid(f"mb{i}")})']))
    t, f, k = nm(TOOL_IN), nm(FID_IN), nm(TOOL_X)
    for i, (x, y) in enumerate(((x0 + k, y0 + t), (x1 - k, y0 + t), (x0 + k, y1 - t), (x1 - k, y1 - t))):
        own.append(hole_fp(f"TH{i + 1}", "tooling", x, y, [f'(pad "" np_thru_hole circle (at 0 0) (size {TOOL} {TOOL}) (drill {TOOL}) (layers "*.Mask") {uid(f"th{i}")})']))
    # four fiducials on both sides, in the corners; one stands 10 mm further in, so a panel turned by 180 degrees is seen
    for i, (x, y) in enumerate(((x0 + f, y0 + f), (x1 - f - nm(10), y0 + f), (x0 + f, y1 - f), (x1 - f, y1 - f))):
        own.append(hole_fp(f"FID{i + 1}", "fiducial", x, y, [
            f'(pad "" smd circle (at 0 0) (size {FID} {FID}) (layers "{s}.Cu" "{s}.Mask") (solder_mask_margin {(FID_MASK - FID) / 2}) (clearance {(FID_MASK - FID) / 2}) {uid(f"f{i}{s}")})' for s in "FB"]))
    head = [t for k, t in blocks("left") if k in ("version", "generator", "generator_version", "general", "layers", "setup")]
    head.insert(4, '\t(paper "A3")')
    tx, ty = fmt((x0 + x1) // 2), fmt(y1 - nm(RAIL / 2))
    own.append(f'\t(gr_text "keyboard rev 9.1   left + numpad   1 panel = 1 left + 1 numpad" (at {tx} {ty}) (layer "F.SilkS") {uid("t")} (effects (font (size 1.5 1.5) (thickness 0.2))))')
    x = {"left": p["box"][0] + nm(70), "numpad": p["box"][2] - nm(50)}
    for n in BOARDS:                                            # both boards have an R1: the order files say which one they mean
        for side, just in (("F", ""), ("B", " (justify mirror)")):
            own.append(f'\t(gr_text "{n}: {PREFIX[n]}R1, {PREFIX[n]}C1 ... in the order files" (at {fmt(x[n])} {ty}) (layer "{side}.Fab") {uid(n + side)} '
                       f'(effects (font (size 1.5 1.5) (thickness 0.2)){just}))')
    body = [i for n in BOARDS for i in moved(n, *p["off"][n])]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{NAME}.kicad_pcb").write_text("(kicad_pcb\n" + "\n".join(head + body + own) + "\n\t(embedded_fonts no)\n)\n")
    pro = json.loads((ROOT / "hardware" / "left" / "left.kicad_pro").read_text())
    pro["meta"]["filename"] = f"{NAME}.kicad_pro"
    pro["net_settings"]["netclass_patterns"] = [{"netclass": c["netclass"], "pattern": q + c["pattern"]}
                                                for c in pro["net_settings"]["netclass_patterns"] for q in PREFIX.values()]
    pro["board"]["design_settings"]["rule_severities"]["lib_footprint_issues"] = "ignore"     # checked on the boards themselves
    (OUT / f"{NAME}.kicad_pro").write_text(json.dumps(pro, indent=2) + "\n")
    (OUT / f"{NAME}.kicad_dru").write_text((ROOT / "hardware" / "left" / "left.kicad_dru").read_text() + f"""# The panel's own (tools/pcb_panel.py)
(rule "break-off holes"
  (condition "A.memberOfFootprint('MB*') && B.memberOfFootprint('MB*')")
  (constraint hole_to_hole (min {PITCH - BITE - 0.01:.2f}mm)))
""")


# ---- checks -------------------------------------------------------------------------------------------------------
LAYERS = ("F.Cu", "B.Cu", "F.Mask", "B.Mask", "F.Paste", "B.Paste", "F.SilkS", "B.SilkS", "Edge.Cuts")


def gerber(path, dx, dy):
    """Every object of a Gerber file as plotted: (polarity, tool, kind, points, arc centres), moved; a Counter."""
    out, macros, ap, pol = Counter(), {}, {}, "D"
    tool = x = y = None
    mode, region, contour = "G01", False, []
    sx, sy = dx, -dy                                            # Gerber's Y points up
    text = path.read_text()
    for m in re.finditer(r"%([^%]*)%|([^*%]+)\*", text):
        if m.group(1) is not None:
            c = m.group(1).strip()
            if c.startswith("AM"):
                name, body = c[2:].split("*", 1)
                macros[name.strip()] = re.sub(r"\s+", "", "*".join(q for q in body.split("*") if not q.strip().startswith("0 ")))
            elif c.startswith("ADD"):
                d, shape, par = re.match(r"ADD(\d+)([^,*]+),?([^*]*)\*", c).groups()
                ap[int(d)] = (macros.get(shape, shape), par)
            elif c.startswith("LP"):
                pol = c[2]
            elif not c.startswith(("T", "FSLAX46Y46", "MOMM")):
                sys.exit(f"{path.name}: unknown Gerber command {c[:40]}")
            continue
        c = m.group(2).strip()
        if c.startswith("G04") or c in ("M02", ""):
            continue
        if c in ("G36", "G37"):
            if c == "G37" and contour:
                out[(pol, "region", tuple(contour))] += 1
            region, contour = c == "G36", []
            continue
        if c in ("G01", "G02", "G03", "G74", "G75"):
            mode = c if c in ("G01", "G02", "G03") else mode
            continue
        q = re.fullmatch(r"D(\d\d+)", c)
        if q:
            tool = int(q.group(1))
            continue
        q = re.fullmatch(r"(?:X(-?\d+))?(?:Y(-?\d+))?(?:I(-?\d+))?(?:J(-?\d+))?D0([123])", c)
        if not q:
            sys.exit(f"{path.name}: cannot read {c[:60]}")
        nx = int(q.group(1)) + sx if q.group(1) else x
        ny = int(q.group(2)) + sy if q.group(2) else y
        ij = (mode, q.group(3), q.group(4)) if mode != "G01" else ()
        op_ = q.group(5)
        if region:
            if op_ == "2" and contour:
                out[(pol, "region", tuple(contour))] += 1
                contour = []
            contour.append((nx, ny) + ij)
        elif op_ == "1":
            out[(pol, ap[tool], ((x, y), (nx, ny) + ij))] += 1
        elif op_ == "3":
            out[(pol, ap[tool], ((nx, ny),))] += 1
        x, y = nx, ny
    return out


def drill(path, dx, dy):
    out, dia, size = Counter(), {}, None
    for ln in path.read_text().split("\n"):
        q = re.fullmatch(r"T(\d+)C([\d.]+)", ln)
        if q:
            dia[q.group(1)] = float(q.group(2))
        elif re.fullmatch(r"T\d+", ln):
            size = dia.get(ln[1:])
        elif ln.startswith("X"):
            c = [nm(float(v)) for v in re.findall(r"[XY](-?[\d.]+)", ln)]
            out[("D", (path.stem.rsplit("-", 1)[1], size), tuple((a + dx, b - dy) for a, b in zip(c[::2], c[1::2])))] += 1
    return out


def plots(pcb, work, dx=0, dy=0):
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    for a in (["gerbers", "--layers", ",".join(LAYERS), "--subtract-soldermask"],
              ["drill", "--format", "excellon", "--excellon-units", "mm", "--excellon-separate-th", "--drill-origin", "absolute"]):
        q = subprocess.run([CLI, "pcb", "export", a[0], "--output", f"{work}/", *a[1:], str(pcb)], capture_output=True, text=True)
        if q.returncode:
            sys.exit(q.stdout + q.stderr)
    res = {}
    for f in sorted(work.iterdir()):
        key = f.stem[len(pcb.stem) + 1:]
        if f.suffix != ".gbrjob":
            res[key] = drill(f, dx, dy) if f.suffix == ".drl" else gerber(f, dx, dy)
    shutil.rmtree(work)
    return res


def area(ps):
    return ps.Area() / 1e12                                     # mm2


def check(p):
    bad = []

    def say(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            bad.append(text)

    pcb = OUT / f"{NAME}.kicad_pcb"
    # 1. object by object
    want = {}
    for n in BOARDS:
        for k, c in plots(ROOT / "hardware" / n / f"{n}.kicad_pcb", OUT / "cmp", *p["off"][n]).items():
            want.setdefault(k, Counter()).update(c)
    got = plots(pcb, OUT / "cmp")
    both = op(p["boards"]["left"], p["boards"]["numpad"], "+")
    inner = grow(both, -nm(0.001))
    say(set(got) == set(want), f"files compared: {', '.join(sorted(got))}")
    for k in sorted(want):
        gone, new = want[k] - got.get(k, Counter()), got.get(k, Counter()) - want[k]
        slack = 2 if "Silk" in k else 1000 if k.endswith("PTH") else 0      # nm: text strokes round to 1 nm, drill files to 1 um
        for o in list(gone) if slack else ():
            for q in new:
                if new[q] and q[:2] == o[:2] and len(q[2]) == len(o[2]) and all(
                        abs(u[0] - v[0]) <= slack and abs(u[1] - v[1]) <= slack for u, v in zip(q[2], o[2])):
                    n_ = min(new[q], gone[o])
                    gone[o] -= n_
                    new[q] -= n_
                    if not gone[o]:
                        break
        ng, nn = sum(gone.values()), sum(new.values())
        on_board = lambda c: sum(v for o, v in c.items() if any(inner.Contains(pcbnew.VECTOR2I(q[0], -q[1])) for q in o[2]))
        if k == "Edge_Cuts":                                    # the boards' outlines (8 pieces each) are cut up by tabs; the windows stay
            say(ng <= 16 and not on_board(gone) and not on_board(new), f"{k}: {sum(want[k].values()) - ng} pieces the same, among them every window; {ng} pieces of the two outlines drawn again with the tabs")
            continue
        inside = on_board(new)
        say(ng == 0 and inside == 0, f"{k}: {sum(want[k].values())} objects of the boards, {ng} missing or changed; {nn} more, {inside} of them on a board")
    # 2. the outlines, read back from the file
    b = pcbnew.LoadBoard(str(pcb))
    b.GetDesignSettings().m_MaxError = 100
    real = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(real, False)
    say(real.OutlineCount() == 1, f"the panel is one piece ({real.OutlineCount()})")
    for n in BOARDS:
        src = pcbnew.SHAPE_POLY_SET()
        p["src"][n].GetBoardPolygonOutlines(src, False)
        src.Move(pcbnew.VECTOR2I(*p["off"][n]))
        d = area(op(src, real, "-")) + area(op(op(real, p["boards"][n], "&"), src, "-"))
        say(d < 0.001, f"{n}: board and its windows inside the outline as in hardware/{n} (difference {d:.5f} mm2)")
    ring = op(op(grow(both, nm(GAP) - nm(0.1)), both, "-"), real, "&")
    for t in p["zones"]:
        ring = op(ring, t, "-")
    say(area(ring) < 0.001, f"outlines milled free everywhere but at the {len(TABS)} tabs (left over {area(ring):.5f} mm2)")
    # 3. break-off holes against the boards
    worst = {"outline": (9e9, ""), "copper": (9e9, ""), "part": (9e9, ""), "ROW5": (9e9, "")}

    def note(k, d, what):
        if d < worst[k][0]:
            worst[k] = (d, what)

    def dist(ps, pt):
        return 0 if ps.Contains(pt) else math.sqrt(ps.SquaredDistance(pt, False)) / 1e6

    for n in BOARDS:
        src, (ox, oy) = p["src"][n], p["off"][n]
        pts = [pcbnew.VECTOR2I(x - ox, y - oy) for x, y, m in p["bites"] if m == n]
        own = pcbnew.SHAPE_POLY_SET(p["boards"][n])
        own.Move(pcbnew.VECTOR2I(-ox, -oy))
        polys = [("copper", z.GetFilledPolysList(l), f"{n} pour {z.GetNetname()}") for z in src.Zones() if not z.GetIsRuleArea()
                 for l in (pcbnew.F_Cu, pcbnew.B_Cu) if z.IsOnLayer(l)]
        for f in src.GetFootprints():
            for l in (pcbnew.F_Cu, pcbnew.B_Cu):
                c = f.GetCourtyard(l)
                if c.OutlineCount() and not f.GetReference().startswith("H") and f.GetReference() not in ("J1", "J2"):     # pin headers: by hand, after breaking
                    polys.append(("part", c, f"{n} {f.GetReference()}"))
                for pad in f.Pads():
                    if pad.IsOnLayer(l):
                        q = pcbnew.SHAPE_POLY_SET()
                        pad.TransformShapeToPolygon(q, l, 0, 1000, pcbnew.ERROR_INSIDE)
                        polys.append(("copper", q, f"{n} {f.GetReference()}"))
        for pt in pts:
            note("outline", dist(own, pt) - BITE / 2, n)
            for k, q, what in polys:
                if q.OutlineCount():
                    note(k, dist(q, pt) - BITE / 2, what)
            for t in src.GetTracks():
                via = t.Type() == pcbnew.PCB_VIA_T
                w = (t.GetWidth(pcbnew.F_Cu) if via else t.GetWidth()) / 2e6
                a, e = t.GetStart(), t.GetEnd()
                L = (e.x - a.x) ** 2 + (e.y - a.y) ** 2
                u = 0 if L == 0 else max(0, min(1, ((pt.x - a.x) * (e.x - a.x) + (pt.y - a.y) * (e.y - a.y)) / L))
                d = math.hypot(pt.x - a.x - u * (e.x - a.x), pt.y - a.y - u * (e.y - a.y)) / 1e6 - w - BITE / 2
                note("copper", d, f"{n} {t.GetNetname()}")
                if t.GetNetname().endswith("ROW5"):
                    note("ROW5", d, n)
    for k, least in (("outline", -0.001), ("copper", 0.25), ("part", 2.5), ("ROW5", 2.0)):
        d, what = worst[k]
        say(d >= least, f"break-off holes to {k}: {d:.2f} mm ({what}), {max(least, 0):.2f} or more wanted")
    # 4. the mouths: a window MOUTH_W wide in front of each, down to the rail
    for n in BOARDS:
        left_in = area(op(real, grow(p["mouths"][n], -nm(1.01)), "&"))
        say(left_in < 0.001, f"{n}: {MOUTH_W:.0f} mm wide and {p['deep'][n]:.1f} mm deep in front of the USB-C mouth is open ({left_in:.5f} mm2 in it)")
    # 5. size, DRC
    x0, y0, x1, y1 = p["box"]
    w, h = (x1 - x0) / 1e6, (y1 - y0) / 1e6
    say(max(w, h) <= MAX, f"panel {w:.2f} x {h:.2f} mm, {MAX:.0f} x {MAX:.0f} at most")
    rep = OUT / "drc.json"
    subprocess.run([CLI, "pcb", "drc", "--severity-all", "--format", "json", "-o", str(rep), str(pcb)], capture_output=True)
    d = json.loads(rep.read_text())
    say(not d["violations"] and not d["unconnected_items"], f"DRC: {len(d['violations'])} violations, {len(d['unconnected_items'])} open")
    return bad


def main():
    p = plan()
    write(p)
    print(f"{OUT / NAME}.kicad_pcb: numpad moved by {p['off']['numpad'][0] / 1e6:g}, {p['off']['numpad'][1] / 1e6:g} mm")
    # what tools/fab.py needs to make the panel's placement file from the boards' own
    (OUT / "panel.json").write_text(json.dumps({"boards": {n: {"dx": p["off"][n][0] / 1e6, "dy": p["off"][n][1] / 1e6, "prefix": PREFIX[n]} for n in BOARDS},
                                                "size": [(p["box"][2] - p["box"][0]) / 1e6, (p["box"][3] - p["box"][1]) / 1e6], "tabs": len(TABS)}, indent=1) + "\n")
    bad = check(p)
    print("panel: all checks passed" if not bad else f"panel: {len(bad)} CHECKS FAILED")
    return bool(bad)


if __name__ == "__main__":
    import wx
    _app = wx.App(False)
    code = main()
    sys.stdout.flush()
    os._exit(code)
