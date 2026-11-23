# Joint D on the real boards: posts, notches and hub-conn's own screws over the courtyards of hub-conn and hub-core as
# they are routed today, and the Pico where it was and 13 mm east (decided: as drawn, Pico 13 mm east). Run in the FreeCAD GUI (MCP execute_python_file) for
# the options question of 2026-11-23. Courtyards: build/mech/hub/joint_place.json (written with KiCad's Python from the
# two boards, hub frame). Builds the tower first (document "hub_tower"), then adds objects named Q_*.
import json, math, os, sys
import FreeCAD as App, FreeCADGui as Gui, Part
REPO = "/Users/florin/projects/personal/keyboard"
os.chdir(REPO)
for m in ("hub_geom", "build_core"):
    sys.modules.pop(m, None)
exec(open(REPO + "/mech/hub/build_tower.py").read(), {"__name__": "tower", "__file__": REPO + "/mech/hub/build_tower.py"})
sys.path.insert(0, REPO + "/mech/hub")
import hub_geom as g
V = App.Vector
doc = App.getDocument("hub_tower")
LV = g.levels(2)
ZB, ZC = LV["conn"] + g.T_PCB, LV["core"] + g.T_PCB           # top faces
ZA = ZC + g.PICO_UNDER + g.PICO[2]                            # Pico top
data = json.load(open(REPO + "/build/mech/hub/joint_place.json"))
PICO_EAST = float(os.environ.get("PICO_EAST", "13"))            # user chose 13 mm; the tower drawn is the decided one


def put(name, shapes, col, tr=0):
    o = doc.addObject("Part::Feature", name)
    o.Shape = Part.makeCompound(shapes)
    o.ViewObject.ShapeColor = col
    o.ViewObject.Transparency = tr
    return o


box = lambda x0, y0, x1, y1, z0, z1: Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))
cyl = lambda d, x, y, z0, z1: Part.makeCylinder(d / 2, z1 - z0, V(x, y, z0))
ring = lambda d, x, y, z: cyl(d, x, y, z, z + 0.15).cut(cyl(d - 0.5, x, y, z - 1, z + 1))
put("Q_hub_conn_courtyards", [box(l, b, r, t, ZB, ZB + 1.0) for ref, l, b, r, t, back in data["hub-conn"] if not ref.startswith("H")], (0.9, 0.8, 0.2), 30)
put("Q_hub_core_courtyards", [box(l, b, r, t, ZC, ZC + 1.0) for ref, l, b, r, t, back in data["hub-core"] if not ref.startswith(("H", "A"))], (0.9, 0.8, 0.2), 30)
put("Q_old_holes_both_boards", [ring(7.0, x, y, ZB) for x, y in g.MOUNT_XY] + [ring(7.0, x, y, ZC) for x, y in g.MOUNT_XY], (0.5, 0.5, 0.5))
put("Q_posts_core_screws_7mm", [ring(7.0, x, y, ZC) for x, y in g.CORE_XY], (0.9, 0.1, 0.1))
put("Q_hub_conn_own_screws_7mm", [ring(7.0, x, y, ZB) for x, y in g.CONN_XY], (0.1, 0.3, 0.9))
px, py = -10.0, 6.0                                            # the Pico before the move
ant = lambda dx: box(px - 25.5 + dx, py - 8.89, px - 19.0 + dx, py + 8.89, ZA - 1.0, ZA)
put("Q_antenna_today", [ant(0)], (0.9, 0.1, 0.1))
put("Q_pico_moved_east", [box(px - 25.5 + PICO_EAST, py - 10.5, px + 25.5 + PICO_EAST, py + 10.5, ZA - 1.0, ZA + 0.2)], (0.1, 0.7, 0.2), 60)
put("Q_antenna_moved_east", [ant(PICO_EAST)], (0.1, 0.7, 0.2))
# where a screw head (2 mm above the core board) is 20 mm from the antenna: plan distance r from the antenna's rectangle
r = math.sqrt(20.0 ** 2 - (ZA - ZC - 2.0) ** 2)
for name, dx, col in (("Q_keep20_today", 0.0, (0.9, 0.1, 0.1)), ("Q_keep20_moved_east", PICO_EAST, (0.1, 0.7, 0.2))):
    x0, x1, y0, y1 = px - 25.5 + dx, px - 19.0 + dx, py - 8.89, py + 8.89
    f = Part.makeFace(Part.makePolygon([V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0), V(x0, y0, 0)]))
    out = f.makeOffset2D(r + 2.5)                                # + half of the hole's 5 mm box, as tools/antenna_clear.py measures
    w = out.OuterWire.copy(); w.translate(V(0, 0, ZC + 2.0))
    o = doc.addObject("Part::Feature", name); o.Shape = w; o.ViewObject.LineColor = col; o.ViewObject.LineWidth = 3
for n in ("lid", "core_section", "core_pod", "core_carrier", "carrier_sleeve"):
    for o in doc.Objects:
        if o.Name.startswith(n) and not o.Name.startswith("Q_"):
            o.ViewObject.Visibility = False
for o in doc.Objects:
    if o.Name.startswith(("seam_test", "base", "battery")):
        o.ViewObject.Visibility = False
doc.recompute()
v = Gui.getDocument("hub_tower").activeView()
v.viewTop(); v.fitAll()
print("ok", r, [o.Name for o in doc.Objects if not o.ViewObject.Visibility][:30])
