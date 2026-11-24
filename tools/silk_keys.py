#!/usr/bin/env python3
"""Silkscreen pass for a key board (and, with the outline taken as its box, for the hub and port boards; there a
reference that finds no free spot is hidden): every visible reference that sits on a pad, a hole, another part's silk or
another reference is moved to the nearest free spot beside its part. Copper is not touched.

tools/route_keys.py runs this at its end. For a board that is already routed (KiCad closed):
    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/silk_keys.py left
Then: tools/pcb_check.sh left   (no silk_overlap, no silk_over_copper)
First it draws the board's labels again (tools/silk_labels.py: name and revision, pin-1 marks, setting and test-pad
labels), so the tidy treats them as obstacles. `--pcb FILE` works on another file of that board (a copy);
`--labels-only` leaves the references alone (the dial board, drawn by hand: tools/silk_keys.py dial --labels-only).
`--again` (hub, port and pod boards) shows the hidden references first, so each gets another try at a free spot.
"""
import math
import os
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
import silk_labels  # noqa: E402
from pcb_keys import ROOT, frame, inside  # noqa: E402

SIZE, THICK = 1.0, 0.15              # JLCPCB: 1 mm high, 0.15 mm stroke reads safely
PAD_GAP, SILK_GAP, EDGE_GAP = 0.2, 0.12, 0.5
STEPS = (0.3, 0.9, 1.6, 2.4, 3.4, 4.6)
FAR = 5.0                            # hub / port / pod boards: a reference further than this from its part (gap, text box to
                                     # body box) reads as a neighbour's name: the last step's diagonal spots (6.5 mm; hub-conn
                                     # C36, 11 mm centre to centre) do not count, no nearer spot = no room = hidden (user, 2026-11-23)

# where a reference is tried: (x side, y side, slide along the side as a share of body + text half-lengths); the first
# eight are the centred and the diagonal spots (all a key board uses), the rest slide along a side (dense boards)
SPOTS = [(0, -1, 0), (0, 1, 0), (-1, 0, 0), (1, 0, 0), (-1, -1, 0), (1, -1, 0), (-1, 1, 0), (1, 1, 0)] \
    + [(ox, oy, sl) for sl in (-0.5, 0.5, -1.0, 1.0) for ox, oy in ((0, -1), (0, 1), (-1, 0), (1, 0))]

T = pcbnew.ToMM
mm = pcbnew.FromMM


def box(bb, grow=0.0):
    return T(bb.GetLeft()) - grow, T(bb.GetTop()) - grow, T(bb.GetRight()) + grow, T(bb.GetBottom()) + grow


def away(a, b):
    """Gap between two boxes (0 when they touch or overlap)."""
    return math.hypot(max(b[0] - a[2], a[0] - b[2], 0.0), max(b[1] - a[3], a[1] - b[3], 0.0))


def hit(a, b, gap=0.0):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def tidy(b, lines, cuts=False, far=None):
    """Returns (moved, stuck): references moved, and those for which no free spot was found. cuts: the board's
    outline is not its box (hub-conn's post notches): a text must also lie inside the real outline, EDGE_GAP from it."""
    outline = pcbnew.SHAPE_POLY_SET()
    if cuts and not b.GetBoardPolygonOutlines(outline, False):
        sys.exit("silk: the board outline does not close")
    silk_of = {False: pcbnew.F_SilkS, True: pcbnew.B_SilkS}
    cu_of = {False: pcbnew.F_Cu, True: pcbnew.B_Cu}
    fixed = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}     # pads and holes, per silk layer
    drawn = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}     # silk graphics (tested by their real shape: an outline is not its box)
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            for back in (False, True):
                if pad.GetDrillSize().x > 0 or pad.IsOnLayer(cu_of[back]):
                    fixed[silk_of[back]].append((box(pad.GetBoundingBox()), PAD_GAP))
        for g in fp.GraphicalItems():
            if g.GetLayer() in fixed:
                drawn[g.GetLayer()].append(g)
    for g in b.GetDrawings():                            # board silk: the labels (tools/silk_labels.py)
        if g.GetLayer() in drawn:
            drawn[g.GetLayer()].append(g)
    # not the switches: their reference is part of the key pattern, clear by construction, and its box is too
    # coarse a test on the turned keys
    refs = [fp for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference())
            if fp.Reference().IsVisible() and (cuts or not fp.GetReference().startswith("SW"))]
    for fp in b.GetFootprints():                         # (a key board only: pod-power's SW1 is the slide switch)
        if not cuts and fp.Reference().IsVisible() and fp.GetReference().startswith("SW"):
            fixed[fp.Reference().GetLayer()].append((box(fp.Reference().GetBoundingBox()), 0.0))
    for fp in refs:
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(SIZE), mm(SIZE)))
        fp.Reference().SetTextThickness(mm(THICK))
    placed = {}                                          # reference -> its box, once it is known to be free

    def free(fp, bb, strict=True):
        """strict: with the gaps a new spot must keep; otherwise only whether it touches anything where it is."""
        layer = fp.Reference().GetLayer()
        if not all(inside(lines, p, EDGE_GAP if strict else 0.0) for p in ((bb[0], bb[1]), (bb[2], bb[1]), (bb[2], bb[3]), (bb[0], bb[3]))):
            return False
        if cuts:
            e = EDGE_GAP if strict else 0.0
            n = 1 + int(max(bb[2] - bb[0], bb[3] - bb[1]) / 0.25)        # points along the box's rim: a notch's round end can enter a side
            rim = [(bb[0] + (bb[2] - bb[0]) * i / n, y) for i in range(n + 1) for y in (bb[1], bb[3])] \
                + [(x, bb[1] + (bb[3] - bb[1]) * i / n) for i in range(n + 1) for x in (bb[0], bb[2])]
            for x, y in rim:
                q = pcbnew.VECTOR2I(mm(x), mm(y))
                if not outline.Contains(q) or any(outline.COutline(i).Distance(q, True) < mm(e) for i in range(outline.OutlineCount())):
                    return False
        if any(hit(bb, o, gap if strict else 0.0) for o, gap in fixed[layer]):
            return False
        g = SILK_GAP if strict else 0.0
        rect = pcbnew.BOX2I(pcbnew.VECTOR2I(mm(bb[0] - g), mm(bb[1] - g)), pcbnew.VECTOR2I(mm(bb[2] - bb[0] + 2 * g), mm(bb[3] - bb[1] + 2 * g)))
        if any(s.HitTest(rect, False, 0) for s in drawn[layer]):
            return False
        return not any(hit(bb, o, SILK_GAP if strict else 0.0) for r, (o, lay) in placed.items() if lay == layer and r != fp.GetReference())

    moved, stuck = [], []
    waiting = []
    for fp in refs:                                      # those that are fine stay and become obstacles
        bb = fp.Reference().GetBoundingBox()               # the box of a turned text is larger than its ink
        turn = fp.GetOrientationDegrees() % 90
        bb = box(bb, -0.2 - T(max(bb.GetWidth(), bb.GetHeight())) * math.sin(math.radians(min(turn, 90 - turn))) / 2)
        if free(fp, bb, False) and not (far and away(box(fp.Reference().GetBoundingBox()), box(fp.GetBoundingBox(False))) > far):
            placed[fp.GetReference()] = (bb, fp.Reference().GetLayer())
        else:
            waiting.append(fp)
    for fp in waiting:
        ref = fp.Reference()
        body = box(fp.GetBoundingBox(False))
        cx, cy = (body[0] + body[2]) / 2, (body[1] + body[3]) / 2
        hx, hy = (body[2] - body[0]) / 2, (body[3] - body[1]) / 2
        a0 = ref.GetTextAngleDegrees()
        done = False
        for d in STEPS:
            for ang in (a0, a0 + 90):
                ref.SetTextAngleDegrees(ang)
                tb = box(ref.GetBoundingBox())
                tx, ty = (tb[2] - tb[0]) / 2, (tb[3] - tb[1]) / 2
                for ox, oy, sl in SPOTS if cuts else SPOTS[:8]:
                    x, y = cx + ox * (hx + tx + d) + (sl * (hx + tx) if not ox else 0), cy + oy * (hy + ty + d) + (sl * (hy + ty) if not oy else 0)
                    ref.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
                    tb = box(ref.GetBoundingBox())
                    if free(fp, tb) and not (far and away(tb, body) > far):
                        placed[fp.GetReference()] = (tb, ref.GetLayer())
                        done = True
                        break
                if done:
                    break
            if done:
                break
        (moved if done else stuck).append(fp.GetReference())
    return moved, stuck


def labels(b, name):
    """The labels step (tools/silk_labels.py), run before the tidy; prints what found no room."""
    done, failed = silk_labels.add(b, name)
    print(f"{name}: {len(done)} labels ({', '.join(done)})" + (f"; NO ROOM for {', '.join(failed)}" if failed else ""))
    return done, failed


def main():
    name = sys.argv[1]
    pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
    if "--pcb" in sys.argv:                              # another file of this board (a copy), e.g. to try the labels
        pcb = Path(sys.argv[sys.argv.index("--pcb") + 1]).resolve()
    b = pcbnew.LoadBoard(str(pcb))
    labels(b, name)
    if "--labels-only" in sys.argv:                      # a board drawn by hand (dial): its references stay as they are
        pcbnew.SaveBoard(str(pcb), b, True)              # the board only: the project file stays as it is
        sys.stdout.flush()
        os._exit(0)
    keys = name in ("left", "right", "numpad")
    if keys:
        _, _, (lines, _, _, _, _) = frame(name)
    else:                                                # hub and port boards: rectangles, the outline's box will do
        e = b.GetBoardEdgesBoundingBox()
        lines = {"w": ((-1, 0), -T(e.GetLeft())), "e": ((1, 0), T(e.GetRight())), "n": ((0, -1), -T(e.GetTop())), "s": ((0, 1), T(e.GetBottom()))}
    if "--again" in sys.argv and not keys:               # hidden references get another try (not the mounting holes')
        for fp in b.GetFootprints():
            if not fp.Reference().IsVisible() and not fp.GetValue().startswith("MountingHole"):
                fp.Reference().SetVisible(True)
    moved, stuck = tidy(b, lines, cuts=not keys, far=None if keys else FAR)
    if not keys:                                         # dense boards: a reference with no free spot is hidden (the fab
        for fp in b.GetFootprints():                     # layer and the assembly files still name the part)
            if fp.GetReference() in stuck:
                fp.Reference().SetVisible(False)
    pcbnew.SaveBoard(str(pcb), b, True)                  # the board only: the project file stays as it is
    print(f"{name}: {len(moved)} references moved" + (f" ({' '.join(moved)})" if keys else "")
          + (f"; no room for {len(stuck)}, {'hidden' if not keys else 'LEFT IN PLACE'}: {' '.join(stuck)}" if stuck else ""))
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
