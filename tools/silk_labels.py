#!/usr/bin/env python3
"""Silkscreen labels of the scripted boards: board name and revision, pin-1 marks of the chain and header connectors,
setting and test-pad labels. Copper is not touched.

tools/silk_keys.py runs add() before it tidies the references (so the tidy treats the labels as obstacles), and
tools/route_keys.py and tools/pcb_plate.py call it too, so a new placement keeps its labels. Every label finds its own
spot: candidate positions around its anchor (a pad or a part), rejected when they come near a pad or hole, other silk,
a reference, or within 0.5 mm of the board edge. Idempotent: every item drawn here carries a UUID that starts with
PREFIX, and add() first removes all such items.

Sides: a label goes on the side where the person doing that job looks: pin-1 marks and connector labels on the side
of the part (bare target pads: their side), the board name on the assembly side (the key boards: bottom).
"""
import math
import uuid

import pcbnew

REV = "rev 9.1"
PREFIX = "51a6e1b0"                     # first group of the UUID of every item drawn here
NS = uuid.UUID("51a6e1b0-0000-4000-8000-000000000000")
SIZE, THICK = 1.0, 0.15                 # JLCPCB: 1 mm high, 0.15 mm stroke reads safely (as the references)
PAD_GAP, SILK_GAP, EDGE_GAP, VIA_GAP = 0.2, 0.12, 0.5, 0.05
DOT_R = 0.3                             # pin-1 dot: 0.6 mm across, filled
STEPS = (0.3, 0.9, 1.6, 2.4, 3.4, 4.6)
DIRS = ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1))
KEYS = ("left", "right", "numpad")

T = pcbnew.ToMM
mm = pcbnew.FromMM


def box(bb, grow=0.0):
    return T(bb.GetLeft()) - grow, T(bb.GetTop()) - grow, T(bb.GetRight()) + grow, T(bb.GetBottom()) + grow


def hit(a, b, gap=0.0):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def rect(bb, g=0.0):
    return pcbnew.BOX2I(pcbnew.VECTOR2I(mm(bb[0] - g), mm(bb[1] - g)), pcbnew.VECTOR2I(mm(bb[2] - bb[0] + 2 * g), mm(bb[3] - bb[1] + 2 * g)))


def ours(item):
    return item.m_Uuid.AsString().startswith(PREFIX)


class Space:
    """What a label must keep clear of, per silk layer, bucketed in 5 mm cells."""
    CELL = 5.0

    def __init__(self, b):
        self.b = b
        silk = {pcbnew.F_SilkS: pcbnew.F_Cu, pcbnew.B_SilkS: pcbnew.B_Cu}
        mask = {pcbnew.F_SilkS: pcbnew.F_Mask, pcbnew.B_SilkS: pcbnew.B_Mask}
        self.boxes = {l: {} for l in silk}          # layer -> cell -> [(box, gap)]
        self.shapes = {l: {} for l in silk}         # layer -> cell -> [item]   (tested by their real shape)
        self.vias = {l: {} for l in silk}
        self.edges = {}
        for fp in b.GetFootprints():
            for pad in fp.Pads():
                for l, cu in silk.items():
                    if pad.GetDrillSize().x > 0 or pad.IsOnLayer(cu) or pad.IsOnLayer(mask[l]):
                        self._add(self.boxes[l], box(pad.GetBoundingBox()), PAD_GAP)
            for g in fp.GraphicalItems():
                if g.GetLayer() in silk:
                    self._add(self.shapes[g.GetLayer()], g)
                elif g.GetLayer() == pcbnew.Edge_Cuts:
                    self._add(self.edges, g)
                elif g.GetLayer() in (pcbnew.F_Mask, pcbnew.B_Mask):
                    l = pcbnew.F_SilkS if g.GetLayer() == pcbnew.F_Mask else pcbnew.B_SilkS
                    self._add(self.boxes[l], box(g.GetBoundingBox()), PAD_GAP)
            for f in fp.GetFields():
                if f.IsVisible() and f.GetLayer() in silk:
                    self._add(self.boxes[f.GetLayer()], box(f.GetBoundingBox()), SILK_GAP)
        for d in b.GetDrawings():
            if d.GetLayer() in silk:
                self._add(self.shapes[d.GetLayer()], d)
            elif d.GetLayer() == pcbnew.Edge_Cuts:
                self._add(self.edges, d)
            elif d.GetLayer() in (pcbnew.F_Mask, pcbnew.B_Mask):
                l = pcbnew.F_SilkS if d.GetLayer() == pcbnew.F_Mask else pcbnew.B_SilkS
                self._add(self.boxes[l], box(d.GetBoundingBox()), PAD_GAP)
        for t in b.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T:
                for l in silk:
                    self._add(self.vias[l], box(t.GetBoundingBox()), VIA_GAP)
        self.outline = pcbnew.SHAPE_POLY_SET()
        b.GetBoardPolygonOutlines(self.outline, True)
        self.courts = {l: [] for l in silk}         # a label under a part's body cannot be read
        for fp in b.GetFootprints():
            fp.BuildCourtyardCaches()
            for l, cy in ((pcbnew.F_SilkS, pcbnew.F_CrtYd), (pcbnew.B_SilkS, pcbnew.B_CrtYd)):
                poly = fp.GetCourtyard(cy)
                if poly.OutlineCount():
                    bb = poly.BBox()
                    self.courts[l].append((fp.GetReference(), poly, box(bb)))

    def _cells(self, bb):
        c = self.CELL
        for i in range(math.floor(bb[0] / c), math.floor(bb[2] / c) + 1):
            for j in range(math.floor(bb[1] / c), math.floor(bb[3] / c) + 1):
                yield i, j

    def _add(self, grid, obj, gap=None):
        bb = box(obj.GetBoundingBox()) if gap is None else obj
        for k in self._cells((bb[0] - 1, bb[1] - 1, bb[2] + 1, bb[3] + 1)):
            grid.setdefault(k, []).append(obj if gap is None else (bb, gap))

    def _near(self, grid, bb):
        seen = set()
        for k in self._cells(bb):
            for o in grid.get(k, ()):
                if id(o) not in seen:
                    seen.add(id(o))
                    yield o

    def free(self, layer, bb, vias=True, own=None):
        """own: the reference of a part whose courtyard the item may enter (a pin-1 dot by its pad)."""
        if any(hit(bb, o, g) for o, g in self._near(self.boxes[layer], bb)):
            return False
        if vias and any(hit(bb, o, g) for o, g in self._near(self.vias[layer], bb)):
            return False
        r = rect(bb, SILK_GAP)
        if any(s.HitTest(r, False, 0) for s in self._near(self.shapes[layer], bb)):
            return False
        g = (bb[0] - EDGE_GAP, bb[1] - EDGE_GAP, bb[2] + EDGE_GAP, bb[3] + EDGE_GAP)
        r = rect(g)
        if any(e.HitTest(r, False, 0) for e in self._near(self.edges, g)):
            return False
        if not self.outline.Contains(pcbnew.VECTOR2I(mm((bb[0] + bb[2]) / 2), mm((bb[1] + bb[3]) / 2))):
            return False
        pts = [pcbnew.VECTOR2I(mm(x), mm(y)) for x in (bb[0], (bb[0] + bb[2]) / 2, bb[2]) for y in (bb[1], (bb[1] + bb[3]) / 2, bb[3])]
        return not any(ref != own and hit(bb, cb) and any(poly.Contains(p) for p in pts) for ref, poly, cb in self.courts[layer])

    def take(self, item):
        self._add(self.shapes[item.GetLayer()], item)


class Labels:
    def __init__(self, b, name):
        self.b, self.name = b, name
        self.space = Space(b)
        self.done, self.failed = [], []
        self.n = 0

    def _uuid(self, key):
        u = uuid.uuid5(NS, f"{self.name}/{key}/{self.n}")
        self.n += 1
        return pcbnew.KIID(PREFIX + str(u)[8:])

    def _text(self, text, back, size, angle):
        t = pcbnew.PCB_TEXT(self.b)
        t.SetText(text)
        t.SetLayer(pcbnew.B_SilkS if back else pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(max(THICK, size * 0.15)))
        t.SetMirrored(back)
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
        t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
        t.SetTextAngleDegrees(angle)
        return t

    def _commit(self, item, key, what):
        item.SetUuid(self._uuid(key))
        self.b.Add(item)
        self.space.take(item)
        self.done.append(what)

    def text_near(self, key, texts, back, anchor, angles=(0, 90), sizes=(SIZE,), nearest=None, steps=STEPS, alt=None, alt_named=False):
        """texts: variants, longest first; anchor: (x0, y0, x1, y1); nearest: (own point, [rival points]) the label's
        centre must be nearer to its own point than to any rival; alt: variants for the other side, tried when the
        part's side has no room (alt_named: they name the part, so the nearest rule does not apply to them)."""
        cx, cy = (anchor[0] + anchor[2]) / 2, (anchor[1] + anchor[3]) / 2
        hx, hy = (anchor[2] - anchor[0]) / 2, (anchor[3] - anchor[1]) / 2
        for side, variants in [(back, texts)] + ([(not back, alt)] if alt else []):
            for text in variants:
                for vias in (True, False):
                    for size in sizes:
                        for d in steps:
                            for ang in angles:
                                t = self._text(text, side, size, ang)
                                tb = box(t.GetBoundingBox())
                                tx, ty = (tb[2] - tb[0]) / 2, (tb[3] - tb[1]) / 2
                                around = list(spots(cx, cy, hx, hy, tx, ty, d))
                                if side != back and d == steps[0]:     # other side: right behind the part first
                                    around.insert(0, (cx, cy))
                                for x, y in around:
                                    if nearest and not (alt_named and side != back):
                                        (px, py), rivals = nearest
                                        own = math.hypot(x - px, y - py)
                                        if any(math.hypot(x - rx, y - ry) <= own for rx, ry in rivals):
                                            continue
                                    t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
                                    tb = box(t.GetBoundingBox())
                                    if self.space.free(t.GetLayer(), tb, vias):
                                        self._commit(t, key, f"'{text}' {'B' if side else 'F'}".replace("\n", " / "))
                                        return True
        self.failed.append(f"'{texts[0]}'")
        return False

    def name_label(self, back):
        """Board name and revision: the first free spot, scanning from the south edge; the other side if this one
        has no room."""
        e = box(self.b.GetBoardEdgesBoundingBox())
        tries = [(side, text, vias, size, ang) for side in (back, not back)
                 for text in (f"{self.name} {REV}", f"{self.name}\n{REV}")
                 for vias in (True, False) for size in (1.5, 1.0) for ang in (0, 90)]
        for side, text, vias, size, ang in tries:
            t = self._text(text, side, size, ang)
            tb = box(t.GetBoundingBox())
            tx, ty = (tb[2] - tb[0]) / 2, (tb[3] - tb[1]) / 2
            y = e[3] - EDGE_GAP - ty
            while y > e[1] + ty:
                x = e[0] + EDGE_GAP + tx
                while x < e[2] - tx:
                    if self.space.free(t.GetLayer(), (x - tx, y - ty, x + tx, y + ty), vias):
                        t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
                        if self.space.free(t.GetLayer(), box(t.GetBoundingBox()), vias):
                            self._commit(t, "name", f"'{text}' {'B' if side else 'F'}".replace("\n", " / "))
                            return True
                    x += 1.0
                y -= 1.0
        self.failed.append(f"'{self.name} {REV}'")
        return False

    def pin1(self, fp, back=None, pad="1"):
        """A filled dot just outside pad 1, on the side away from the other pads, nearer pad 1 than any other pad."""
        back = fp.IsFlipped() if back is None else back
        p1 = next(p for p in fp.Pads() if p.GetNumber() == pad)
        x1, y1 = T(p1.GetPosition().x), T(p1.GetPosition().y)
        others = [(T(p.GetPosition().x), T(p.GetPosition().y)) for p in fp.Pads() if p.GetNumber() and p.GetNumber() != pad]
        mx = sum(p[0] for p in others) / len(others) if others else x1
        my = sum(p[1] for p in others) / len(others) if others else y1
        pb = box(p1.GetBoundingBox())
        reach = max(pb[2] - pb[0], pb[3] - pb[1]) / 2
        cands = []
        for k in range(16):
            a = math.radians(k * 22.5 + fp.GetOrientationDegrees())
            ux, uy = math.cos(a), math.sin(a)
            cands.append((-(ux * (x1 - mx) + uy * (y1 - my)), k, ux, uy))
        cands.sort()
        layer = pcbnew.B_SilkS if back else pcbnew.F_SilkS
        for vias in (True, False):
            for d in [0.05 + 0.15 * i for i in range(11)]:
                for _, _, ux, uy in cands:
                    r = reach + PAD_GAP + DOT_R + 0.08 + d
                    x, y = x1 + ux * r, y1 + uy * r
                    own = math.hypot(x - x1, y - y1)
                    if any(math.hypot(x - ox, y - oy) <= own + 0.3 for ox, oy in others):
                        continue
                    s = pcbnew.PCB_SHAPE(self.b)
                    s.SetShape(pcbnew.SHAPE_T_CIRCLE)
                    s.SetFilled(True)
                    s.SetLayer(layer)
                    s.SetWidth(mm(THICK))
                    s.SetCenter(pcbnew.VECTOR2I(mm(x), mm(y)))
                    s.SetEnd(pcbnew.VECTOR2I(mm(x + DOT_R - THICK / 2), mm(y)))
                    if self.space.free(layer, box(s.GetBoundingBox()), vias, own=fp.GetReference()):
                        self._commit(s, f"pin1/{fp.GetReference()}", f"{fp.GetReference()} pin-1 dot {'B' if back else 'F'}")
                        return True
        self.failed.append(f"{fp.GetReference()} pin-1 dot")
        return False


def spots(cx, cy, hx, hy, tx, ty, d):
    """Centres of a tx x ty (half sizes) label at a distance d around an anchor box: beside each side (centred, then
    flush with either end of that side), then at the corners."""
    for ox, oy in DIRS[:4]:
        if ox:
            x = cx + ox * (hx + tx + d)
            for y in (cy, cy - hy + ty, cy + hy - ty):
                yield x, y
        else:
            y = cy + oy * (hy + ty + d)
            for x in (cx, cx - hx + tx, cx + hx - tx):
                yield x, y
    for ox, oy in DIRS[4:]:
        yield cx + ox * (hx + tx + d), cy + oy * (hy + ty + d)


def remove(b):
    gone = [d for d in b.GetDrawings() if ours(d)]
    for d in gone:
        b.Delete(d)                            # not Remove: a removed text that Python then frees crashes pcbnew 10
    return len(gone)


def fp_box(fp):
    return box(fp.GetBoundingBox(False))


def pad_xy(p):
    return T(p.GetPosition().x), T(p.GetPosition().y)


def along(fp):
    """Text angles that follow a part's axes (key boards are turned): the one nearest level first."""
    a = (fp.GetOrientationDegrees() + 45) % 90 - 45
    return (a, a + 90)


def add(b, name):
    """Removes the labels drawn before and draws them again. Returns (done, failed) lists of descriptions."""
    remove(b)
    L = Labels(b, name)
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
    by_value = {fp.GetValue(): fp for fp in b.GetFootprints()}

    def tps(back=False):                       # test pads: their net name (the value) beside each
        pads = [fp for r, fp in sorted(fps.items()) if r.startswith("TP") and "TestPoint_Pad" in fp.GetFPIDAsString()]
        for fp in pads:
            own = pad_xy(fp.Pads()[0])
            rivals = [pad_xy(o.Pads()[0]) for o in pads if o is not fp]
            L.text_near(f"tp/{fp.GetReference()}", [fp.GetValue()], fp.IsFlipped(), fp_box(fp), nearest=(own, rivals),
                        alt=[f"{fp.GetReference()} {fp.GetValue()}"], alt_named=True)     # other side: with the reference

    # pin-1 marks and connector labels first (they need to be next to their part), the board name last
    if name in KEYS:                           # headers on the TOP side, by hand
        for ref, label in (("J1", "BAY"), ("J2", "SPARE")):
            fp = fps[ref]
            L.pin1(fp)
            L.text_near(f"hdr/{ref}", [label], fp.IsFlipped(), fp_box(fp), angles=along(fp))
        for ref, fp in sorted(fps.items()):    # USB-C receptacle (left and right since the port merge, 2026-12-16): bottom side, by its part
            if ref.startswith("J") and "USB_C_Receptacle" in fp.GetFPIDAsString():
                L.text_near(f"usbc/{ref}", ["USB-C"], fp.IsFlipped(), fp_box(fp), angles=along(fp))
    elif name == "battery":                    # CHAIN UP header (top), CHAIN DOWN target pads (bottom)
        L.pin1(fps["J1"])
        L.pin1(fps["J2"])
    elif name == "chain-cap":                  # riser and spring-pin strip
        L.pin1(fps["J1"])
        L.pin1(fps["J2"])
    elif name == "hub-conn":
        chain = next(fp for fp in fps.values() if "PogoTarget" in fp.GetFPIDAsString())
        L.pin1(chain)
        ports = [(c, by_value[f"MODULE PORT {c}"]) for c in "ABC" if f"MODULE PORT {c}" in by_value]
        for c, fp in ports:
            own = ((fp_box(fp)[0] + fp_box(fp)[2]) / 2, (fp_box(fp)[1] + fp_box(fp)[3]) / 2)
            rivals = [((fp_box(o)[0] + fp_box(o)[2]) / 2, (fp_box(o)[1] + fp_box(o)[3]) / 2) for _, o in ports if o is not fp]
            L.text_near(f"port/{c}", [c], fp.IsFlipped(), fp_box(fp), sizes=(2.0, 1.5, 1.0), nearest=(own, rivals))
        tps()
    elif name == "hub-core":                   # no button: a wire link on SW1's pads 1 and 2
        fp = fps["SW1"]
        L.text_near("sw1", ["SW1: link 1-2 = ON", "SW1: link 1-2 = ON".replace(": ", ":\n")], fp.IsFlipped(), fp_box(fp))
        L.pin1(fps["J3"])                      # the radio pod's bay header (on hub-core since 2026-12-17)
        L.text_near("pod", ["RADIO POD", "RADIO\nPOD"], fps["J3"].IsFlipped(), fp_box(fps["J3"]))
        L.text_near("exp", ["EXPANSION", "EXP"], fps["J2"].IsFlipped(), fp_box(fps["J2"]))
    elif name == "pod":
        L.pin1(fps["J4"])                      # SWD
    elif name == "pod-power":
        fp = fps["JP1"]                        # spec 2b: 1 M always in = 6 cells as delivered; JP1 bridged = 4 cells
        L.text_near("jp1", ["JP1: bridge = 4xAA, open = 6xAA", "JP1: bridge = 4xAA\nopen = 6xAA"], fp.IsFlipped(), fp_box(fp),
                    alt=[t.format(top="bottom" if fp.IsFlipped() else "top") for t in (
                        "JP1 ({top} side): bridge = 4xAA, open = 6xAA", "JP1 ({top} side):\nbridge = 4xAA, open = 6xAA",
                        "JP1 ({top} side):\nbridge = 4xAA\nopen = 6xAA")])
        tps()
        fp = fps["J1"]                         # pack: pin 1 BAT+, pin 2 GND
        pads = {p.GetNumber(): p for p in fp.Pads()}
        for num, sign in (("1", "+"), ("2", "-")):
            p = pads[num]
            rivals = [pad_xy(o) for n, o in pads.items() if n != num]
            L.text_near(f"pack/{num}", [sign], fp.IsFlipped(), box(p.GetBoundingBox()), sizes=(1.5, 1.0),
                        nearest=(pad_xy(p), rivals), alt=[sign])     # a through-hole pin: its solder side will do
    back = name in KEYS                        # key boards: every SMD part on the bottom
    L.name_label(back)
    return L.done, L.failed
