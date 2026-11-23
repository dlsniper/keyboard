#!/usr/bin/env python3
"""Antenna distance (user, 2026-11-23): no switching converter, inductor, crystal / clock part or steel hardware
within KEEP mm (3D, across the boards of one shell) of an antenna, unless it is a listed, signed-off exception.

Covered: the hub (Pico 2 W on hub-core against hub-core, hub-conn and usb-port, which share one board frame; heights
from mech/hub/hub_geom.py), the pod's own board (2D), and in each of the three pod shells pod-power under the pod and
the AA cells (steel): where the power board and the cells lie comes from the line "antenna frame:" that
mech/case/pod_case.py writes to build/case/<module>-pod/report.txt (build the pod shells first).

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
# pod-power under the pod's antenna (user, options UI, 2026-11-23): no place on the one 48 x 22 mm board is 20 mm away
# in all three shells (the antenna stands over a different third of it in each; height alone is 11-12 mm); converters,
# inductors and the board's two steel screws stay, range is measured at bring-up (fallback MDBT50Q-U).
POD_SHELLS = ("numpad", "left", "right")
for _s in POD_SHELLS:
    for _r in ("U1", "U2", "L1", "L2", "H1", "H2"):
        EXCEPTIONS[(f"{_s}-pod", "pod-power", _r)] = "signed 2026-11-23: measured at bring-up, fallback MDBT50Q-U"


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


def pod_shells(pod, pant, verbose):
    """pod-power and the cells under the pod's antenna in each pod shell. Bay frame: a = KiCad x - 100 on the pod,
    t = 100 - y; the power board's u = x - 100 runs along +a from bx0, its v = y - 100 towards the front from by1."""
    bad = 0
    power = load("pod-power")
    ant = (pant[0] - 100, 100 - pant[3], pant[2] - 100, 100 - pant[1])          # a0, t0, a1, t1
    for m in POD_SHELLS:
        shell, rep = f"{m}-pod", ROOT / "build" / "case" / f"{m}-pod" / "report.txt"
        line = next((l for l in rep.read_text().splitlines() if l.startswith("antenna frame:")), None) if rep.exists() else None
        if not line:
            print(f"  {shell}: no 'antenna frame:' line in {rep.relative_to(ROOT)}: build the pod shell first")
            bad += 1
            continue
        w = line.split()
        a0, a1, t0, t1 = (float(x) for x in w[3:7])
        pod_top, bx0, by1, board_top = float(w[8]), float(w[10]), float(w[12]), float(w[14])
        if max(abs(a0 - ant[0]), abs(a1 - ant[2]), abs(t0 - ant[1]), abs(t1 - ant[3])) > 0.1:
            print(f"  {shell}: the shell's antenna area ({a0} .. {a1}, {t0} .. {t1}) is not the pod board's ({ant[0]:.2f} .. {ant[2]:.2f}, {ant[1]:.2f} .. {ant[3]:.2f}): POD_ANT in build_case.py")
            bad += 1
        # the antenna in the power board's own KiCad frame: x = 100 + a - bx0, y = 100 + by1 - t
        pa = (100 + ant[0] - bx0, 100 + by1 - ant[3], 100 + ant[2] - bx0, 100 + by1 - ant[1])
        bad += scan(shell, pa, pod_top - board_top, (("pod-power", power, 0.0),), verbose)
        for i, d in enumerate(float(x) for x in w[16:]):
            why = EXCEPTIONS.get((shell, "cells", f"cell {i + 1}"))
            if d < KEEP and not why:
                bad += 1
            if d < KEEP or verbose:
                print(f"  {shell}: AA cell {i + 1} (steel can): {d:.1f} mm" + (f"   exception: {why}" if why and d < KEEP else "" if d >= KEEP else "   TOO NEAR"))
    return bad


def main():
    verbose = "-v" in sys.argv
    import hub_geom as g
    core, conn, port = load("hub-core"), load("hub-conn"), load("usb-port")
    core_top = g.GAP + PCB_T                                  # hub-conn's top face is z = 0 (until 2026-11-23 this read the standoff's 8 mm,
                                                              # which is the seam, not the core board: hub-conn's parts came out 9.5 mm too near)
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
        print(f"pod: module antenna area x {pant[0]:.1f} .. {pant[2]:.1f}, y {pant[1]:.1f} .. {pant[3]:.1f} (own board; the shells follow)")
        bad += scan("pod", pant, 0.0, (("pod", pod, None),), verbose)
        bad += pod_shells(pod, pant, verbose)
    else:
        print("pod: the module footprint has no antenna rule area")
        bad += 1
    print(f"antenna distance {KEEP:.0f} mm: {bad} part(s) too near" + ("" if bad else ", exceptions as listed"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
