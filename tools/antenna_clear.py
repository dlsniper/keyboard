#!/usr/bin/env python3
"""Antenna distance (user, 2026-11-23): no switching converter, inductor, crystal / clock part or steel hardware
within KEEP mm (3D, across the boards of one shell) of an antenna, unless it is a listed, signed-off exception.

Covered: the hub (Pico 2 W on hub-core against hub-core, hub-conn and usb-port, which share one board frame; heights
from mech/hub/hub_geom.py) and the pod's own board (2D). NOT covered yet: pod-power under the pod (its place under
the antenna differs per shell, mech/case/pod_case.py) and the cells.

Run with KiCad's Python:
    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/antenna_clear.py [-v]
Exit 1 if a part that is not an exception is nearer than KEEP. Reads only.
"""
import math
import re
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "mech" / "hub"))
MM = pcbnew.ToMM
KEEP = 20.0
PCB_T = 1.6
CONVERTER = re.compile(r"TPS(55|54|56|61|62|63)\d")         # switching converters by value
HEIGHT = {"L_Coilcraft_XAL7070": 7.0, "L_Sunlord_MWSA0402S": 2.0}      # by footprint name start; others 1.0 mm
SCREW_HEAD = 2.0                                            # M2 socket head above the board
# (shell, board, reference): why it may stay. Only the user signs one off.
EXCEPTIONS = {
    ("pod", "pod", "Y1"): "32.768 kHz crystal at the module's pins 17/18 (pod session, 2026-11-23)",
}


def load(name):
    return pcbnew.LoadBoard(str(ROOT / "hardware" / name / f"{name}.kicad_pcb"))


def kind(fp):
    ref, name = fp.GetReference(), fp.GetFPID().GetUniStringLibItemName()
    if "MountingHole" in name:
        return "screw"
    if re.match(r"L\d", ref):
        return "inductor"
    if re.match(r"[YX]\d", ref):
        return "crystal"
    if CONVERTER.search(fp.GetValue()):
        return "converter"
    return None


def box(fp):
    yard = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    bb = yard.BBox() if yard.OutlineCount() else fp.GetBoundingBox(False)
    return MM(bb.GetLeft()), MM(bb.GetTop()), MM(bb.GetRight()), MM(bb.GetBottom())


def gap(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return math.hypot(dx, dy)


def pico_antenna(core):
    """The Pico W's antenna end: the last 6.5 mm of the board beyond pins 20 / 21 (board 51 mm, pin rows 48.26)."""
    a = core.FindFootprintByReference("A1")
    p1, p20, p21 = (a.FindPadByNumber(n).GetPosition() for n in ("1", "20", "21"))
    ux, uy = p20.x - p1.x, p20.y - p1.y
    n = math.hypot(ux, uy)
    ux, uy = ux / n, uy / n
    xs, ys = [], []
    for p in (p20, p21):
        for d in (1.37, 1.37 - 6.5):
            xs.append(MM(p.x) + ux * d)
            ys.append(MM(p.y) + uy * d)
    return min(xs), min(ys), max(xs), max(ys)


def scan(shell, ant, ant_z, boards, verbose):
    """boards: (name, board, z of its top face or None for 2D). Returns the count of parts too near."""
    bad = 0
    for name, b, top in boards:
        for fp in b.GetFootprints():
            k = kind(fp)
            if not k:
                continue
            plan = gap(ant, box(fp))
            if top is None:
                dz = 0.0
            else:
                fname = fp.GetFPID().GetUniStringLibItemName()
                h = SCREW_HEAD if k == "screw" else next((v for s, v in HEIGHT.items() if fname.startswith(s)), 1.0)
                z = top - PCB_T - h if fp.IsFlipped() else top + h
                dz = max(ant_z - z, 0.0) if z < ant_z else 0.0
            d = math.hypot(plan, dz)
            why = EXCEPTIONS.get((shell, name, fp.GetReference()))
            if d < KEEP and not why:
                bad += 1
            if d < KEEP or verbose:
                print(f"  {shell}: {name} {fp.GetReference()} ({k}, {fp.GetValue()[:16]}): {d:.1f} mm (plan {plan:.1f}, height {dz:.1f})"
                      + (f"   exception: {why}" if why and d < KEEP else "" if d >= KEEP else "   TOO NEAR"))
    return bad


def main():
    verbose = "-v" in sys.argv
    import hub_geom as g
    core, conn, port = load("hub-core"), load("hub-conn"), load("usb-port")
    core_top = g.STANDOFF[1] + PCB_T                          # hub-conn's top face is z = 0
    ant = pico_antenna(core)
    ant_z = core_top + g.PICO_UNDER + 1.0                     # top of the Pico's board
    print(f"hub: Pico antenna x {ant[0]:.1f} .. {ant[2]:.1f}, y {ant[1]:.1f} .. {ant[3]:.1f}, {ant_z:.1f} mm above hub-conn")
    bad = scan("hub", ant, ant_z, (("hub-core", core, core_top), ("hub-conn", conn, 0.0),
                                   ("usb-port", port, g.UP_STANDOFF + PCB_T)), verbose)
    pod = load("pod")
    u1 = next(f for f in pod.GetFootprints() if "MDBT50Q" in f.GetValue())
    areas = [z.GetBoundingBox() for z in u1.Zones()]
    if areas:
        pant = (MM(min(a.GetLeft() for a in areas)), MM(min(a.GetTop() for a in areas)),
                MM(max(a.GetRight() for a in areas)), MM(max(a.GetBottom() for a in areas)))
        print(f"pod: module antenna area x {pant[0]:.1f} .. {pant[2]:.1f}, y {pant[1]:.1f} .. {pant[3]:.1f} (own board only; pod-power under it is not covered)")
        bad += scan("pod", pant, 0.0, (("pod", pod, None),), verbose)
    else:
        print("pod: the module footprint has no antenna rule area")
        bad += 1
    print(f"antenna distance {KEEP:.0f} mm: {bad} part(s) too near" + ("" if bad else ", exceptions as listed"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
