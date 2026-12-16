#!/usr/bin/env python3
"""Width of the 5 V feed on the key boards (left, right, numpad; all carry their own USB-C port, since 2026-12-16 / 17): from the receptacle's VBUS pins to
the LED rail switch U10 pin 1 there must be a way that uses only tracks of --min mm or more (default per board: LIMIT, left
0.8, what the board had before the port moved in; right 0.9, its LED cap is 1.8 A; numpad 0.8, 2026-12-17). A second measurement, "LED rail, U10 to
LED1": +5V_LED from U10 pins 5 / 6 to pad 3 of LED1 (LED_RAIL_LIMIT). The first millimetres at the receptacle (tools/route_keys.py PORT_FENCE) are narrower by
need: two pairs of pins share the current there, at least 0.3 mm each. DRC knows no such rule, and the finishing pass of the
router closes whatever is open with 0.2 mm.
    KiCad-python tools/power_path.py left [right numpad] [--min 0.8]          exit 1 if the feed or the LED rail is thinner or open (--min: the feed only)"""
import math
import os
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parent.parent
MM = pcbnew.ToMM
LIMIT = {"left": 0.8, "right": 0.9, "numpad": 0.8}                       # 5 V feed, mm
LED_RAIL_LIMIT = {"left": 0.8, "right": 0.8, "numpad": 0.8}                 # +5V_LED, U10 to LED1, mm


def same(a, c):
    return a.m_Uuid.AsString() == c.m_Uuid.AsString()       # SWIG hands out a new Python object every time


def widest(b, net, src, dst, near, near_min):
    """Bottleneck width from any pad in src to the pad dst; tracks within `near` mm of a src pad count as --min if they
    have near_min. Copper is joined where a track end, a via or a pad touches a track of the same layer."""
    tr = [t for t in b.GetTracks() if t.GetNetname() == net]
    pads = [p for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == net]
    items = [(t, [0, 2] if t.Type() == pcbnew.PCB_VIA_T else [t.GetLayer()]) for t in tr]
    items += [(p, [l for l in (0, 2) if p.IsOnLayer(l)]) for p in pads]
    sp = [p.GetPosition() for p in src]

    def width(it):
        if not isinstance(it, pcbnew.PCB_TRACK) or it.Type() == pcbnew.PCB_VIA_T:
            return 99.0                                     # vias: the board uses two or more side by side on this feed
        w = MM(it.GetWidth())
        far = max(min(math.hypot(MM(q.x - s.x), MM(q.y - s.y)) for s in sp) for q in (it.GetStart(), it.GetEnd()))
        return 99.0 if far <= near and w >= near_min else w

    best = {i: 99.0 for i, (it, _) in enumerate(items) if any(same(it, p) for p in src)}
    todo = list(best)
    shapes = [{l: it.GetEffectiveShape(l) for l in ls} for it, ls in items]
    while todo:
        todo.sort(key=lambda i: best[i])
        i = todo.pop()
        for j in range(len(items)):
            if j == i or not any(l in shapes[j] and shapes[i][l].Collide(shapes[j][l], 0) for l in shapes[i]):
                continue
            w = min(best[i], width(items[j][0]))
            if w > best.get(j, 0.0):
                best[j] = w
                todo.append(j)
    return next((best.get(i, 0.0) for i, (it, _) in enumerate(items) if same(it, dst)), 0.0)


def main():
    arg = next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--min"), None)
    ok = True
    for name in [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and sys.argv[i - 1] != "--min"]:
        need = float(arg) if arg else LIMIT.get(name, 0.8)
        b = pcbnew.LoadBoard(str(ROOT / "hardware" / name / f"{name}.kicad_pcb"))
        keep = [(f, list(f.Pads())) for f in b.GetFootprints()]        # one Python object per pad
        src = [p for f, ps in keep if f.GetValue().startswith("USB-C 24P") for p in ps if p.GetNetname() == "/+5V"]
        dst = [p for f, ps in keep if f.GetReference() == "U10" for p in ps if p.GetNumber() == "1"]
        if not src or not dst:
            print(f"{name}: no USB-C receptacle or no U10"); ok = False
            continue
        w = widest(b, "/+5V", src, dst[0], 5.5, 0.3)
        good = w >= need - 1e-6
        ok &= good
        print(f"{name}: 5 V feed, receptacle to U10: narrowest {w:.2f} mm (limit {need}){'' if good else '   <-- too thin'}")
        led = [p for f, ps in keep if f.GetReference() == "U10" for p in ps if p.GetNumber() in ("5", "6")]
        end = [p for f, ps in keep if f.GetReference() == "LED1" for p in ps if p.GetNumber() == "3"]
        if not led or not end:
            print(f"{name}: no U10 or no LED1 pad 3"); ok = False
            continue
        w = widest(b, "/+5V_LED", led, end[0], 0.0, 0.0)
        lim = LED_RAIL_LIMIT.get(name, 0.5)
        good = w >= lim - 1e-6
        ok &= good
        print(f"{name}: LED rail, U10 to LED1: narrowest {w:.2f} mm (limit {lim}){'' if good else '   <-- too thin'}")
    sys.stdout.flush()
    os._exit(0 if ok else 1)


if __name__ == "__main__":
    main()
