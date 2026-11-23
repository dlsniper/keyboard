#!/usr/bin/env python3
"""Screw seats: nothing but bare board under a screw head, nut, standoff or boss.

For every mounting hole (a footprint whose name contains "MountingHole") of every board given, on both outer copper
layers: the distance from the hole's centre to the nearest track, via, pad of another footprint, courtyard of
another footprint and (with --pour) filled zone copper. A circle of --keep mm diameter round the hole has to be free
of all of them. Inner layers are not held to it (nothing touches them; the board's own hole clearance applies).

Run with KiCad's Python:
    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/screw_clear.py [--keep 7.0] [--pour] [-v] board ...
Exit 1 if anything lies inside a circle. Reads only.
"""
import math
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parent.parent
NM = 1e6
KEEP = 7.0          # mm, diameter: the largest seat on any board (6.5 mm boss of the hub shells) + 0.25 mm all round


def poly_dist(ps, pt):
    if ps.OutlineCount() == 0:
        return 1e9
    if ps.Contains(pt):
        return 0.0
    return math.sqrt(ps.SquaredDistance(pt, False)) / NM


def seg_dist(c, a, b):
    dx, dy = b.x - a.x, b.y - a.y
    ll = dx * dx + dy * dy
    t = 0 if ll == 0 else max(0, min(1, ((c.x - a.x) * dx + (c.y - a.y) * dy) / ll))
    return math.hypot(c.x - a.x - t * dx, c.y - a.y - t * dy) / NM


def check(name, keep, pour, verbose):
    b = pcbnew.LoadBoard(str(ROOT / "hardware" / name / f"{name}.kicad_pcb"))
    holes = sorted((fp for fp in b.GetFootprints() if "MountingHole" in fp.GetFPID().GetUniStringLibItemName()),
                   key=lambda f: f.GetReference())
    outer = ((pcbnew.F_Cu, pcbnew.F_CrtYd, "F"), (pcbnew.B_Cu, pcbnew.B_CrtYd, "B"))
    bad = []
    for h in holes:
        c = h.GetPosition()
        pt = pcbnew.VECTOR2I(c.x, c.y)
        near = {}                                   # (side, kind) -> (distance from the centre, what)

        def note(side, kind, d, what):
            if d < near.get((side, kind), (1e9, ""))[0]:
                near[(side, kind)] = (d, what)

        for t in b.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T:
                p = t.GetPosition()
                for cu, _, side in outer:
                    note(side, "via", math.hypot(p.x - c.x, p.y - c.y) / NM - t.GetWidth(cu) / 2 / NM, t.GetNetname())
            else:                                   # arcs by their chord: close enough at these sizes
                for cu, _, side in outer:
                    if t.GetLayer() == cu:
                        note(side, "track", seg_dist(c, t.GetStart(), t.GetEnd()) - t.GetWidth() / 2 / NM, t.GetNetname())
        for fp in b.GetFootprints():
            if fp.GetReference() == h.GetReference():
                continue
            for cu, cy, side in outer:
                for p in fp.Pads():
                    if p.IsOnLayer(cu):
                        ps = pcbnew.SHAPE_POLY_SET()
                        p.TransformShapeToPolygon(ps, cu, 0, 5000, pcbnew.ERROR_INSIDE)
                        note(side, "pad", poly_dist(ps, pt), f"{fp.GetReference()}.{p.GetNumber()}")
                yard = fp.GetCourtyard(cy)
                if yard.OutlineCount() and "MountingHole" not in fp.GetFPID().GetUniStringLibItemName():
                    note(side, "part", poly_dist(yard, pt), fp.GetReference())
        if pour:
            for z in b.Zones():
                if not z.GetIsRuleArea():
                    for cu, _, side in outer:
                        if z.IsOnLayer(cu):
                            note(side, "pour", poly_dist(z.GetFilledPolysList(cu), pt), z.GetNetname())
        hits = [(k, v) for k, v in sorted(near.items()) if v[0] < keep / 2 - 1e-6]
        if hits:
            bad.append(h.GetReference())
        if hits or verbose:
            print(f"  {name} {h.GetReference()} ({c.x / NM:.2f}, {c.y / NM:.2f}): "
                  + ("; ".join(f"{s}.{k} {w} at {d:.2f}" for (s, k), (d, w) in hits) if hits else "clear")
                  + (f"   [nearest: {min(v[0] for v in near.values()):.2f}]" if near and not hits else ""))
    print(f"{name}: {len(holes)} mounting holes, {len(bad)} with something inside {keep:.1f} mm"
          + (f" ({', '.join(bad)})" if bad else ""))
    return not bad


def main():
    args = sys.argv[1:]
    keep, pour, verbose, names = KEEP, False, False, []
    while args:
        a = args.pop(0)
        if a == "--keep":
            keep = float(args.pop(0))
        elif a == "--pour":
            pour = True
        elif a == "-v":
            verbose = True
        else:
            names.append(a)
    ok = [check(n, keep, pour, verbose) for n in names]
    sys.exit(0 if all(ok) else 1)


if __name__ == "__main__":
    main()
