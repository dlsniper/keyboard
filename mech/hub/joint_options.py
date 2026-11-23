# Hub core / connector joint without hex standoffs: five candidates at one corner (east wall), side by side along X.
# Run in the FreeCAD GUI (MCP execute_python_file). Sketch for the options question of 2026-11-23 (user chose D); real numbers from mech/hub/hub_geom.py (levels relative to hub-conn's underside).
import FreeCAD as App, FreeCADGui as Gui, Part
V = App.Vector
if "hub_joint_options" in App.listDocuments():
    App.closeDocument("hub_joint_options")
doc = App.newDocument("hub_joint_options")
ZB, T, SEAM, CB = 0.0, 1.6, 9.6, 19.1          # hub-conn underside, board thickness, core seam, core board underside
SK, BOSS, U = 5.0, 6.5, 11.5                   # boss under hub-conn, boss diameter, screw axis from the wall's inner face
Y0, Y1, YO = -8.0, 22.0, 14.0                  # slice; hub-conn's own screw at YO
COL = {"conn": (0.55, 0.6, 0.7), "core": (0.85, 0.7, 0.5), "pcb": (0.1, 0.5, 0.2), "screw": (0.15, 0.15, 0.15), "brass": (0.85, 0.65, 0.1),
       "hex": (0.75, 0.75, 0.8)}


def put(name, shape, col, tr=0):
    o = doc.addObject("Part::Feature", name); o.Shape = shape; o.ViewObject.ShapeColor = COL[col]; o.ViewObject.Transparency = tr


def variant(k, name, x0):
    box = lambda u0, u1, y0, y1, z0, z1: Part.makeBox(u1 - u0, y1 - y0, z1 - z0, V(x0 - u1, y0, z0))     # u grows towards -x (east wall on the right)
    cyl = lambda d, u, y, z0, z1: Part.makeCylinder(d / 2, z1 - z0, V(x0 - u, y, z0))
    screw = lambda u, y, ztop, L: cyl(2.0, u, y, ztop - L, ztop).fuse(cyl(3.8, u, y, ztop, ztop + 2.0))
    own = k in "CDE"                           # hub-conn has screws of its own
    conn = [box(-2, 0, Y0, Y1, -SK, SEAM), cyl(BOSS, U, 0, -SK, ZB), box(0, U, -BOSS / 2, BOSS / 2, -SK, ZB)]
    core = [box(-2, 0, Y0, Y1, SEAM, CB + 12), cyl(BOSS, U, 0, SEAM, CB), box(0, U, -BOSS / 2, BOSS / 2, SEAM, CB)]
    pcb = box(1, 32, Y0, Y1, ZB, ZB + T)
    holes = [cyl(2.4, U, 0, -9, 40)]
    steel, brass = [], []
    if own:
        conn += [cyl(BOSS, U, YO, -SK, ZB), box(0, U, YO - BOSS / 2, YO + BOSS / 2, -SK, ZB)]
        steel.append(screw(U, YO, ZB + T, 6.0)); brass.append(cyl(3.2, U, YO, ZB - 4.0, ZB))
        holes.append(cyl(2.4, U, YO, -9, ZB + T + 1))
    if k == "A":                               # today: hex standoff M2 x 8 + 6, core screw M2 x 14
        put(name + "_standoff", Part.makeCylinder(2.31, 8.0, V(x0 - U, 0, ZB + T)).fuse(cyl(2.0, U, 0, ZB + T - 6.0, ZB + T)), "hex")
        steel.append(screw(U, 0, CB + T, 14.0)); brass.append(cyl(3.2, U, 0, ZB - 4.0, ZB))
    if k in "BC":                              # core boss runs on down to hub-conn (one piece with the core section), M2 x 25
        core.append(cyl(BOSS, U, 0, ZB + T, SEAM))
        steel.append(screw(U, 0, CB + T, 25.0)); brass.append(cyl(3.2, U, 0, ZB - 4.0, ZB))
    if k == "D":                               # the connector section's post comes up through a notch in hub-conn
        conn += [cyl(BOSS, U, 0, ZB, SEAM), box(0, U, -BOSS / 2, BOSS / 2, ZB, SEAM)]
        pcb = pcb.cut(box(0, U, -BOSS / 2 - 0.5, BOSS / 2 + 0.5, -1, 3)).cut(cyl(BOSS + 1.0, U, 0, -1, 3))
        steel.append(screw(U, 0, CB + T, 14.0)); brass.append(cyl(3.2, U, 0, SEAM - 4.0, SEAM))
        holes = holes[1:] + [cyl(2.4, U, 0, SEAM - 6, 40)]
    if k == "E":                               # threaded spacer soldered on hub-conn, 8 mm, at a place of its own
        brass.append(cyl(4.4, U, 0, ZB + T, SEAM)); steel.append(screw(U, 0, CB + T, 14.0))
        conn = conn[:1] + conn[3:]             # no boss under the spacer
        holes = [cyl(2.4, U, 0, SEAM - 0.01, 40), cyl(2.4, U, YO, -9, ZB + T + 1)]
    hs = holes[0]
    for h in holes[1:]:
        hs = hs.fuse(h)
    f = lambda l: l[0].multiFuse(l[1:]) if len(l) > 1 else l[0]
    put(name + "_connector_section", f(conn).cut(hs), "conn", 55)
    put(name + "_core_section", f(core).cut(hs), "core", 55)
    put(name + "_hub_conn", pcb.cut(hs) if k != "E" else pcb.cut(holes[1]), "pcb", 20)
    put(name + "_core_board", box(8, 32, Y0, Y1, CB, CB + T).cut(hs), "pcb", 20)
    put(name + "_screws", f(steel), "screw")
    put(name + "_inserts", f(brass), "brass")
    a = doc.addObject("App::Annotation", name + "_label"); a.LabelText = [name.replace("_", " ")]; a.Position = V(x0 - 30, Y0, CB + 16)
    a.ViewObject.FontSize = 14


names = ["A_today_hex_standoff", "B_long_screw_M2x25_core_pillar", "C_as_B_plus_own_screws_for_hub_conn", "D_post_through_notch_in_hub_conn",
         "E_soldered_spacer_on_hub_conn"]
for i, n in enumerate(names):
    variant(n[0], n, i * 50.0)
doc.recompute()
v = Gui.getDocument("hub_joint_options").activeView()
v.viewFront(); v.fitAll()
v.viewIsometric(); v.fitAll()
print("ok", len(doc.Objects))
