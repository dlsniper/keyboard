#!/usr/bin/env python3
"""Vias whose hole cuts an SMD pad (2026-12-16): the open hole drains the pad's solder in reflow. DRC has no rule for it.
Run on the key boards (left, right, numpad; each carries its own USB-C port); the hub boards have wanted ones (thermal pads).
    KiCad-python tools/via_in_pad.py left right numpad    exit 1 if there is one"""
import os
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parent.parent


def found(b):
    vias = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetDrillSize().x:
                continue
            for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
                if p.IsOnLayer(layer):
                    sh = p.GetEffectiveShape(layer)
                    for v in vias:
                        if sh.Collide(pcbnew.SHAPE_CIRCLE(v.GetPosition(), v.GetDrillValue() // 2), 0):
                            yield f"{f.GetReference()}.{p.GetNumber()} {p.GetNetname()}"


def main():
    bad = 0
    for name in sys.argv[1:]:
        hits = sorted(set(found(pcbnew.LoadBoard(str(ROOT / "hardware" / name / f"{name}.kicad_pcb")))))
        bad += len(hits)
        print(f"{name}: {len(hits)} SMD pads with a via in them{': ' + ', '.join(hits) if hits else ''}")
    sys.stdout.flush()
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    main()
