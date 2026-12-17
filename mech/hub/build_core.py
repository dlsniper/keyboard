"""Hub tower, core section: shell, flat lid and the radio pod on hub-core (M3 session 5; pod on hub-core's own bay header since
2026-12-17, when the carrier board hub-radio was merged into hub-core).

  /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd mech/hub/run_core.py
  output: build/mech/hub/core/ (STL as printed, report.txt); GUI document "hub_core"

Numbers: mech/hub/hub_geom.py. The section model of the whole stack stays mech/hub/build_hub.py.

Shell (rev 8's seam concept, redrawn for the 114 mm tower): the core section is a ring of wall from SPLIT under the
core board (screwed seam to the connector section: bosses with through holes at the board's four screws) up to the lid
seam, LID_SEAM above the board's top. The lip stands on a 1.4 mm band of the wall (rev 8's lip had nothing under it).
Lid magnets: two shelves on the rear wall behind the core board, each on a 45 degree wedge (FDM).

Radio: the pod stands front left, level with the Pico, so the one flat lid serves a hub with and without it (until
2026-12-17: carrier on the expansion header, pod above the Pico, a lid 8 mm deeper, a wall shelf and a nut sleeve).
It is held by its bay header and two printed posts (pod-post, print two) with an M2 insert in each end: M2 x 6 from below
through hub-core, M2 x 6 from above through the pod. Its far end (32 mm past the screws, in front of hub-core's front
edge) rests on a horn on the west wall.
"""
import math
import os
import sys

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else "/Users/florin/projects/personal/keyboard/mech/hub"
sys.path.insert(0, HERE)
import hub_geom as g  # noqa: E402

V = App.Vector
OUT = os.path.join(HERE, "..", "..", "build", "mech", "hub", "core")
N_BATT = 2
XO, XI = g.OUTSIDE / 2, g.OUTSIDE / 2 - g.WALL
YF, YR = g.FRONT_Y + g.WALL, g.REAR_Y - g.WALL          # inner faces of the front and rear walls
ZC = g.levels(N_BATT)["core"]
ZT = ZC + g.T_PCB                                        # core board top: the heights below are measured from it
BAND = g.LIP_T + g.LIP_CLR                               # 1.4: wall band that carries the lip
SHELF_T = g.SKIN + g.MAGNET[2] + 0.4 + g.SHELF_FLOOR     # 3.6
SHELF_D = g.MAGNET[1] + 2 * g.POCKET_CLR + 0.4           # 11.0
SHELF_L = g.MAGNET[0] + 2 * g.POCKET_CLR + 2.4           # 23.0
Z_POD = ZT + g.BAY_GAP                                   # pod underside
Z_NEED = Z_POD + g.T_PCB + g.POD_TOP + g.RADIO_AIR       # roof underside with the radio
COL = dict(shell=(0.8, 0.8, 0.85), lid=(0.55, 0.6, 0.8), loose=(0.9, 0.5, 0.1), board=(0.1, 0.45, 0.2), part=(0.25, 0.25, 0.28),
           pod=(0.95, 0.75, 0.1), magnet=(0.7, 0.1, 0.1))


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl(d, x, y, z0, z1):
    return Part.makeCylinder(d / 2, z1 - z0, V(x, y, z0))


def prism_xz(pts, y0, y1):
    return Part.Face(Part.makePolygon([V(x, y0, z) for x, z in pts + pts[:1]])).extrude(V(0, y1 - y0, 0))


def prism_yz(pts, x0, x1):
    return Part.Face(Part.makePolygon([V(x0, y, z) for y, z in pts + pts[:1]])).extrude(V(x1 - x0, 0, 0))


def prism_xy(pts, z0, z1):
    return Part.Face(Part.makePolygon([V(x, y, z0) for x, y in pts + pts[:1]])).extrude(V(0, 0, z1 - z0))


def hexagon(af, x, y, z0, z1):
    r = af / 2 / math.cos(math.radians(30))
    return prism_xy([(x + r * math.cos(math.radians(60 * i)), y + r * math.sin(math.radians(60 * i))) for i in range(6)], z0, z1)


def fuse(shapes):
    s = shapes[0]
    for o in shapes[1:]:
        s = s.fuse(o)
    return s


def tube(z0, z1):
    """Shell wall from z0 to z1; its outside is chamfered by g.GRIP at both ends, so every seam shows a V groove to
    pull a section off by (and the base and the lid's roof lose their sharp edge)."""
    def ring(i, z):
        p = [V(-XO + i, g.FRONT_Y + i, z), V(XO - i, g.FRONT_Y + i, z), V(XO - i, g.REAR_Y - i, z), V(-XO + i, g.REAR_Y - i, z)]
        return Part.makePolygon(p + p[:1])
    k = g.GRIP
    outer = Part.makeLoft([ring(k, z0), ring(0, z0 + k), ring(0, z1 - k), ring(k, z1)], True, True)
    return outer.cut(box(-XI, XI, YF, YR, z0 - 1, z1 + 1))


def rect(i, z):
    p = [V(-XI + i, YF + i, z), V(XI - i, YF + i, z), V(XI - i, YR - i, z), V(-XI + i, YR - i, z)]
    return Part.makePolygon(p + p[:1])


def seam_top(z, gaps):
    """Lower side of a magnet seam at z: band on the wall (chamfered underneath), lip, key, rear shelves on wedges.
    Returns (solid to add, pockets to cut, magnets)."""
    band = box(-XI, XI, YF, YR, z - 4 - BAND, z).cut(Part.makeLoft([rect(0, z - 4 - BAND), rect(BAND, z - 4)], True))
    band = band.cut(box(-XI + BAND, XI - BAND, YF + BAND, YR - BAND, z - 4.01, z + 1))
    c = g.LIP_CLR
    lip = box(-XI + c, XI - c, YF + c, YR - c, z, z + g.LIP_H).cut(box(-XI + BAND, XI - BAND, YF + BAND, YR - BAND, z - 1, z + 3))
    lip = lip.fuse(box(g.KEY_X - g.KEY_W / 2, g.KEY_X + g.KEY_W / 2, YF + c - g.KEY_D, YF + c, z, z + g.LIP_H))
    add, pockets, magnets = [band, lip], [], []
    for cx in g.SHELF_X:
        x0, x1 = cx - SHELF_L / 2, cx + SHELF_L / 2
        add.append(box(x0, x1, YR - SHELF_D, YR, z - SHELF_T, z))
        add.append(prism_yz([(YR, z - SHELF_T), (YR - SHELF_D, z - SHELF_T), (YR, z - SHELF_T - SHELF_D)], x0, x1))
        gaps = gaps + [box(x0 - 0.3, x1 + 0.3, YR - 3, YR + 1, z, z + 5)]          # the upper shelf comes down to the seam
        zp = z - g.SKIN - g.MAGNET[2] - 0.4
        pockets.append(box(cx - g.MAGNET[0] / 2 - g.POCKET_CLR, cx + g.MAGNET[0] / 2 + g.POCKET_CLR, YR - SHELF_D - 1, YR - 0.4, zp, z - g.SKIN))
        magnets.append(box(cx - g.MAGNET[0] / 2, cx + g.MAGNET[0] / 2, YR - 0.7 - g.MAGNET[1], YR - 0.7, z - g.SKIN - g.MAGNET[2], z - g.SKIN))
    s = fuse(add)
    for q in gaps:
        s = s.cut(q)
    return s, pockets, magnets


def seam_bottom(z, z_fill):
    """Upper side of a magnet seam at z: key notch (to cut), rear shelves, filled up to z_fill where that is nearer than
    a 45 degree wedge (lids are printed roof down). Returns (solid to add, cuts, magnets)."""
    c = g.LIP_CLR
    cuts = [box(g.KEY_X - g.KEY_W / 2 - g.KEY_CLR, g.KEY_X + g.KEY_W / 2 + g.KEY_CLR, YF + c - g.KEY_D - g.KEY_CLR, YF + 0.1, z - 1, z + g.LIP_H + g.KEY_CLR)]
    add, magnets = [], []
    for cx in g.SHELF_X:
        x0, x1 = cx - SHELF_L / 2, cx + SHELF_L / 2
        add.append(box(x0, x1, YR - SHELF_D, YR, z, z + SHELF_T))
        w = prism_yz([(YR, z + SHELF_T), (YR - SHELF_D, z + SHELF_T), (YR, z + SHELF_T + SHELF_D)], x0, x1)
        add.append(w.common(box(x0, x1, YR - SHELF_D, YR, z, z_fill)))
        cuts.append(box(cx - g.MAGNET[0] / 2 - g.POCKET_CLR, cx + g.MAGNET[0] / 2 + g.POCKET_CLR, YR - SHELF_D - 1, YR - 0.4, z + g.SKIN, z + g.SKIN + g.MAGNET[2] + 0.4))
        magnets.append(box(cx - g.MAGNET[0] / 2, cx + g.MAGNET[0] / 2, YR - 0.7 - g.MAGNET[1], YR - 0.7, z + g.SKIN, z + g.SKIN + g.MAGNET[2]))
    return fuse(add), cuts, magnets


def lid(z, rim):
    s = box(-XO, XO, g.FRONT_Y, g.REAR_Y, z, z + rim + g.LID_ROOF).cut(box(-XI, XI, YF, YR, z - 1, z + rim))
    add, cuts, magnets = seam_bottom(z, z + rim + 0.1)
    s = s.fuse(add)
    for q in cuts:
        s = s.cut(q)
    return s.removeSplitter(), magnets


def H(a, t):
    return g.POD_XY[0] - a, g.POD_XY[1] - t


def pod_post():
    """Printed post under a pod screw: an insert hole in each end."""
    d, depth = g.INSERT
    return cyl(g.POST_D, 0, 0, 0, g.BAY_GAP).cut(cyl(d, 0, 0, -1, depth)).cut(cyl(d, 0, 0, g.BAY_GAP - depth, g.BAY_GAP + 1))


def build(radio=True):
    """Returns parts {name: shape}, refs {name: (shape, colour)}, report lines."""
    parts, refs, rep = {}, {}, []
    z0 = ZC - g.SPLIT
    z1 = ZT + g.LID_SEAM
    px0, px1 = H(g.POD_A, 0)[0], H(-g.POD_A, 0)[0]     # pod west / east edge
    py0, py1 = H(0, g.POD_T[1])[1], H(0, g.POD_T[0])[1]  # pod front end (its rear edge) / rear end in the tower
    # ---- core section
    top, pockets, magnets = seam_top(z1, [])
    sec = tube(z0, z1).fuse(top)
    cuts = list(pockets)
    c = g.LIP_CLR
    # screwed seam to the connector section (M3 session 6): a rabbet in the wall's inner half takes that section's lip (hub-conn fills
    # the tower, so nothing may stand inside the wall there); the rabbet is left out over the key's width (rib in a gap of the lip)
    ri = g.RAB_T + g.RAB_CLR
    zr = z0 + g.RAB_H + g.RAB_CLR
    rab = box(-XI - ri, XI + ri, YF - ri, YR + ri, z0 - 1, zr).fuse(Part.makeLoft([rect(-ri, zr), rect(0, zr + ri)], True))   # 45 degrees above: printable
    rab = rab.cut(box(-XI, XI, YF, YR, z0 - 2, z0 + 5))
    cuts.append(rab.cut(box(g.KEY_X - g.KEY_W / 2, g.KEY_X + g.KEY_W / 2, YF - 2, YF + 1, z0 - 2, z0 + 5)))
    for x, y in g.CORE_XY:                              # bosses under the board, fused to the side wall; the screw passes through
        sx = 1 if x > 0 else -1
        sec = sec.fuse(cyl(g.BOSS_D, x, y, z0, ZC)).fuse(box(min(x, sx * (XI + 0.5)), max(x, sx * (XI + 0.5)), y - g.BOSS_D / 2, y + g.BOSS_D / 2, z0, ZC))
        cuts.append(cyl(g.M2_CLEAR, x, y, z0 - 1, ZC + 1))
    buttons = []                                        # none since cost session B: the front wall is plain
    # ---- reference solids
    px, py = g.PICO_XY
    zp = ZT + g.PICO_UNDER
    ex, ey = g.EXP_XY
    sx_, sy_ = g.STACK_XY
    refs["core_board"] = (box(-g.BOARD / 2, g.BOARD / 2, g.CORE_FRONT_Y, g.BOARD / 2, ZC, ZT), "board")
    refs["core_parts"] = (Part.makeCompound(buttons + [
        box(sx_ - 32.0, sx_ + 32.0, sy_ - g.ESQ_W / 2, sy_ + g.ESQ_W / 2, ZT, ZT + g.ESQ_BODY_H),
        box(px - 25.4, px + 25.4, py + 8.89 - 1.27, py + 8.89 + 1.27, ZT, zp), box(px - 25.4, px + 25.4, py - 8.89 - 1.27, py - 8.89 + 1.27, ZT, zp),
        box(ex - 6.35, ex + 6.35, ey - 2.54, ey + 2.54, ZT, ZT + 8.5)]), "part")         # expansion header: holes only, its room kept
    refs["pico"] = (box(px - g.PICO[0] / 2, px + g.PICO[0] / 2, py - g.PICO[1] / 2, py + g.PICO[1] / 2, zp, zp + g.PICO[2] + 2.1), "board")
    hx0, hx1 = H(7.7, 0)[0], H(-7.7, 0)[0]
    hy0, hy1 = H(0, 9.6)[1], H(0, 4.4)[1]
    refs["bay_header"] = (box(hx0, hx1, hy0, hy1, ZT, ZT + 2.54 + 6.0), "part")                     # always fitted (pins 6 mm above the body)
    screws = [H(a, t) for a, t in g.BAY_SCREWS]                                                      # east, west
    if radio:
        zt_pod = Z_POD + g.T_PCB
        mx = H(7.0, 0)[0]
        pod = [box(px0, px1, py0, py1, Z_POD, zt_pod),
               box(hx0, hx1, hy0, hy1, ZT + 2.54, Z_POD),                                           # bay socket on the header's body
               box(mx - 5.3, mx + 5.3, py0 + 0.3, py0 + 0.3 + 15.6, zt_pod, zt_pod + 2.05),          # radio module, antenna end to the front
               box(H(-15.0 + 7.35, 0)[0], H(-15.0, 0)[0], H(0, g.POD_USB_T + 4.47)[1], H(0, g.POD_USB_T - 4.47)[1], zt_pod, zt_pod + g.POD_TOP),   # USB4105 (SMD) on the pod's west edge: mouth to the east in the tower
               box(H(-5.3, 0)[0], H(-11.7, 0)[0], H(0, g.POD_LEAD_T[1])[1], H(0, g.POD_LEAD_T[0])[1], zt_pod, zt_pod + 2.0)]
        for x, y in screws:
            pod[0] = pod[0].cut(cyl(2.2, x, y, Z_POD - 1, zt_pod + 1))
        refs["pod"] = (Part.makeCompound(pod), "pod")
        refs["pod_screws"] = (Part.makeCompound([cyl(3.8, x, y, zt_pod, zt_pod + 2.0) for x, y in screws]
                                                + [cyl(3.8, x, y, ZC - 2.0, ZC) for x, y in screws]), "part")   # M2 x 6 heads, above and below
        refs["pod_posts"] = (Part.makeCompound([pod_post().translated(V(x, y, ZT)) for x, y in screws]), "loose")
        refs["pod_plug"] = (box(px1 + 0.5, px1 + 35.0, H(0, g.POD_USB_T)[1] - g.PLUG_MOULD[0] / 2, H(0, g.POD_USB_T)[1] + g.PLUG_MOULD[0] / 2,
                                zt_pod + 1.6 - g.PLUG_MOULD[1] / 2, zt_pod + 1.6 + g.PLUG_MOULD[1] / 2), "loose")   # a cable in the service port, lid off
        parts["pod-post"] = pod_post().translated(V(*screws[0], ZT))
    # horn under the pod's west edge: in front of hub-core's front edge (the board drops in past it), behind the antenna area
    hy = (g.CORE_FRONT_Y - 9.0, g.CORE_FRONT_Y - 1.0)
    hx, zh = px0 + 3.0, Z_POD - 0.1
    sec = sec.fuse(prism_xz([(-XI - 0.01, zh), (hx, zh), (hx, zh - 2.0), (-XI - 0.01, zh - 2.0 - (XI + hx))], *hy))
    if radio:
        rep.append(f"pod: x {px0:.1f} .. {px1:.1f} ({px0 + XI:.2f} mm from the west wall), y {py0:.2f} .. {py1:.2f} ({py0 - YF:.2f} mm from the front wall), "
                   f"underside {Z_POD - ZT:.2f}, USB-C shell top {Z_POD + g.T_PCB + g.POD_TOP - ZT:.2f} above the core board; horn under its west edge y {hy[0]:.1f} .. {hy[1]:.1f}, {hx - px0:.1f} mm wide")
        rep.append(f"pod posts: {g.BAY_GAP:.2f} mm tall, {g.POST_D} mm, at ({screws[0][0]:.1f}, {screws[0][1]:.1f}) and ({screws[1][0]:.1f}, {screws[1][1]:.1f}), an M2 insert in each end; "
                   f"M2 x 6 from below and from above ({6.0 - g.T_PCB:.1f} mm in the insert)")
    for q in cuts:
        sec = sec.cut(q)
    parts["core-section"] = sec.removeSplitter()
    refs["magnets"] = (Part.makeCompound(magnets), "magnet")
    # ---- lid: one, with and without the radio
    parts["lid"], mg = lid(z1, g.LID_RIM)
    top_z = z1 + g.LID_RIM + g.LID_ROOF
    room = top_z - g.LID_ROOF - ZT
    need = Z_NEED - ZT
    rep.insert(0, f"radio {radio}: section {z0 - ZT:.1f} .. {z1 - ZT:.1f} from the core board's top ({z1 - z0:.1f} mm), "
               f"lid rim {g.LID_RIM:.1f} + roof {g.LID_ROOF:.1f}; room above the core board {room:.1f} mm, the pod needs {need:.1f}; tower top at {top_z:.1f} mm with {N_BATT} battery modules")
    if radio and need > room:
        rep.append(f"CLASH lid / pod: {need - room:.2f} mm short")
    return parts, refs, rep


def clashes(parts, refs):
    out = []
    names = list(parts) + list(refs)
    shp = {**parts, **{k: v[0] for k, v in refs.items()}}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a in refs and b in refs:
                continue
            if not shp[a].BoundBox.intersect(shp[b].BoundBox):
                continue
            v = shp[a].common(shp[b]).Volume
            if v > 0.05:
                out.append(f"CLASH {a} / {b}: {v:.2f} mm3")
    return out


def show(doc, prefix, parts, refs, dx=0.0):
    for k, s in list(parts.items()) + [(k, v[0]) for k, v in refs.items()]:
        o = doc.addObject("Part::Feature", (prefix + k).replace("-", "_"))
        s = s.copy()
        s.translate(V(dx, 0, 0))
        o.Shape = s
        if getattr(o, "ViewObject", None):
            col = refs[k][1] if k in refs else ("lid" if k == "lid" else "loose" if k == "pod-post" else "shell")
            o.ViewObject.ShapeColor = COL[col]
            o.ViewObject.Transparency = 70 if col == "lid" else 35 if col == "shell" else 0


def main():
    report = []
    os.makedirs(OUT, exist_ok=True)
    if App.listDocuments().get("hub_core"):
        App.closeDocument("hub_core")
    doc = App.newDocument("hub_core")
    parts, refs, rep = build()
    real = {k: v for k, v in refs.items() if k not in ("pod_plug", "pod_posts")}      # the plug only with the lid off; posts stand on the board
    bad = clashes(parts, real) + [l for l in rep if l.startswith("CLASH")]
    bad += clashes({"pod_posts": refs["pod_posts"][0], "pod_plug": refs["pod_plug"][0]}, {k: v for k, v in refs.items() if k in ("core_parts", "pico", "bay_header", "core_board")})
    wired, wrefs, wrep = build(radio=False)
    bad += ["wired: " + b for b in clashes(wired, wrefs)]
    show(doc, "", {k: v for k, v in parts.items() if k != "pod-post"}, {k: v for k, v in refs.items() if k != "pod_plug"})
    doc.recompute()
    report += rep + wrep[:1] + bad
    for k, s in parts.items():
        s = s.copy()
        if k == "lid":
            s.rotate(V(0, g.AXIS_Y, s.BoundBox.ZMax), V(1, 0, 0), 180)     # printed roof down
        s.translate(V(0, 0, -s.BoundBox.ZMin))
        s.exportStl(os.path.join(OUT, k + ".stl"))
        bb = s.BoundBox
        report.append(f"  {k}.stl: {bb.XLength:.1f} x {bb.YLength:.1f} x {bb.ZLength:.1f} mm, {s.Volume / 1000:.1f} cm3" + (" (print two)" if k == "pod-post" else ""))
    for old in ("lid-radio.stl", "carrier-sleeve.stl", "options.txt"):                # parts that are gone
        if os.path.exists(os.path.join(OUT, old)):
            os.remove(os.path.join(OUT, old))
    report.append(f"{len(bad)} clashes")
    for line in report:
        App.Console.PrintMessage(line + "\n")
    open(os.path.join(OUT, "report.txt"), "w").write("\n".join(report) + "\n")


if globals().get("__name__") != "build_core":       # build_tower.py imports this file for its helpers and build()
    main()
