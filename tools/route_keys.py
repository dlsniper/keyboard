#!/usr/bin/env python3
"""Route a placed key board (M2 step 2).

Run with KiCad's Python, KiCad closed, after tools/pcb_keys.py (which must have left the board without tracks):
    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/route_keys.py left
Then: tools/pcb_check.sh left   (DRC with schematic parity)

1. The key field is routed by this script, the same pattern in every key cell (coordinates below are in the key's
   own frame: x east, y south, mm from the switch centre; everything is on the back except the columns):
   - switch pad 2 -> diode anode, straight north-south at x = 6.9;
   - ROW: diode cathode -> row trunk at y = ROW_Y, west-east through the row;
   - COL: switch pad 1 -> via at COL_VIA -> front side, down the column along the cell borders;
   - the LED's 100 n sits between the LED and the diode, its +5V pad 1.5 mm from the LED's VDD pad (since M2
     session 9; it was west of the LED on 9.5 mm of track), its GND pad on its own via (CAP_VIA, north of it, added after the strip router);
   - LED data: DOUT (east) -> between the 100 n's pads -> under the diode (between its pads) -> DIN (west) of the
     next key; at the end of a row it returns west along RET_Y and enters the next row's first key;
   - +5V_LED, 0.8 mm: entry point IN_5V west of the LED -> south of the LED window -> 100 n -> LED, and from the
     100 n under the diode to the next key's entry point; the rows are joined by a 1 mm bus along the outer edge;
   - GND: LED -> via (GND_VIA), 100 n -> via (CAP_VIA); the ground itself is the pour on both sides.
   Stabilised keys: row trunk and return line dip south of the stabiliser's wire holes.
   The rows always start at the west end (LED chain west to east), so the +5V bus runs along the west board edge
   (outer edge on `left` and `numpad`, split edge on `right`) and the bottom row's riser along the east edge.
   A tall key that sits half a pitch south of its row (numpad +): the four lines step south in the gap west of it
   (STEP). Column links that the plain pattern cannot make (a long sideways run, a key of another column in
   between) are searched on the front side against the real holes, windows, vias and tracks (col_options).
2. `--strip`: the rear strip (expander, pull-ups, rail switch, headers) and its links to the field are left to
   Freerouting with the field locked (work files in build/route/<name>/).
3. GND pours on both sides, refilled and saved through kicad-cli; reference texts moved off pads and each
   other (tools/silk_keys.py).
The strip router's result differs from run to run: if tools/pcb_check.sh reports an open net, place and route again.

`right --dial` (2026-12-17) changes only the dial on the accepted, routed board: its parts are placed again (pcb_keys.DIAL), the
copper of DIAL_TRACKS / DIAL_VIAS and of DIAL_JOIN is drawn again, the pours are filled; every other track stays as it is.
"""
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
import silk_keys  # noqa: E402
import pcb_keys  # noqa: E402
from pcb_keys import BAY, PITCH, RAIL, REAR, REC_A, REC_T, ROOT, frame, meet, rot, strip_frame  # noqa: E402

JAR = Path.home() / ".kicad-mcp/freerouting.jar"
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
ZONE_CLEARANCE, ZONE_MIN = 0.25, 0.25

W_SIG, W_GND, W_5V, W_BUS = 0.25, 0.4, 0.8, 1.0
ROW_Y, ROW_DIP = 8.2, 10.7           # row trunk; south of a stabiliser's lower holes
RET_Y, RET_DIP = 8.9, 11.4           # LED data return line
WRAP_Y = 7.2                         # +5V south of the LED window
COL_VIA = (-9.1, -2.54)
COL_YS = (9.4, 10.9, 8.0, 12.0)      # where a column steps sideways between two rows (upper key's frame): first that clears the stabiliser holes
STAB_HOLES = ((11.94, 8.22, 2.0), (11.94, -6.99, 1.53))   # x (both signs), y, radius in the key's frame
GND_VIA = (-4.7, 3.16)
DIODE_CH, DIODE_5V = 3.7, 4.7        # the two lanes between the diode's pads
CAP_CH = 4.2                         # where LED data comes in from the west
IN_5V = (-6.9, 5.24)                 # where +5V_LED enters a cell from the west (the 100 n's pad until session 9)
CAP_VIA = (0.38, 1.06)               # GND via of the 100 n: east and north of its GND pad, in line with the switch's east peg
                                     # hole. Put in after the strip router (stitch): drawn before it, the router left row
                                     # links open on every run (it takes the rows down the front-side lanes beside that hole)
BUS_X = 1.8                          # +5V bus: mm inside the outer board edge
FEED_T = REAR - 2.5                  # +5V feed from the rail switch: along the rear edge of the strip (`left`: switch mid-strip)
FEED_NEAR = 16.9                     # ... or just behind the bulk capacitor where the switch is at the bus end (`right`, `numpad`)
FEED_LANE = {"left": REAR - 1.8}      # left: 0.7 mm further back than FEED_T (user, 2026-11-23): the 1.0 mm lane clears the 7.0 mm
                                     # screw seats of the strip holes at t 19.0 (copper 1.3 mm from the rear board edge)
FEED_BULK = {"right"}                # right (user, 2026-11-23): the leg from the bus to the bulk capacitor runs at the capacitor's own t
                                     # (14.0), straight into its pad: at 16.9 it lay in the seats of H8 and of the two bay screws
                                     # (a rear lane would need t 24.1 for the bay screws at t 20: 0.4 mm from the edge, not chosen)
RAIL_T = 10.2                        # a board in pcb_keys.RAIL (`right` since 2026-12-16): the bus ends at the rail's 10 u, beside the switch
SEAT_R = 3.53 + 0.13                 # screw seat: the SCREW rule area's corner radius (tools/pcb_keys.py) + margin
COL_LANES = (-9.1, -9.7, -10.3, -10.9, -11.5, -12.1, -8.5, -7.9, -7.3)   # long sideways column runs, y in the lower key's frame
COL_MID = (-8.0, 8.0)                # column passing through a key of another column: x in that key's frame
# A tall key half a pitch south of its west neighbour a: where each line turns (a's frame) and comes down (the tall key's frame)
STEP = {"data": ((9.2, 7.9), (-8.0, 0.225)), "v5": ((8.3, 8.1), (-9.0, 0.325)), "row": (-10.05, 0.775),
        "ret": (6.1, (-10.65, 1.675))}

mm, MM = pcbnew.FromMM, pcbnew.ToMM
F, B = pcbnew.F_Cu, pcbnew.B_Cu


class Router:
    def __init__(self, board, keys, inner_sign, origin, phi, lines, feed_t=FEED_T, feed_bulk=False, name=""):
        self.feed_bulk, self.name = feed_bulk, name
        self.b, self.inner, self.origin, self.phi, self.lines = board, inner_sign, origin, phi, lines
        self.feed_t, self._obs, self._dip, self.why = feed_t, None, {}, None
        self.keys = [k for k in keys if k["kind"] == "switch"]
        self.fp = {}                                            # key id -> {"SW": fp, "D": fp, "LED": fp, "CL": fp}
        for fp in board.GetFootprints():
            ref = fp.GetReference()
            kind = ref.rstrip("0123456789")
            if kind in ("SW", "D", "LED") and fp.HasField("KeyID") and fp.GetFieldText("KeyID"):
                self.fp.setdefault(fp.GetFieldText("KeyID"), {})[kind] = fp
        for parts in self.fp.values():
            if "LED" in parts:
                parts["CL"] = board.FindFootprintByReference("CL" + parts["LED"].GetReference()[3:])
        self.count = 0

    # geometry ----------------------------------------------------------------------------------
    @staticmethod
    def P(k, x, y):
        dx, dy = rot(x, y, k["rot"])
        return k["x"] + dx, k["y"] + dy

    def local(self, k, pad):
        p = pad.GetPosition()
        return rot(pcbnew.ToMM(p.x) - k["x"], pcbnew.ToMM(p.y) - k["y"], -k["rot"])

    @staticmethod
    def local_x(p, k):
        """x of board point p in the key's own frame."""
        return rot(p[0] - k["x"], p[1] - k["y"], -k["rot"])[0]

    def pad(self, k, kind, num):
        pad = self.fp[k["id"]][kind].FindPadByNumber(num)
        return self.local(k, pad), pad.GetNet()

    def track(self, net, pts, width, layer=B):
        for p, q in zip(pts, pts[1:]):
            if math.hypot(q[0] - p[0], q[1] - p[1]) < 0.005:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(pcbnew.VECTOR2I(mm(p[0]), mm(p[1])))
            t.SetEnd(pcbnew.VECTOR2I(mm(q[0]), mm(q[1])))
            t.SetWidth(mm(width)); t.SetLayer(layer); t.SetNet(net); t.SetLocked(True)
            self.b.Add(t)
            self.count += 1

    def via(self, net, p, size=0.6, drill=0.3):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(pcbnew.VECTOR2I(mm(p[0]), mm(p[1])))
        v.SetWidth(pcbnew.F_Cu, mm(size)); v.SetDrill(mm(drill)); v.SetNet(net); v.SetLocked(True)
        self.b.Add(v)
        self.count += 1

    @staticmethod
    def stab(k):
        return k["stab"] and k["w"] >= k["h"]

    def dipped(self, k):
        """A stabilised key's lines dip south of its holes in one piece, unless the stabiliser holes of a key in
        the next row are in the way there (`right`: Enter above Shift); then they come back up between its own
        two holes and the middle of the cell is as on any key."""
        if not self.stab(k):
            return False
        if k["id"] not in self._dip:
            self._dip[k["id"]] = all(self.clear([self.P(k, -15.3, y), self.P(k, 15.3, y)], 0.4) for y in (ROW_DIP, RET_DIP))
        return self._dip[k["id"]]

    def lane(self, k, y, dip, grow=0.0):
        """West-to-east line through a key's cell at y, dipping to `dip` under a stabiliser."""
        hw = k["w"] * PITCH / 2
        if self.stab(k):
            a, m = 14.6 + grow, 9.0 - grow
            mid = [(-a, dip), (a, dip)] if self.dipped(k) else [(-a, dip), (-m - 1.0, dip), (-m, y), (m, y), (m + 1.0, dip), (a, dip)]
            return [(-hw, y), (-a - 1.0, y)] + mid + [(a + 1.0, y), (hw, y)]
        return [(-hw, y), (hw, y)]

    @staticmethod
    def join(pts, more):
        """Append the next cell's points; where the two cells do not quite meet (0.45-1.5 mm), one shared point
        instead of a kink, so that parallel lines stay parallel across the border."""
        if pts and more and 0.45 < math.hypot(more[0][0] - pts[-1][0], more[0][1] - pts[-1][1]) < 1.5:
            pts[-1] = ((pts[-1][0] + more[0][0]) / 2, (pts[-1][1] + more[0][1]) / 2)
            more = more[1:]
        pts += more

    def clear(self, pts, gap):
        """True if the polyline keeps `gap` from every stabiliser hole."""
        for k in self.keys:
            if not k["stab"]:
                continue
            turn = -90 if k["h"] > k["w"] else 0               # as placed: the large holes of a vertical one are east
            for hx, hy, hr in STAB_HOLES:
                for sx in (-1, 1):
                    dx, dy = rot(sx * hx, hy, k["rot"] + turn)
                    c = (k["x"] + dx, k["y"] + dy)
                    for p, q in zip(pts, pts[1:]):
                        vx, vy = q[0] - p[0], q[1] - p[1]
                        t = max(0.0, min(1.0, ((c[0] - p[0]) * vx + (c[1] - p[1]) * vy) / (vx * vx + vy * vy or 1)))
                        if math.hypot(p[0] + t * vx - c[0], p[1] + t * vy - c[1]) < hr + gap:
                            return False
        return True

    def step(self, a, b):
        """True if b, a's east neighbour in the row, is a tall key half a pitch south of the row (STEP)."""
        dx, dy = rot(b["x"] - a["x"], b["y"] - a["y"], -a["rot"])
        if b["h"] <= 1 or abs(dy) < 3.0:
            return False
        if abs(dy - PITCH / 2) > 0.1 or abs(dx - PITCH) > 0.1 or a["rot"] != b["rot"]:
            print(f"WARNING {a['id']} -> {b['id']}: the step pattern is drawn for a key one pitch east, half a pitch south")
        return True

    def front_ok(self, net, pts, width=W_SIG):
        """True if a front-side polyline keeps the board rules from every hole, LED window, via, front track of
        another net and the board edge (sampled every 0.15 mm, a little more than the rules ask)."""
        if self._obs is None:
            holes, wins = [], []
            for fp in self.b.GetFootprints():
                for pad in fp.Pads():
                    d = pcbnew.ToMM(pad.GetDrillSize().x)
                    if d > 0:
                        q = pad.GetPosition()
                        cu = pcbnew.ToMM(pad.GetBoundingBox().GetWidth()) if pad.GetNetCode() else 0
                        holes.append((pcbnew.ToMM(q.x), pcbnew.ToMM(q.y), max(d, cu) / 2))
                if fp.GetReference().startswith("LED"):
                    q = fp.GetPosition()
                    wins.append((pcbnew.ToMM(q.x), pcbnew.ToMM(q.y), fp.GetOrientationDegrees()))
            self._obs = holes, wins
        holes, wins = self._obs
        name = net.GetNetname()
        vias, segs = [], []
        for t in self.b.GetTracks():
            if t.GetNetname() == name:
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                vias.append((pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)))
            elif t.GetLayer() == F:
                segs.append((pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y), pcbnew.ToMM(t.GetEnd().x),
                             pcbnew.ToMM(t.GetEnd().y), pcbnew.ToMM(t.GetWidth()) / 2))
        h = width / 2
        for p, q in zip(pts, pts[1:]):
            ln = math.hypot(q[0] - p[0], q[1] - p[1])
            for i in range(int(ln / 0.15) + 2):
                f = min(1.0, i * 0.15 / ln) if ln else 0.0
                x, y = p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f
                self.why = f"({x:.1f}, {y:.1f})"
                if any(n[0] * x + n[1] * y > d - 0.4 - h for n, d in self.lines.values()):
                    return False
                if any(math.hypot(x - hx, y - hy) < hr + 0.3 + h for hx, hy, hr in holes):
                    return False
                if any(math.hypot(x - vx, y - vy) < 0.3 + 0.22 + h for vx, vy in vias):
                    return False
                for wx, wy, wa in wins:
                    if abs(x - wx) < 4 and abs(y - wy) < 4:
                        lx, ly = rot(x - wx, y - wy, wa)
                        if abs(lx) < 1.7 + 0.35 + h and abs(ly) < 1.5 + 0.35 + h:
                            return False
                for x1, y1, x2, y2, hw in segs:
                    vx, vy = x2 - x1, y2 - y1
                    t = max(0.0, min(1.0, ((x - x1) * vx + (y - y1) * vy) / (vx * vx + vy * vy or 1)))
                    if math.hypot(x1 + t * vx - x, y1 + t * vy - y) < hw + h + 0.22:
                        return False
        return True

    def rows(self, field):
        out = {}
        for k in self.keys:
            out.setdefault(k[field], []).append(k)
        return {r: sorted(ks, key=lambda k: k["x"]) for r, ks in sorted(out.items())}

    # the pattern -------------------------------------------------------------------------------
    def cell(self, k):
        P = lambda x, y: self.P(k, x, y)
        (sx, sy), n_net = self.pad(k, "SW", "2")
        (ax, ay), _ = self.pad(k, "D", "2")
        self.track(n_net, [P(ax, sy), P(ax, ay)], W_SIG)
        (cx, cy), row = self.pad(k, "D", "1")
        self.track(row, [P(cx, cy), P(cx, ROW_DIP if self.dipped(k) else ROW_Y)], W_SIG)
        (px, py), col = self.pad(k, "SW", "1")
        self.track(col, [P(px, py), P(*COL_VIA)], W_SIG)
        self.via(col, P(*COL_VIA))
        if "LED" not in self.fp[k["id"]]:
            return
        (gx, gy), gnd = self.pad(k, "CL", "2")
        (lx, ly), _ = self.pad(k, "LED", "1")
        self.track(gnd, [P(*GND_VIA), P(lx - 1.2, ly), P(lx, ly)], W_GND)
        self.via(gnd, P(*GND_VIA))
        (vx, vy), v5 = self.pad(k, "CL", "1")
        (ex, ey), _ = self.pad(k, "LED", "3")
        # up at ex + 1.7, not further east: the strip router needs the gap to the diode for its via onto the row trunk
        self.track(v5, [P(*IN_5V), P(IN_5V[0], WRAP_Y), P(ex + 1.7, WRAP_Y), P(ex + 1.7, vy), P(vx, vy)], W_5V)
        self.track(v5, [P(ex, ey), P(ex + 1.7, ey)], W_5V)

    def row_trunks(self):
        for ks in self.rows("row").values():
            pts, net = [], None
            for i, k in enumerate(ks):
                (cx, _), net = self.pad(k, "D", "1")
                yk = ROW_DIP if self.dipped(k) else ROW_Y
                ln = self.lane(k, ROW_Y, ROW_DIP)
                ln = [p for p in ln if p[0] < cx] + [(cx, yk)] + [p for p in ln if p[0] > cx]
                if i == 0:
                    ln = [p for p in ln if p[0] >= cx]
                if i == len(ks) - 1 or self.step(k, ks[i + 1]):
                    ln = [p for p in ln if p[0] <= cx]
                if i and self.step(ks[i - 1], k):
                    ln = [STEP["row"], (STEP["row"][0], ROW_Y)] + ln[1:]
                self.join(pts, [self.P(k, *p) for p in ln])
            self.track(net, pts, W_SIG)

    def col_path(self, a, b, ya):
        """Plain column link: down a's border to ya, straight across to b's border, down to b's via."""
        mid = self.P(a, COL_VIA[0], ya)
        ml = rot(mid[0] - b["x"], mid[1] - b["y"], -b["rot"])        # that point in the lower key's frame
        return [self.P(a, *COL_VIA), mid, self.P(b, COL_VIA[0], ml[1]), self.P(b, *COL_VIA)]

    def col_options(self, a, b):
        """Shapes for a column link the plain pattern does not make, in the order they are tried. The lanes come
        first and the columns are taken west to east, so that runs side by side nest without crossing."""
        loc = lambda k, p: rot(p[0] - k["x"], p[1] - k["y"], -k["rot"])
        for yb in COL_LANES:                                    # a's border extended to a lane along b's rear cell edge
            y0, y1 = loc(b, self.P(a, COL_VIA[0], 0.0))[1], loc(b, self.P(a, COL_VIA[0], 1.0))[1]
            t = (yb - y0) / (y1 - y0)
            if t > COL_VIA[1] + 1.0:
                yield [self.P(a, *COL_VIA), self.P(a, COL_VIA[0], t), self.P(b, COL_VIA[0], yb), self.P(b, *COL_VIA)]
        for ya in COL_YS:
            yield self.col_path(a, b, ya)
        between = [k for k in self.keys if a["prow"] < k["prow"] < b["prow"]]
        if between:                                             # through the cell of a key in the row(s) between
            c = ((a["x"] + b["x"]) / 2, (a["y"] + b["y"]) / 2)
            m = min(between, key=lambda k: math.hypot(k["x"] - c[0], k["y"] - c[1]))
            for xm in COL_MID:
                for ya in COL_YS:
                    for ym in COL_YS:
                        p1 = self.P(a, COL_VIA[0], ya)
                        p3 = self.P(m, xm, ym)
                        yield [self.P(a, *COL_VIA), p1, self.P(m, xm, loc(m, p1)[1]), p3,
                               self.P(b, COL_VIA[0], loc(b, p3)[1]), self.P(b, *COL_VIA)]

    def columns(self):
        later = []
        for ks in self.rows("col").values():
            ks = sorted(ks, key=lambda k: k["row"])
            for a, b in zip(ks, ks[1:]):
                _, net = self.pad(a, "SW", "1")
                for ya in COL_YS:
                    pts = self.col_path(a, b, ya)
                    if self.clear(pts, 0.5):
                        break
                if math.hypot(pts[2][0] - pts[1][0], pts[2][1] - pts[1][1]) < 1.25 * PITCH and self.front_ok(net, pts):
                    self.track(net, pts, W_SIG, F)
                else:                                           # a long run sideways, or something in the way
                    later.append((a, b, net))
        for a, b, net in later:                                 # after the plain ones, so that these see them
            stops = []
            for n, pts in enumerate(self.col_options(a, b)):
                if self.front_ok(net, pts):
                    self.track(net, pts, W_SIG, F)
                    print(f"column {net.GetNetname()} {a['id']} -> {b['id']}: option {n}")
                    break
                stops.append(self.why)
            else:
                print(f"WARNING column {net.GetNetname()} {a['id']} -> {b['id']}: no clear path, left open; blocked at {' '.join(stops)}")

    def leds(self):
        leds = sorted((k for k in self.keys if k.get("led") is not None), key=lambda k: k["led"])
        prow = self.rows("prow")
        for a, b in zip(leds, leds[1:]):
            (ox, oy), net = self.pad(a, "LED", "4")
            (ix, iy), _ = self.pad(b, "LED", "2")
            out = [(ox, oy), (ox + 0.85, oy), (ox + 1.1, DIODE_CH)]
            into = [(-5.6, CAP_CH), (ix - 1.6, iy), (ix, iy)]
            if a["prow"] == b["prow"] and self.step(a, b):
                (ta, tb) = STEP["data"]
                pts = [self.P(a, *p) for p in out + [(ta[0], DIODE_CH), ta]] + [self.P(b, *p) for p in [tb, (tb[0], CAP_CH)] + into]
            elif a["prow"] == b["prow"]:
                pts = [self.P(a, *p) for p in out + [(7.7, DIODE_CH)]] + [self.P(b, *p) for p in [(-8.0, CAP_CH)] + into]
            else:                                               # end of a row: back west along the return line
                ks = prow[a["prow"]]
                ya = RET_DIP if self.dipped(a) else RET_Y
                pts = [self.P(a, *p) for p in out + [(8.3, DIODE_CH), (8.9, DIODE_CH + 0.6), (8.9, ya)]]
                for j, k in reversed(list(enumerate(ks))):
                    ln = [p for p in reversed(self.lane(k, RET_Y, RET_DIP, 0.7)) if k is not a or p[0] < 8.9]
                    if j and self.step(ks[j - 1], k):           # north in the gap west of the tall key
                        ln = ln[:-1] + [(STEP["ret"][1][0], RET_Y), STEP["ret"][1]]
                    if j < len(ks) - 1 and self.step(k, ks[j + 1]):
                        ln = [(STEP["ret"][0], RET_Y)] + [p for p in ln if p[0] < STEP["ret"][0]]
                    self.join(pts, [self.P(k, *p) for p in ln])
                pts.append(self.P(ks[0], -ks[0]["w"] * PITCH / 2 - 0.5, RET_Y))
                xw = -b["w"] * PITCH / 2 - 0.5
                sb = rot(pts[-1][0] - b["x"], pts[-1][1] - b["y"], -b["rot"])
                if sb[0] > xw + 0.3:                            # the next row starts further west: along the row gap first,
                    pts.append(self.P(b, xw, sb[1]))            # not across that key's corner
                pts += [self.P(b, *p) for p in [(xw, CAP_CH - 1.4), (xw + 1.4, CAP_CH)] + into]
            self.track(net, pts, W_SIG)
        tp = next((f for f in self.b.GetFootprints() if f.GetReference().startswith("TP")
                   and f.Pads()[0].GetNetname().endswith("LED_DOUT")), None)
        if tp:                                                  # test pad behind the last LED
            a = leds[-1]
            (ox, oy), net = self.pad(a, "LED", "4")
            tx, ty = self.local(a, tp.Pads()[0])
            self.track(net, [self.P(a, *p) for p in [(ox, oy), (ox + 0.85, oy), (ox + 1.1, DIODE_CH), (8.3, DIODE_CH),
                                                     (tx, ty)]], W_SIG)
        # +5V_LED: along each row, then the bus along the west edge
        taps = []
        for ks in prow.values():
            ks = [k for k in ks if "LED" in self.fp[k["id"]]]
            for a, b in zip(ks, ks[1:]):
                (ex, ey), net = self.pad(a, "CL", "1")
                vx, vy = IN_5V
                if self.step(a, b):
                    (ta, tb) = STEP["v5"]
                    mid = [self.P(a, ta[0], DIODE_5V), self.P(a, *ta), self.P(b, *tb), self.P(b, tb[0], vy)]
                else:
                    mid = [self.P(a, 7.7, DIODE_5V), self.P(b, vx - 1.5, vy)]
                self.track(net, [self.P(a, ex, ey), self.P(a, ex + 0.5, DIODE_5V)] + mid + [self.P(b, vx, vy)], W_5V)
            _, net = self.pad(ks[0], "CL", "1")
            vx, vy = IN_5V
            taps.append((self.P(ks[0], vx, vy), net, ks[0]))
        wn, wd = self.lines["outer" if self.inner > 0 else "inner"]
        straight = abs(wn[1]) < 1e-9
        if straight:                                            # the drawn edge (with its line width), as `left` was routed
            wd = -pcbnew.ToMM(self.b.GetBoardEdgesBoundingBox().GetLeft())
        bus = (wn, wd - BUS_X)
        ends = []
        rail = self.name in RAIL                                # switch beside the bus: its copper is in port_copper
        for p, net, k in taps:                                  # straight west; along the key's own row where the edge is slanted
            if straight:
                e = (-bus[1], p[1])
            else:
                u = rot(-1, 0, k["rot"])
                lam = (bus[1] - wn[0] * p[0] - wn[1] * p[1]) / (wn[0] * u[0] + wn[1] * u[1])
                e = (p[0] + u[0] * lam, p[1] + u[1] * lam)
            ends.append(e)
            self.track(net, [p, e], W_5V)
        net = taps[0][1]
        # feed: rail switch output and bulk capacitor -> along the feed lane of the strip -> down the bus
        at, st, ft = self.at, self.st, self.feed_t
        sx = lambda q: self.inner * rot(pcbnew.ToMM(q.x) - self.origin[0], pcbnew.ToMM(q.y) - self.origin[1], -self.phi)[0]
        sgn = lambda v: 1 if v >= 0 else -1
        nr, dr = self.lines["rear"]
        if rail:
            self.track(net, [meet(bus, (nr, dr - REAR + RAIL_T)), max(ends, key=lambda e: e[1])], W_BUS)
            return
        sw = next(f for f in self.b.GetFootprints() if "TPS22918" in f.GetValue())
        outs = sorted((st(p) for p in sw.Pads() if p.GetNetname() == net.GetNetname()), key=lambda q: q[1])
        bulk = max((p for f in self.b.GetFootprints() if f.GetReference()[0] == "C" and not f.GetReference().startswith("CL")
                    for p in f.Pads() if p.GetNetname() == net.GetNetname()), key=lambda p: p.GetBoundingBox().GetHeight())
        sc, tc = st(bulk)
        top = meet(bus, (nr, dr - REAR + (tc if self.feed_bulk else ft)))
        self.track(net, [top, max(ends, key=lambda e: e[1])], W_BUS)
        s6, t6 = outs[0]
        sd = s6 + 2.4 * sgn(s6 - sx(sw.GetPosition()))          # the output pin's column, clear of the package
        small = []                                              # the rail's small capacitor(s): up to the lane, 1.4 mm beside the pad column
        for f in self.b.GetFootprints():
            for p in f.Pads():
                if f.GetReference()[0] == "C" and not f.GetReference().startswith("CL") and p.GetNetname() == net.GetNetname() \
                        and p.GetPosition() != bulk.GetPosition():
                    s2, t2 = st(p)
                    small.append((s2, t2, s2 + 1.4 * sgn(s2 - sx(f.GetPosition()))))
        s0 = self.inner * rot(top[0] - self.origin[0], top[1] - self.origin[1], -self.phi)[0]
        stops = {sc, sd}
        stops |= {sr for _, _, sr in small if not min(stops | {s0}) <= sr <= max(stops | {s0})}
        if self.feed_bulk:                                      # bus -> bulk capacitor's pad; the lane starts at the capacitor's riser
            self.track(net, [top, at(sc, tc)], W_BUS)
        self.track(net, ([] if self.feed_bulk else [top]) + [at(v, ft) for v in sorted(stops, key=lambda v: abs(v - s0))], W_BUS)
        self.track(net, [at(sd, ft), at(sd, t6), at(s6, t6)], W_BUS)
        self.track(net, [at(s6, t6), at(*outs[-1])], 0.5)
        self.track(net, [at(sc, ft), at(sc, tc)], W_BUS)
        seats = [(sx(f.GetPosition()), st(f)[1]) for f in self.b.GetFootprints()
                 if "MountingHole" in f.GetFPID().GetUniStringLibItemName()]
        for s2, t2, sr in small:
            riser = [at(s2, t2), at(sr, t2)]
            for hs, ht in seats:                                # a riser that passes a strip hole's seat steps away from it
                if abs(sr - hs) < SEAT_R + 0.25 and t2 < ht < ft + SEAT_R:      # (user, 2026-11-23: left H7, 0.85 mm)
                    to = hs + sgn(sr - hs) * (SEAT_R + 0.25)
                    riser += [at(sr, ht - 3.4), at(to, ht - 3.4 + abs(to - sr))]
                    sr = to
            self.track(net, riser + [at(sr, ft)], 0.5)

    def at(self, s, t):
        """Strip frame (as tools/pcb_keys.py place_strip): s from the outer board edge, t rearwards from the cap line."""
        dx, dy = rot(self.inner * s, -t, self.phi)
        return self.origin[0] + dx, self.origin[1] + dy

    def st(self, pad):
        p = pad.GetPosition()
        v = rot(pcbnew.ToMM(p.x) - self.origin[0], pcbnew.ToMM(p.y) - self.origin[1], -self.phi)
        return self.inner * v[0], -v[1]

    def row_risers(self):
        """The bottom row to the expander on the front side (the strip router does not find this one): from a via at
        the east end of its trunk to the inner edge, north along it, west between the F-row caps and the bay header,
        to a via in front of the expander pin. The other rows are near enough for the strip router; a scripted
        riser for each of them (tried: lanes behind the bay header) fences the expander in on the front side.
        Along the east edge: the split edge on `left` and `numpad`, the outer edge on `right`."""
        n, d = self.lines["inner" if self.inner > 0 else "outer"]
        nr, dr = self.lines["rear"]
        rows = self.rows("row")
        for i, r in enumerate(sorted(rows, reverse=True)[:1]):
            k = rows[r][-1]
            (cx, _), net = self.pad(k, "D", "1")
            off, lane = 0.7, 0.6
            v0 = self.P(k, cx, ROW_DIP if self.dipped(k) else ROW_Y)
            lead = [v0] + ([self.P(k, 14.6, ROW_DIP), self.P(k, 15.6, ROW_Y)] if self.dipped(k) else [])   # back up, clear of the front holes
            u, q = rot(1, 0, k["rot"]), lead[-1]
            lam = (d - off - n[0] * q[0] - n[1] * q[1]) / (n[0] * u[0] + n[1] * u[1])
            p1 = (q[0] + u[0] * lam, q[1] + u[1] * lam)
            p2 = meet((n, d - off), (nr, dr - REAR + lane))
            pad = next(p for f in self.b.GetFootprints() if "MCP23S17" in f.GetValue() for p in f.Pads()
                       if p.GetNetname() == net.GetNetname())
            sp, tp = self.st(pad)
            p4 = self.at(sp, tp - 2.2)
            if not self.front_ok(net, lead + [p1, p2, self.at(sp, lane), p4]):
                print(f"WARNING riser {net.GetNetname()}: not clear on the front side, check DRC")
            self.track(net, lead + [p1, p2, self.at(sp, lane), p4], W_SIG, F)
            self.via(net, v0)
            self.via(net, p4)
            self.track(net, [p4, self.at(sp, tp)], W_SIG)

    def pullups(self):
        """Where the pull-ups have their +3V3 pads at the rear (`right`): the +3V3 link along the row, and a fan from
        each signal pad to its pin in the expander's rear pin row. The strip router left these open, run after run."""
        pins = {p.GetNetname(): p for f in self.b.GetFootprints() if "MCP23S17" in f.GetValue() for p in f.Pads()}
        rail = []
        for f in self.b.GetFootprints():
            pads = {p.GetNetname(): p for p in f.Pads()}
            if f.GetValue() != "10k" or "/+3V3" not in pads or len(pads) != 2:
                continue
            v, (name, sig) = pads.pop("/+3V3"), next(iter(pads.items()))
            (s1, t1), (s2, t2) = self.st(v), self.st(sig)
            if t1 < t2 + 0.5:
                continue
            rail.append((s1, t1, v.GetNet()))
            pin = pins.get(name)
            if pin is None:
                continue
            (sp, tp), (_, tc) = self.st(pin), self.st(pin.GetParentFootprint())
            if tp > tc:
                self.track(sig.GetNet(), [self.at(s2, t2), self.at(sp, tp + 1.5), self.at(sp, tp)], W_SIG)
        rail.sort()
        for (sa, ta, net), (sb, tb, _) in zip(rail, rail[1:]):
            self.track(net, [self.at(sa, ta), self.at(sb, tb)], 0.3)

    def decouple(self):
        """Expander VDD and VSS pins straight to the 100 n in front of them (tools/pcb_keys.py place_strip)."""
        xy = lambda p: (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
        caps = [p for f in self.b.GetFootprints() if f.GetValue() == "100n" and not f.GetReference().startswith("CL")
                for p in f.Pads()]
        for f in self.b.GetFootprints():
            if "MCP23S17" not in f.GetValue():
                continue
            for num in ("9", "10"):
                pin = f.FindPadByNumber(num)
                near = min((c for c in caps if c.GetNetname() == pin.GetNetname()), key=lambda c: math.dist(xy(c), xy(pin)))
                if math.dist(xy(near), xy(pin)) > 5.0:
                    print(f"WARNING {f.GetReference()} pin {num}: no 100 n within 5 mm")
                    continue
                self.track(pin.GetNet(), [xy(pin), xy(near)], W_GND)

    def field(self):
        for k in self.keys:
            self.cell(k)
        self.row_trunks()
        self.columns()
        self.leds()
        self.row_risers()
        self.pullups()
        self.decouple()


# ---- the USB-C port on the key board (2026-12-16) ----------------------------------------------------------------------
# Frame as tools/pcb_keys.py PORT: x from the receptacle's centre line, t rearwards from the F-row cap line. The whole port
# is drawn here and locked; the strip router gets a fence round it and only joins the header pins to the expander.
# Two layers do it because every signal of a Type-C receptacle has a pin on each side of the centre (both tied, spec 1):
# the A row (SMD, back) leaves towards the keys on the back, the B row (through-pins) on the front, and each net's tie is
# a west-east lane on the front, t 13.65 to 16, that ends in a via on the net's A-row track. Lanes nest, outermost pin =
# lane furthest from the receptacle, so none cross. Each net goes on from the side its header pin is on: LED data and CC1,
# CS, INT to U21 on the left, SCK, MISO, MOSI, CC2 to U22 on the right. B8 (LED data) and B5 (CC2) stand in the rear pin
# row with 0.15 mm to their neighbours: they leave under the receptacle's body and go round its shell pins, on the front.
# Every conductor enters its array pad before it goes anywhere else (tools/esd_stub.py). 0.15 mm gaps where it is tight
# (rule area PORT).
_F, _B = pcbnew.F_Cu, pcbnew.B_Cu
PORT_TRACKS = [                                 # on every board with the port
    # tie + way to the array, receptacle end first
    ("CS_CONN", _B, 0.2, [(-0.25, 16.82), (-0.25, 16.1), (-0.3, 16.0), (-0.3, 10.9), (-0.6, 10.6), (-3.7, 10.6)]),
    ("CS_CONN", _F, 0.2, [(0.4, 18.03), (0.4, 17.5), (-0.3, 16.8), (-0.3, 16.0)]),
    ("INT_CONN", _B, 0.2, [(0.25, 16.82), (0.25, 16.2), (0.35, 16.1), (0.35, 10.3), (0.0, 9.95), (-5.65, 9.95), (-6.3, 10.6)]),
    ("INT_CONN", _F, 0.2, [(-0.4, 18.03), (-0.4, 17.5), (-0.95, 16.95), (-0.95, 15.75), (-0.65, 15.45), (0.35, 15.45)]),
    ("CC1", _B, 0.2, [(-0.75, 16.82), (-0.75, 16.5), (-0.85, 16.4), (-0.85, 12.7), (-1.15, 12.4), (-3.2, 12.4), (-3.7, 12.5)]),
    ("LED_DIN", _B, 0.2, [(0.75, 16.82), (0.75, 16.2), (0.95, 16.0), (0.95, 13.8), (0.9, 13.65)]),
    ("LED_DIN", _F, 0.2, [(0.9, 13.65), (-4.85, 13.65)]),
    ("LED_DIN", _F, 0.2, [(-0.8, 18.73), (-0.8, 19.64), (-4.85, 19.64), (-4.85, 13.65), (-5.3, 13.65), (-5.5, 13.85)]),
    ("LED_DIN", _B, 0.2, [(-5.5, 13.85), (-5.9, 13.45), (-6.3, 12.95), (-6.3, 12.5)]),
    ("MISO_CONN", _F, 0.15, [(1.6, 18.73), (1.84, 18.39), (1.84, 16.8)]),
    ("MISO_CONN", _F, 0.2, [(1.84, 16.8), (2.0, 16.5), (2.0, 15.2), (1.7, 14.9), (-1.6, 14.9), (-2.15, 15.45)]),
    ("MISO_CONN", _B, 0.2, [(-1.75, 16.82), (-1.75, 16.3), (-2.15, 15.9), (-2.15, 15.45)]),
    ("MISO_CONN", _B, 0.2, [(2.0, 15.5), (2.0, 12.5), (2.35, 12.15), (7.7, 12.15)]),
    ("MOSI", _F, 0.15, [(2.4, 18.73), (2.16, 18.39), (2.16, 17.4), (2.55, 17.0)]),
    ("MOSI", _F, 0.2, [(2.55, 17.0), (2.55, 14.9), (2.2, 14.55), (-2.4, 14.55), (-2.75, 14.9)]),
    ("MOSI", _B, 0.2, [(-2.25, 16.82), (-2.25, 16.3), (-2.75, 15.8), (-2.75, 14.9)]),
    ("MOSI", _F, 0.2, [(2.55, 15.8), (4.4, 15.8), (8.05, 12.15), (9.2, 12.15)]),
    ("MOSI", _B, 0.2, [(9.2, 12.15), (10.3, 12.15)]),
    ("SCK", _F, 0.2, [(-2.4, 18.73), (-2.08, 18.35), (-2.05, 18.0), (-2.05, 17.5), (-3.3, 16.25), (-3.3, 14.5), (-3.0, 14.2), (2.85, 14.2), (3.0, 14.05)]),
    ("SCK", _B, 0.2, [(2.25, 16.82), (2.25, 16.3), (2.65, 15.9), (2.65, 14.4), (3.0, 14.05), (7.7, 14.05)]),
    ("CC2", _F, 0.2, [(0.8, 18.73), (0.8, 19.64), (4.85, 19.64), (4.85, 16.6), (7.4, 14.05), (9.2, 14.05)]),
    ("CC2", _B, 0.2, [(9.2, 14.05), (10.3, 14.05)]),
    # behind the arrays
    ("CS_CONN", _B, 0.2, [(-3.7, 10.6), (-3.1, 10.75), (-2.6, 11.25), (-2.6, 11.35)]),
    ("CS_CONN", _F, 0.2, [(-2.6, 11.35), (-2.45, 11.2), (0.9, 11.2), (1.1, 11.4)]),
    ("CS_CONN", _B, 0.2, [(1.1, 11.4), (1.2, 10.4)]),
    ("CS", _B, 0.25, [(3.2, 10.4), (2.52, 9.72), (2.52, 8.27)]),
    ("INT_CONN", _B, 0.2, [(-6.3, 10.6), (-7.95, 10.6), (-8.35, 10.2)]),
    ("CC1", _B, 0.2, [(-3.7, 12.5), (-3.7, 14.1), (-4.1, 14.5), (-6.2, 14.5), (-6.6, 14.9)]),
    ("CC2", _B, 0.2, [(10.3, 14.05), (12.3, 14.05)]),
    ("LED_DIN", _B, 0.2, [(-6.3, 12.5), (-5.5, 12.1), (-4.7, 11.3), (-4.7, 11.0)]),
    ("LED_DIN", _F, 0.2, [(-4.7, 11.0), (-2.56, 8.86), (-2.56, 8.27)]),
    ("MISO_CONN", _B, 0.2, [(7.7, 12.15), (7.1, 11.55), (7.1, 10.2)]),
    ("MISO", _B, 0.2, [(5.1, 10.2), (4.3, 9.4), (3.79, 8.89), (3.79, 7.0), (5.06, 5.73)]),
    ("MOSI", _B, 0.2, [(10.3, 12.15), (10.3, 11.2)]),
    ("MOSI", _F, 0.25, [(10.3, 11.2), (9.1, 10.0), (6.2, 10.0), (5.06, 8.86), (5.06, 8.27)]),
    ("SCK", _B, 0.2, [(7.7, 14.05), (8.2, 14.05), (8.55, 13.7), (8.55, 9.55), (7.6, 8.6), (7.6, 8.27)]),
    # supply: the two pin pairs to a 1.3 mm bar on the front (36 LEDs at full white: 1.3 A), the TVS at its end, header pins 1 and 2
    ("+5V", _B, 0.3, [(-1.25, 16.82), (-1.2, 18.03)]),
    ("+5V", _B, 0.3, [(1.25, 16.82), (1.2, 18.03)]),
    ("+5V", _B, 0.3, [(-1.25, 16.82), (-1.25, 14.8), (-1.5, 14.4)]),
    ("+5V", _B, 0.5, [(-1.5, 14.4), (-1.5, 13.3), (-1.7, 13.0), (-2.5, 13.0)]),
    ("+5V", _B, 0.3, [(1.25, 16.82), (1.25, 16.3), (1.35, 16.2), (1.35, 15.0), (1.5, 14.8), (1.5, 13.3), (1.45, 13.0), (1.45, 12.2)]),
    ("+5V", _F, 1.3, [(1.15, 12.55), (-7.1, 12.55)]),
    ("+5V", _B, 0.3, [(-7.4, 13.0), (-8.31, 13.0), (-8.31, 12.2), (-7.4, 12.2)]),
    ("+5V", _B, 0.4, [(11.66, 7.65), (10.6, 7.65), (10.6, 9.55), (11.66, 9.55), (12.1, 11.5)]),
    ("+3V3_LDO", _B, 0.4, [(13.94, 7.65), (13.8, 5.7), (14.45, 3.4)]),
    # the regulator's input (under 0.1 A) and its output over D2 to the CS pull-up
    ("+5V", _F, 0.3, [(1.45, 12.2), (2.5, 11.15), (9.3, 11.15), (10.2, 12.2), (10.75, 12.75), (12.06, 12.75)]),
    ("+5V", _B, 0.4, [(12.06, 12.75), (12.06, 11.5)]),
    ("CS", _B, 0.25, [(2.52, 8.27), (1.25, 7.0), (1.25, 3.3)]),
    ("GND", _B, 0.4, [(-1.14, 3.3), (-1.9, 4.4), (-2.56, 5.73)]),
    ("GND", _B, 0.2, [(-2.75, 16.82), (-2.8, 18.03)]),
    ("GND", _B, 0.2, [(2.75, 16.82), (2.8, 18.03)]),
    ("GND", _B, 0.2, [(1.75, 16.82), (1.75, 17.54), (2.8, 18.03)]),
    ("GND", _B, 0.3, [(-6.3, 11.55), (-7.2, 11.55), (-7.35, 11.4)]),
    ("GND", _B, 0.3, [(7.7, 13.1), (6.2, 13.1)]),
    ("GND", _B, 0.3, [(11.66, 8.6), (12.75, 8.6)]),
    ("GND", _B, 0.3, [(-10.09, 13.2), (-10.09, 11.9)]),
    ("GND", _B, 0.4, [(-9.2, 12.55), (-10.09, 12.55)]),
    ("GND", _B, 0.4, [(-10.09, 13.2), (-10.5, 13.7)]),
    ("GND", _B, 0.4, [(-10.09, 11.9), (-10.9, 11.5)]),
]
PORT_VIAS = [("CS_CONN", -0.3, 16.0), ("INT_CONN", 0.35, 15.45), ("LED_DIN", 0.9, 13.65), ("LED_DIN", -5.5, 13.85),
             ("MISO_CONN", -2.15, 15.45), ("MISO_CONN", 2.0, 15.5), ("MOSI", -2.75, 14.9), ("MOSI", 9.2, 12.15),
             ("SCK", 3.0, 14.05), ("CC2", 9.2, 14.05), ("CS_CONN", -2.6, 11.35), ("CS_CONN", 1.1, 11.4), ("LED_DIN", -4.7, 11.0),
             ("MOSI", 10.3, 11.2), ("+5V", -1.7, 13.0), ("+5V", -2.5, 13.0), ("+5V", 1.45, 13.0), ("+5V", 1.45, 12.2),
             ("+5V", -7.4, 13.0), ("+5V", -7.4, 12.2), ("+5V", 12.06, 12.75), ("GND", -7.35, 11.4), ("GND", 6.2, 13.1),
             ("GND", 12.75, 8.6), ("GND", -10.5, 13.7), ("GND", -10.9, 11.5)]
WEST_TRACKS = [                                 # `left` and `numpad`: the chips are on the header's -x side, same places in this frame
    ("INT", _B, 0.25, [(-10.35, 10.2), (-12.3, 10.3)]),
    ("+3V3", _B, 0.3, [(-12.3, 8.3), (-13.0, 8.3), (-13.6, 8.9), (-13.6, 13.0)]),
    ("+5V", _F, 0.8, [(-6.2, 12.55), (-6.2, 9.37), (-5.1, 8.27), (-5.1, 5.73)]),
    # the feed to the LED rail switch U10 (2026-12-16): on the front along the rear edge, between the screws H3 and H6. The
    # autorouter left it open on five runs of five and the finishing pass closed it with 0.2 mm track (0.2 ohm at 1.3 A);
    # tools/power_path.py checks its width
    ("+5V", _F, 1.2, [(-7.1, 12.6), (-14.25, 12.6), (-14.25, 14.5)]),
    ("+5V", _F, 0.85, [(-14.25, 14.5), (-14.25, 22.2)]),        # what the two screw seats leave
    ("+3V3", _B, 0.4, [(11.18, 3.37), (11.0, 3.3), (5.0, 3.3), (5.0, 2.2), (4.7, 1.9), (-7.5, 1.9), (-8.2, 2.6), (-8.2, 5.2)]),
    ("CS", _B, 0.25, [(0.94, 3.3), (3.0, 3.3)]),
    # header to expander (2026-12-16): down from the header on the front, west in lanes 0.4 mm apart (the westernmost pin
    # nearest to the header), up again at x -15 to -18.25, then on the back under the expander, each to its pin. The
    # autorouter left MOSI and SCK open on most runs and the finishing pass led them round the board's edge (100 mm) and
    # joined SCK at the receptacle, its ESD array on a 16 mm stub
    ("+3V3", _F, 0.25, [(-0.02, 5.72), (-0.02, 4.75), (-0.22, 4.55), (-7.0, 4.55), (-7.65, 5.2), (-14.7, 5.2), (-15.0, 5.5), (-15.0, 6.2)]),
    ("CS", _F, 0.2, [(2.52, 8.27), (1.25, 7.0), (1.25, 4.3), (1.05, 4.1), (-15.45, 4.1), (-15.65, 4.3), (-15.65, 6.85)]),
    ("INT", _F, 0.2, [(2.52, 5.73), (2.52, 3.9), (2.32, 3.7), (-16.1, 3.7), (-16.3, 3.9), (-16.3, 9.45)]),
    ("MOSI", _F, 0.2, [(5.06, 8.27), (3.79, 7.0), (3.79, 3.5), (3.59, 3.3), (-16.75, 3.3), (-16.95, 3.5), (-16.95, 8.15)]),
    ("MISO", _F, 0.2, [(5.06, 5.73), (5.06, 3.1), (4.86, 2.9), (-17.4, 2.9), (-17.6, 3.1), (-17.6, 8.8)]),
    ("SCK", _F, 0.2, [(7.6, 8.27), (6.33, 7.0), (6.33, 2.7), (6.13, 2.5), (-18.05, 2.5), (-18.25, 2.7), (-18.25, 7.5)]),
    ("+3V3", _B, 0.3, [(-15.0, 6.2), (-33.36, 6.2), (-33.66, 5.9), (-33.66, 4.35)]),
    ("CS", _B, 0.2, [(-15.65, 6.85), (-36.0, 6.85), (-36.2, 6.65), (-36.2, 4.35)]),
    ("SCK", _B, 0.2, [(-18.25, 7.5), (-37.27, 7.5), (-37.47, 7.3), (-37.47, 4.35)]),
    ("MOSI", _B, 0.2, [(-16.95, 8.15), (-38.54, 8.15), (-38.74, 7.95), (-38.74, 4.35)]),
    ("MISO", _B, 0.2, [(-17.6, 8.8), (-39.81, 8.8), (-40.01, 8.6), (-40.01, 4.35)]),
    ("INT", _B, 0.2, [(-16.3, 9.45), (-33.46, 9.45), (-33.66, 9.65), (-33.66, 13.65)]),
    # pull-up of INT with its 3.3 V
    ("INT", _B, 0.25, [(-12.3, 10.3), (-12.2, 11.35)]),
    ("INT", _F, 0.2, [(-12.2, 11.35), (-14.4, 11.35), (-16.3, 9.45)]),
    ("+3V3", _F, 0.25, [(-12.3, 5.2), (-12.3, 7.0)]),
    ("+3V3", _B, 0.3, [(-12.3, 7.0), (-12.3, 8.3)]),
    # grounds the pours do not reach by themselves
    ("GND", _B, 0.3, [(-11.56, 13.0), (-10.5, 13.7)]),
]
WEST_VIAS = [("+3V3", -8.2, 5.2), ("+3V3", -15.0, 6.2), ("+3V3", -12.3, 7.0), ("CS", -15.65, 6.85), ("SCK", -18.25, 7.5),
             ("MOSI", -16.95, 8.15), ("MISO", -17.6, 8.8), ("INT", -16.3, 9.45), ("INT", -12.2, 11.35)]
LEFT_TRACKS = WEST_TRACKS + [
    ("+5V", _F, 1.2, [(-14.25, 22.2), (-15.25, 23.2), (-55.9, 23.2), (-56.9, 22.2), (-56.9, 5.4)]),
    ("+5V", _B, 0.8, [(-56.9, 7.05), (-56.9, 5.4)]),
    ("+5V", _B, 0.8, [(-56.9, 7.05), (-55.05, 7.05)]),
    ("+5V", _B, 0.5, [(-56.9, 5.4), (-56.9, 4.0), (-57.3, 3.6), (-61.39, 3.6), (-61.79, 4.0), (-61.79, 5.0)]),
    # LED data to R1 at the far end of the strip, on the back below the expander (the old board's way)
    ("LED_DIN", _B, 0.2, [(-2.56, 8.27), (-3.83, 7.0), (-10.5, 7.0), (-18.3, -0.8), (-86.0, -0.8), (-92.5, 5.7),
                          (-107.2, 5.7), (-107.59, 5.3), (-107.59, 4.0)]),
    # 3.3 V on to the column pull-ups
    ("+3V3", _B, 0.3, [(-13.64, 13.0), (-13.64, 14.0), (-14.64, 15.0), (-21.5, 15.0), (-23.75, 17.25), (-23.75, 18.5)]),
]
LEFT_VIAS = WEST_VIAS + [("+5V", -56.9, 7.05), ("+5V", -56.9, 6.2), ("+5V", -56.9, 5.4)]
# `numpad` (2026-12-17): four columns and six rows, so the whole strip is drawn here and no autorouter runs (DRAWN): the same
# board comes out every time. The pull-ups stand in the order of the expander's pins and the spare header has pin 1 at the
# bay's end (tools/pcb_keys.py), so on the front the spare lanes nest (t 15.4 to 18.8) and cross nothing.
NUMPAD_TRACKS = WEST_TRACKS + [
    # 5 V: along the rear edge behind the spare header, down between its last pin and the seat of H5 (0.8 mm there), to U10 and C1
    ("+5V", _F, 1.2, [(-14.25, 22.2), (-15.25, 23.2), (-53.7, 23.2)]),
    ("+5V", _F, 0.8, [(-53.7, 23.2), (-54.2, 22.7), (-54.2, 16.6)]),
    ("+5V", _F, 1.2, [(-54.2, 16.6), (-56.7, 14.1), (-56.7, 5.4)]),
    ("+5V", _B, 0.8, [(-56.7, 5.4), (-56.7, 7.05), (-55.05, 7.05)]),
    ("+5V", _B, 0.5, [(-56.7, 5.4), (-56.7, 4.0), (-57.1, 3.6), (-61.39, 3.6), (-61.79, 4.0), (-61.79, 5.0)]),
    # LED data and LED_EN side by side on the back, below the expander, then between R1 and U10; LED_EN goes up between U10's pins
    ("LED_DIN", _B, 0.2, [(-2.56, 8.27), (-3.83, 7.0), (-10.5, 7.0), (-18.7, -1.2), (-42.9, -1.2), (-49.2, 5.1), (-52.95, 5.1),
                          (-53.25, 4.8), (-53.25, 4.0)]),
    ("LED_EN", _B, 0.2, [(-32.39, 4.35), (-32.39, 3.0), (-32.2, 2.8), (-32.2, 0.0), (-32.5, -0.3), (-43.0, -0.3), (-49.1, 5.8),
                         (-53.0, 5.8), (-53.4, 6.2), (-53.4, 8.6), (-53.75, 8.95), (-55.05, 8.95)]),
    ("LED_EN", _B, 0.2, [(-55.05, 8.95), (-58.0, 9.0)]),
    ("LED_EN", _F, 0.2, [(-58.0, 9.0), (-58.0, 11.75), (-61.75, 15.5)]),
    ("LED_EN", _B, 0.2, [(-61.75, 15.5), (-61.75, 14.0)]),
    ("LED_CT", _B, 0.2, [(-52.45, 8.95), (-52.45, 9.6), (-52.9, 10.05), (-58.6, 10.05), (-59.15, 9.5), (-60.8, 9.5), (-61.79, 10.4),
                         (-61.79, 11.0)]),
    ("GND", _B, 0.3, [(-55.05, 8.0), (-54.1, 8.0)]),
    ("GND", _B, 0.3, [(-34.93, 4.35), (-35.15, 2.6)]),          # U1 pin 10 and C5
    ("LED_D0", _B, 0.25, [(-51.25, 4.0), (-51.25, 2.9), (-52.25, 1.9), (-61.45, 1.9), (-62.45, 0.9), (-62.45, -11.8), (-61.05, -13.2),
                          (-57.85, -13.2), (-56.57, -14.45), (-54.97, -14.45)]),
    # 3.3 V: to the pull-ups' rear pads (Router.pullups joins them), J2 pin 2, the reset pull-up, U1's address pin A0
    ("+3V3", _B, 0.3, [(-13.64, 13.0), (-13.64, 14.0), (-14.64, 15.0), (-21.5, 15.0), (-22.9, 16.4), (-22.9, 18.8), (-23.4, 19.3), (-28.6, 19.3)]),
    ("+3V3", _B, 0.3, [(-36.4, 19.3), (-37.51, 20.4), (-37.51, 21.5)]),
    ("+3V3", _B, 0.3, [(-36.4, 19.3), (-47.1, 19.3), (-47.6, 18.8), (-47.6, 8.5), (-47.1, 8.0), (-46.25, 8.0)]),
    ("+3V3", _B, 0.3, [(-46.25, 8.0), (-46.25, 6.3), (-45.65, 5.7), (-42.5, 5.7), (-42.0, 6.2), (-42.0, 13.25), (-41.6, 13.65), (-40.01, 13.65)]),
    ("RESET_U1", _B, 0.2, [(-36.2, 13.65), (-36.2, 15.0), (-36.7, 15.5), (-44.2, 15.5), (-46.29, 13.4), (-46.29, 11.0), (-45.25, 9.5),
                           (-44.6, 9.5), (-44.25, 9.1), (-44.25, 8.0)]),
    # spare pins to J2, and header pin 6
    ("SP_U1_GPA4", _B, 0.2, [(-27.31, 13.65), (-27.31, 18.0)]),
    ("SP_U1_GPA4", _F, 0.2, [(-27.31, 18.0), (-42.19, 18.0), (-42.59, 18.4), (-42.59, 21.5)]),
    ("SP_U1_GPA5", _B, 0.2, [(-26.04, 13.65), (-26.04, 17.35)]),
    ("SP_U1_GPA5", _F, 0.2, [(-26.04, 17.35), (-44.73, 17.35), (-45.13, 17.75), (-45.13, 21.5)]),
    ("SP_U1_GPA6", _B, 0.2, [(-24.77, 13.65), (-24.77, 16.7)]),
    ("SP_U1_GPA6", _F, 0.2, [(-24.77, 16.7), (-47.27, 16.7), (-47.67, 17.1), (-47.67, 21.5)]),
    ("SP_U1_GPA7", _B, 0.2, [(-23.5, 13.65), (-23.5, 16.05)]),
    ("SP_U1_GPA7", _F, 0.2, [(-23.5, 16.05), (-49.81, 16.05), (-50.21, 16.45), (-50.21, 21.5)]),
    ("SP_U1_GPB6", _B, 0.2, [(-31.12, 4.35), (-31.12, 2.6)]),
    ("SP_U1_GPB6", _F, 0.2, [(-31.12, 2.6), (-31.12, 14.9), (-31.62, 15.4), (-52.25, 15.4), (-52.75, 15.9), (-52.75, 21.5)]),
    ("SPARE", _B, 0.2, [(-0.02, 8.27), (-1.23, 9.48), (-5.9, 9.48), (-6.3, 9.08), (-10.1, 9.08), (-10.6, 8.6)]),
    ("SPARE", _F, 0.2, [(-10.6, 8.6), (-11.2, 9.2), (-14.6, 9.2)]),
    ("SPARE", _B, 0.2, [(-14.6, 9.2), (-14.6, 13.5), (-15.3, 14.2), (-20.5, 14.2)]),
    ("SPARE", _F, 0.2, [(-20.5, 14.2), (-22.3, 16.0), (-22.3, 18.2), (-22.9, 18.8), (-34.57, 18.8), (-34.97, 19.2), (-34.97, 21.5)]),
    # columns: from the first key's via on the front to a via under the expander
    ("COL0", _F, 0.2, [(-61.35, -6.46), (-61.35, -2.6), (-57.25, 1.5), (-44.0, 1.5), (-33.5, 12.0), (-32.8, 12.0)]),
    ("COL0", _B, 0.2, [(-32.8, 12.0), (-32.39, 12.5), (-32.39, 13.65)]),
    ("COL1", _F, 0.2, [(-42.3, -6.46), (-42.3, -2.5), (-32.0, 7.8), (-32.0, 11.2)]),
    ("COL1", _B, 0.2, [(-32.0, 11.2), (-31.12, 12.1), (-31.12, 13.65)]),
    ("COL2", _F, 0.2, [(-23.25, -6.46), (-21.5, -4.71), (-21.5, -0.3)]),
    ("COL2", _B, 0.2, [(-21.5, -0.3), (-21.5, 2.0)]),
    ("COL2", _F, 0.2, [(-21.5, 2.0), (-21.5, 8.3), (-24.5, 11.3), (-29.85, 11.3)]),
    ("COL2", _B, 0.2, [(-29.85, 11.3), (-29.85, 13.65)]),
    ("COL3", _F, 0.2, [(-4.2, -6.46), (-4.2, -2.4), (-6.3, -0.3), (-20.3, -0.3)]),
    ("COL3", _B, 0.2, [(-20.3, -0.3), (-20.3, 2.0)]),
    ("COL3", _F, 0.2, [(-20.3, 2.0), (-20.3, 8.95), (-23.3, 11.95), (-28.58, 11.95)]),
    ("COL3", _B, 0.2, [(-28.58, 11.95), (-28.58, 13.65)]),
]
NUMPAD_VIAS = WEST_VIAS + [("+5V", -56.7, 7.05), ("+5V", -56.7, 6.2), ("+5V", -56.7, 5.4), ("LED_EN", -58.0, 9.0), ("LED_EN", -61.75, 15.5),
                           ("GND", -54.1, 8.0), ("GND", -35.15, 2.6),
                           ("GND", -19.25, 4.0), ("GND", -19.5, 11.5),   # the back pour beside and under U1 has no GND pad of its own
                           ("SP_U1_GPA4", -27.31, 18.0), ("SP_U1_GPA5", -26.04, 17.35), ("SP_U1_GPA6", -24.77, 16.7),
                           ("SP_U1_GPA7", -23.5, 16.05), ("SP_U1_GPB6", -31.12, 2.6), ("SPARE", -10.6, 8.6), ("SPARE", -14.6, 9.2),
                           ("SPARE", -20.5, 14.2), ("COL0", -32.8, 12.0), ("COL1", -32.0, 11.2), ("COL2", -21.5, -0.3), ("COL2", -21.5, 2.0),
                           ("COL2", -29.85, 11.3), ("COL3", -20.3, -0.3), ("COL3", -20.3, 2.0), ("COL3", -28.58, 11.95)]
# rows 0 to 4 of `numpad` (row 5 is Router.row_risers'): expander pin x, then the lane between columns 1 and 2 on the front, down to
# a via on the row's own trunk; port frame
NUMPAD_ROWS = ((-23.5, -24.0), (-24.77, -24.65), (-26.04, -25.3), (-27.31, -25.95), (-28.58, -26.6))
DRAWN = {"numpad"}                              # every net of the strip is in the lists: Freerouting is left out
# `right` (2026-12-16): the rail switch, its capacitors and the 220 R stand between the bay header and the split edge
# (tools/pcb_keys.py RAIL), the chips are on the header's other side. The firmware caps the LEDs at 1.8 A there.
RIGHT_TRACKS = [
    # 5 V: the bar, down to the header pins 1 and 2 (their plated holes change the side), C1, the switch
    ("+5V", _F, 1.5, [(-6.05, 12.55), (-6.05, 9.2), (-5.1, 8.27), (-5.1, 5.73)]),
    ("+5V", _B, 1.2, [(-5.1, 8.27), (-7.35, 8.2)]),
    ("+5V", _B, 0.9, [(-7.35, 8.2), (-9.4, 8.2)]),
    # switch output and the two bulk capacitors to the bus along the split edge (Router.leds)
    ("+5V_LED", _B, 1.4, [(-12.0, 7.7), (-15.8, 7.7)]),
    ("+5V_LED", _B, 0.5, [(-12.0, 7.2), (-12.0, 8.15)]),
    ("+5V_LED", _B, 1.0, [(-14.24, 10.2), (-15.49, 10.2)]),
    ("+5V_LED", _B, 1.0, [(-14.46, 1.8), (-16.52, 1.8)]),
    ("LED_CT", _B, 0.25, [(-12.0, 6.25), (-12.26, 5.9), (-12.26, 4.45)]),
    ("GND", _B, 0.3, [(-9.4, 7.2), (-8.5, 7.2), (-7.6, 6.3), (-7.35, 6.06)]),
    ("GND", _B, 0.4, [(-7.35, 6.06), (-7.0, 4.0)]),
    ("GND", _B, 0.4, [(-12.16, 10.2), (-10.9, 11.5)]),
    ("GND", _B, 0.4, [(-7.35, 6.06), (-8.55, 5.4)]),
    ("GND", _B, 0.4, [(-7.0, 4.0), (-6.0, 3.2)]),
    ("GND", _B, 0.4, [(7.22, 3.3), (7.6, 5.73)]),
    # LED_EN: from the switch on the front to U1's pin 8
    ("LED_EN", _B, 0.25, [(-9.4, 6.25), (-9.4, 4.4), (-9.0, 4.0), (-9.0, 2.7)]),
    ("LED_EN", _F, 0.2, [(-9.0, 2.7), (-8.3, 2.0), (46.01, 2.0), (46.61, 2.6)]),
    ("LED_EN", _B, 0.2, [(46.61, 2.6), (46.61, 4.35)]),
    # LED data to the 220 R; the last piece, to LED1, is in port_copper
    ("LED_DIN", _B, 0.2, [(-2.56, 8.27), (-3.83, 7.0), (-3.83, 3.6), (-2.9, 2.67), (-2.9, 2.2)]),
    # column 0 crosses the bay too: on the front, then up past the chip's end to its pull-up
    ("COL0", _F, 0.2, [(-7.76, 0.55), (-6.96, 1.35), (36.5, 1.35)]),
    ("COL0", _B, 0.2, [(36.5, 1.35), (36.5, 16.8)]),
    ("COL0", _F, 0.2, [(36.5, 16.8), (41.7, 16.8)]),
    ("COL0", _B, 0.2, [(41.7, 16.8), (41.95, 17.1), (41.95, 18.5)]),
    # 3.3 V from D2: C11, the CS pull-up, header pin 5
    ("+3V3", _B, 0.4, [(11.15, 3.4), (9.3, 3.3)]),
    ("+3V3", _B, 0.4, [(9.3, 3.3), (9.3, 2.3), (8.7, 1.7), (5.9, 1.7), (5.3, 2.3), (5.3, 3.3)]),
    ("+3V3", _B, 0.25, [(5.9, 1.7), (0.5, 1.7), (-0.1, 2.3), (-0.1, 4.6), (-0.02, 5.72)]),
    ("+3V3", _B, 0.4, [(11.15, 3.4), (12.6, 2.75)]),
    ("CS", _B, 0.25, [(0.94, 3.3), (3.3, 3.3)]),
    # header to both chips: lanes 0.65 mm apart on the front, right across both chips, so on the back each pin hangs on one
    # straight piece from a via on its lane. The way there: INT, MISO, CS and 3.3 V under the header, SPARE between its
    # rows, SCK and MOSI above it.
    ("INT", _B, 0.25, [(-10.35, 10.2), (-10.7, 8.95)]),
    ("INT", _F, 0.2, [(-10.7, 8.95), (-10.7, 4.6), (-10.1, 4.0), (12.7, 4.0), (16.1, 7.4), (81.35, 7.4)]),
    ("INT", _F, 0.2, [(2.52, 5.73), (2.52, 4.0)]),
    ("MISO", _F, 0.2, [(5.06, 5.73), (5.06, 5.0), (5.61, 4.45), (12.45, 4.45), (16.05, 8.05), (74.99, 8.05)]),
    ("CS", _F, 0.2, [(2.11, 3.3), (2.36, 3.55), (12.95, 3.55), (16.15, 6.75), (78.81, 6.75)]),
    ("+3V3", _F, 0.3, [(12.6, 2.75), (12.95, 2.75), (16.3, 6.1), (81.34, 6.1)]),
    ("SPARE", _F, 0.2, [(-0.02, 8.27), (1.25, 7.0), (13.6, 7.0), (15.3, 8.7), (84.0, 8.7)]),
    ("SCK", _F, 0.2, [(7.6, 8.27), (8.17, 7.7), (13.3, 7.7), (14.95, 9.35), (77.54, 9.35)]),
    ("MOSI", _F, 0.2, [(10.3, 11.2), (11.5, 10.0), (76.26, 10.0)]),
    # taps: pull-up of INT, U1, its reset pull-up, U2
    ("+3V3", _B, 0.3, [(19.5, 6.1), (19.5, 4.4)]),
    ("INT", _B, 0.2, [(21.5, 7.4), (21.5, 4.4)]),
    ("MISO", _B, 0.2, [(38.99, 8.05), (38.99, 4.35)]),
    ("MOSI", _B, 0.2, [(40.26, 10.0), (40.26, 4.35)]),
    ("SCK", _B, 0.2, [(41.54, 9.35), (41.54, 4.35)]),
    ("CS", _B, 0.2, [(42.8, 6.75), (42.8, 4.35)]),
    ("+3V3", _B, 0.3, [(45.34, 6.1), (45.34, 4.35)]),
    ("INT", _B, 0.2, [(45.34, 7.4), (45.34, 13.65)]),
    ("+3V3", _B, 0.3, [(37.6, 6.1), (37.6, 15.4), (40.26, 15.4), (40.26, 13.65)]),
    ("+3V3", _B, 0.3, [(40.26, 15.4), (40.26, 19.1), (41.66, 20.5), (41.95, 20.5)]),
    ("+3V3", _B, 0.3, [(59.75, 6.1), (59.75, 8.0)]),
    ("MISO", _B, 0.2, [(74.99, 8.05), (74.99, 4.35)]),
    ("MOSI", _B, 0.2, [(76.26, 10.0), (76.26, 4.35)]),
    ("SCK", _B, 0.2, [(77.54, 9.35), (77.54, 4.35)]),
    ("CS", _B, 0.2, [(78.81, 6.75), (78.81, 4.35)]),
    ("+3V3", _B, 0.3, [(81.34, 6.1), (81.34, 4.35)]),
    ("INT", _B, 0.2, [(81.35, 7.4), (81.35, 13.65)]),
    ("+3V3", _B, 0.3, [(73.8, 6.1), (73.8, 13.65), (76.26, 13.65)]),
]
RIGHT_VIAS = [("GND", -8.55, 5.4), ("GND", -6.0, 3.2),
              ("LED_EN", -9.0, 2.7), ("LED_EN", 46.61, 2.6), ("COL0", 36.5, 1.35), ("COL0", 36.5, 16.8), ("COL0", 41.7, 16.8),
              ("+3V3", 12.6, 2.75), ("CS", 2.11, 3.3), ("INT", -10.7, 8.95), ("+3V3", 19.5, 6.1), ("INT", 21.5, 7.4),
              ("MISO", 38.99, 8.05), ("MOSI", 40.26, 10.0), ("SCK", 41.54, 9.35), ("CS", 42.8, 6.75), ("+3V3", 45.34, 6.1),
              ("INT", 45.34, 7.4), ("+3V3", 37.6, 6.1), ("+3V3", 59.75, 6.1), ("MISO", 74.99, 8.05), ("MOSI", 76.26, 10.0),
              ("SCK", 77.54, 9.35), ("CS", 78.81, 6.75), ("+3V3", 81.34, 6.1), ("INT", 81.35, 7.4), ("+3V3", 73.8, 6.1)]
PORT_BY = {"left": (LEFT_TRACKS, LEFT_VIAS), "right": (RIGHT_TRACKS, RIGHT_VIAS), "numpad": (NUMPAD_TRACKS, NUMPAD_VIAS)}
PORT_AT = {"right": (("U10", "1", -9.4, 8.15), ("U1", "11", 42.8, 4.35), ("U2", "11", 78.81, 4.35), ("R5", "2", 41.95, 18.5)),
           "numpad": (("U10", "1", -55.05, 7.05), ("U1", "11", -36.2, 4.35), ("R1", "1", -53.25, 4.0), ("R4", "1", -36.4, 19.3),
                      ("R7", "2", -28.6, 17.3), ("J2", "1", -34.97, 21.5), ("C9", "1", -13.64, 13.0))}
PORT_FENCE = ((-6.9, 9.4), (11.0, REAR))        # what the strip router must stay out of, both layers
PORT_OWN_GND = re.compile(r"(?:J4|U2\d|D1)$")  # grounded by the list above, not by stitch()


# ---- the dial on `right` (user, 2026-12-17) -----------------------------------------------------------------------------
# Frame: the dial's key (x, y to the front), parts as in pcb_keys.DIAL. Each channel runs encoder pin -> 1 k -> 10 n
# on the back; the encoder's pins go to the unfitted ESD array between them; the push switch's diode has its row on the front.
DIAL_TRACKS = [
    ("DIAL_A_SW", _B, 0.25, [(2.5, -7.5), (2.5, -10.1)]),
    ("DIAL_A_SW", _B, 0.25, [(2.5, -7.5), (2.5, -4.35), (1.3, -3.15)]),
    ("DIAL_B_SW", _B, 0.25, [(-2.5, -7.5), (-2.5, -10.1)]),
    ("DIAL_B_SW", _B, 0.25, [(-2.5, -7.5), (-2.5, -4.35), (-1.3, -3.15)]),
    ("DIAL_A", _B, 0.25, [(2.5, -12.1), (5.0, -12.1)]),
    ("DIAL_B", _B, 0.25, [(-2.5, -12.1), (-5.0, -12.1)]),
    ("N_R0C10", _B, 0.25, [(2.5, 7.0), (2.5, 4.05), (1.65, 3.2), (1.65, -0.9), (1.3, -1.25)]),
    ("COL10", _B, 0.25, [(-2.5, 7.0), (-3.6, 5.9), (-3.6, 1.05), (-1.3, -1.25)]),
    ("ROW0", _B, 0.25, [(-1.65, 3.2), (-2.75, 3.2)]),
    ("GND", _B, 0.4, [(1.3, -2.2), (0.0, -2.2)]),
    ("GND", _B, 0.4, [(5.0, -10.0625), (5.0, -8.6)]),
    ("GND", _B, 0.4, [(-5.0, -10.0625), (-5.0, -8.6)]),
]
DIAL_VIAS = [("ROW0", -2.75, 3.2), ("GND", 0.0, -2.2), ("GND", 5.0, -8.6), ("GND", -5.0, -8.6)]
# ... and the joins to the lanes of the accepted board, only drawn by --dial (a new strip routing finds its own way to the parts)
DIAL_JOIN = [
    ("COL10", _B, 0.25, [(-7.085, 9.0), (-8.0, 8.085), (-8.0, -2.701), (-7.085, -3.616)]),      # 0.9 mm aside, past the encoder's lug
    ("COL10", _B, 0.25, [(-8.0, 7.0), (-2.5, 7.0)]),
    ("ROW0", _F, 0.25, [(-2.75, 3.2), (-11.95, 3.2)]),
    ("DIAL_A", _B, 0.25, [(-11.891, -22.77), (-9.403, -20.282), (1.0, -20.282), (2.5, -18.782), (2.5, -12.1)]),
    ("DIAL_B", _F, 0.25, [(-10.394, -23.938), (-4.5, -23.938), (-2.5, -21.938), (-2.5, -17.3)]),
    ("DIAL_B", _B, 0.25, [(-2.5, -17.3), (-2.5, -12.1)]),
]
DIAL_JOIN_VIAS = [("DIAL_B", -2.5, -17.3)]


def dial_key(keys):
    return next((k for k in keys if k["kind"] == "encoder"), None)


def dial_copper(r, keys, join=False):
    """Draw the dial's copper (locked); checks first that its parts are where the lists expect them."""
    k = dial_key(keys)
    if k is None:
        return
    by = {}
    for f in r.b.GetFootprints():
        for p in f.Pads():
            by.setdefault(p.GetNetname().lstrip("/"), []).append(r.local(k, p))
    for n, layer, w, pts in DIAL_TRACKS:
        if not any(math.dist(q, p) < 0.02 for q in by.get(n, ()) for p in (pts[0], pts[-1])):
            sys.exit(f"dial: no {n} pad at {pts[0]} or {pts[-1]}; pads near it: {[q for q in by.get(n, ()) if math.dist(q, pts[0]) < 15]}")
    net = lambda n: r.b.FindNet("GND" if n == "GND" else "/" + n)
    for n, layer, w, pts in DIAL_TRACKS + (DIAL_JOIN if join else []):
        r.track(net(n), [r.P(k, *p) for p in pts], w, layer)
    for n, x, y in DIAL_VIAS + (DIAL_JOIN_VIAS if join else []):
        r.via(net(n), r.P(k, x, y))


def redo_dial(name):
    """--dial: see the module's text. The parts and the copper of the lists are taken off first, so it can run again."""
    pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
    keys, inner_sign, (lines, _, origin, phi, _) = frame(name)
    k = dial_key(keys)
    if k is None:
        sys.exit(f"{name} has no dial")
    b = pcbnew.LoadBoard(str(pcb))
    comps = pcb_keys.read_netlist(pcb.with_suffix(".kicad_sch"))
    mine = {r for r, c in comps.items() if c["key"] == k["id"] or any(n.lstrip("/") in ("DIAL_A_SW", "DIAL_B_SW") for n in c["nets"].values())}
    mine |= {r for r, c in comps.items() if r.startswith("C") and any(n.lstrip("/") in ("DIAL_A", "DIAL_B") for n in c["nets"].values())}
    at = lambda p: r0.P(k, *p)
    r0 = Router(b, keys, inner_sign, origin, phi, lines, name=name)
    near = lambda q, p: math.dist((MM(q.x), MM(q.y)), at(p)) < 0.01
    segs = [(n, layer, a, c) for n, layer, w, pts in DIAL_TRACKS + DIAL_JOIN for a, c in zip(pts, pts[1:])]
    gone = [t for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and any(
        t.GetNetname().lstrip("/") == n and t.GetLayer() == layer and near(t.GetStart(), a) and near(t.GetEnd(), c) for n, layer, a, c in segs)]
    gone += [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and any(
        t.GetNetname().lstrip("/") == n and near(t.GetPosition(), (x, y)) for n, x, y in DIAL_VIAS + DIAL_JOIN_VIAS)]
    old = [f for f in b.GetFootprints() if f.GetReference() in mine]
    refs = {f.GetReference(): (f.Reference().GetPosition(), f.Reference().GetTextAngleDegrees()) for f in old}
    for x in gone + old:
        b.Remove(x)
    if gone or old:                                 # a board that had things removed is read again (next.md, pitfalls)
        pcbnew.SaveBoard(str(pcb), b)
        b = pcbnew.LoadBoard(str(pcb))
    bd = pcb_keys.Board.__new__(pcb_keys.Board)     # a Board on the loaded file, not on an empty one
    bd.name, bd.path, bd.b, bd.comps, bd.placed, bd.extra = name, pcb, b, comps, {}, 0
    bd.nets = {str(n): ni for n, ni in b.GetNetInfo().NetsByName().items()}
    bd.placed = {f.GetReference(): f for f in b.GetFootprints()}
    errors = pcb_keys.place_dial(bd, keys)
    if errors:
        sys.exit("\n".join(errors))
    b.BuildListOfNets()
    r = Router(b, keys, inner_sign, origin, phi, lines, name=name)
    dial_copper(r, keys, join=True)
    for ref, (pos, ang) in refs.items():            # a reference text stays where the silkscreen pass had put it
        f = bd.placed[ref]
        f.Reference().SetPosition(pos); f.Reference().SetTextAngleDegrees(ang)
    if set(mine) - set(refs):
        print("new parts:", " ".join(sorted(set(mine) - set(refs))), "(run tools/silk_keys.py for their references)")
    pcbnew.SaveBoard(str(pcb), b)
    subprocess.run([CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o", str(ROOT / "build" / "kicad-check" / f"{name}-fill.rpt"), str(pcb)], capture_output=True)
    print(f"{name}: dial placed, {r.count} segments and vias drawn")


def port_parts(b):
    """References of the port's parts on this board (empty: the board has no port)."""
    if not any(f.GetValue().startswith("USB-C 24P") for f in b.GetFootprints()):
        return set()
    return {"J4", "U20", "U21", "U22", "D1", "D2"}


def header_anchor(b, r):
    """For route_hub.finish(): net -> its bay header pin, and a test for points inside the port. An open end of a port net
    has to start at the header, behind the ESD array, never at the receptacle (2026-12-16)."""
    if not port_parts(b):
        return None
    _, sb = strip_frame(r.lines, r.origin, r.phi, r.inner)
    o, a, t = (r.at(sb + r.inner * (x + REC_A), y) for x, y in ((0, 0), (1, 0), (0, 1)))
    (x0, t0), (x1, t1) = PORT_FENCE

    def inside(x, y):
        dx, dy = x - o[0], y - o[1]
        return x0 - 8 <= dx * (a[0] - o[0]) + dy * (a[1] - o[1]) <= x1 + 4 and t0 <= dx * (t[0] - o[0]) + dy * (t[1] - o[1]) <= t1
    pins = {p.GetNetname(): p for p in b.FindFootprintByReference("J1").Pads() if p.GetNetname() not in ("GND", "/+5V", "/+3V3")}
    return {n: {"description": f"PTH pad {p.GetNumber()} [{n}] of J1", "pos": {"x": MM(p.GetPosition().x), "y": MM(p.GetPosition().y)}}
            for n, p in pins.items()}, inside


def port_copper(r, name):
    """Draw PORT_TRACKS / PORT_VIAS (locked); checks first that the receptacle and both arrays are where the list expects them."""
    b = r.b
    if not port_parts(b):
        return
    _, sb = strip_frame(r.lines, r.origin, r.phi, r.inner)
    P = lambda x, t: r.at(sb + r.inner * (x + REC_A), t)
    for ref, pad, x, t in (("J4", "A1", -2.75, 16.82), ("J4", "B2", 2.4, 18.73), ("U21", "1", -6.3, 10.6), ("U22", "4", 10.3, 14.05),
                           ("U20", "5", 13.937, 7.65), ("J1", "12", 7.6, 8.27)) + PORT_AT.get(name, ()):
        q = b.FindFootprintByReference(ref).FindPadByNumber(pad).GetPosition()
        if math.dist((pcbnew.ToMM(q.x), pcbnew.ToMM(q.y)), P(x, t)) > 0.02:
            sys.exit(f"port: {ref}.{pad} is not at ({x}, {t})")
    net = lambda n: b.FindNet("GND" if n == "GND" else "/" + n)
    tracks, vias = PORT_BY[name]
    for n, layer, w, pts in PORT_TRACKS + tracks:
        r.track(net(n), [P(*p) for p in pts], w, layer)
    for n, x, t in PORT_VIAS + vias:
        r.via(net(n), P(x, t))
    if name in RAIL:                                        # the 220 R to LED1, and column 0 from its first key's via to the lane
        k = min((k for k in r.keys if k.get("led") is not None), key=lambda k: k["led"])
        ix, iy = r.pad(k, "LED", "2")[0]
        r.track(net("LED_D0"), [P(-4.9, 2.2), P(-10.5, -3.4)] + [r.P(k, *p) for p in [(-10.2, 2.8), (-8.8, CAP_CH), (-5.6, CAP_CH),
                                                                                        (ix - 1.6, iy), (ix, iy)]], W_SIG)
        r.track(net("COL0"), [r.P(k, *COL_VIA), P(-7.76, 0.55)], 0.2, F)
    if name == "numpad":
        rows = r.rows("row")
        for i, (xp, xl) in enumerate(NUMPAD_ROWS):
            n, k = net(f"ROW{i}"), next(k for k in rows[i] if k["col"] == 1)
            end = r.P(k, r.local_x(P(xl, 0.0), k), ROW_Y)
            r.track(n, [P(xp, 4.35), P(xp, -0.3)], 0.2)
            r.via(n, P(xp, -0.3))
            r.track(n, [P(xp, -0.3), P(xl, -0.3 - abs(xl - xp)), end], 0.2, F)
            r.via(n, end)
    (x0, t0), (x1, t1) = PORT_FENCE
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetLayerSet(pcbnew.LSET.AllCuMask())
    z.SetZoneName("RT_PORT")
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowPads(False)
    z.SetDoNotAllowZoneFills(False); z.SetDoNotAllowFootprints(False)
    z.Outline().NewOutline()
    for p in ((x0, t0), (x1, t0), (x1, t1), (x0, t1)):
        q = P(*p)
        z.Outline().Append(mm(q[0]), mm(q[1]))
    b.Add(z)


def freeroute(b, name, passes):
    work = ROOT / "build" / "route" / name
    work.mkdir(parents=True, exist_ok=True)
    dsn, ses = work / f"{name}.dsn", work / f"{name}.ses"
    if not pcbnew.ExportSpecctraDSN(b, str(dsn)):
        sys.exit("DSN export failed")
    # GND in the key field is the pours' job (a via in every cell): the router only ties the strip's GND pads together,
    # otherwise it wires every key's ground through the field
    text = dsn.read_text()
    i = text.index("(net GND")
    depth, j = 0, i
    while True:
        depth += {"(": 1, ")": -1}.get(text[j], 0)
        j += 1
        if depth == 0:
            break
    # a board with the port: its grounds are drawn (PORT_TRACKS) or stitched before the router starts, so only the bay
    # header's two pins stay on the list (2026-12-16: with the port in, 5 to 9 pads found no room for a via afterwards)
    own = "".join(f"|{ref}" for ref in sorted({f.GetReference() for f in b.GetFootprints() if f.GetReference() != "J1"
                  and any(p.GetNetname() == "GND" for p in f.Pads())})) if port_parts(b) else ""
    dsn.write_text(text[:i] + re.sub(r"\b(?:(?:CL|LED)\d+%s)-\w+(?:@\d+)?\s*" % own, "", text[i:j]) + text[j:])
    ses.unlink(missing_ok=True)
    with open(work / "freerouting.log", "w") as log:
        subprocess.run(["java", "-jar", str(JAR), "-de", str(dsn), "-do", str(ses), "-mp", passes,
                        "--gui.enabled=false"], stdout=log, stderr=subprocess.STDOUT, timeout=3000)
    if not ses.exists():
        sys.exit(f"Freerouting wrote no session file; see build/route/{name}/freerouting.log")
    if not pcbnew.ImportSpecctraSES(b, str(ses)):
        sys.exit("SES import failed")


def led_windows(b):
    """Rule area (no tracks, no vias) over every LED window plus 0.25 mm: a router does not see the cut-outs."""
    hx, hy = 3.4 / 2 + 0.25, 3.0 / 2 + 0.25
    for fp in b.GetFootprints():
        if not fp.GetReference().startswith("LED"):
            continue
        a = -math.radians(fp.GetOrientationDegrees())
        c = fp.GetPosition()
        z = pcbnew.ZONE(b)
        z.SetIsRuleArea(True)
        z.SetLayerSet(pcbnew.LSET.AllCuMask())
        z.SetZoneName(f"WIN_{fp.GetReference()}")
        z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowPads(False)
        z.SetDoNotAllowZoneFills(False); z.SetDoNotAllowFootprints(False)
        o = z.Outline()
        o.NewOutline()
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            x, y = sx * hx, sy * hy
            o.Append(int(c.x + mm(x * math.cos(a) - y * math.sin(a))), int(c.y + mm(x * math.sin(a) + y * math.cos(a))))
        b.Add(z)


def stitch(b, lock=False):
    """A GND via beside every GND pad of the strip's SMD parts, so the back pour's pieces there reach the front pour,
    and beside every key LED's 100 n (at CAP_VIA where that spot is free, else the nearest free spot)."""
    gnd = b.FindNet("GND")
    segs = [(t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetWidth() // 2, t.GetNetname())
            for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T]
    dots = [(t.GetPosition().x, t.GetPosition().y, mm(0.4), t.GetNetname()) for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    boxes = []
    for f in b.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            boxes.append((bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom(), p.GetNetname() if p.GetNetCode() else "-"))

    def free(x, y, r, own):
        for x1, y1, x2, y2, w, n in segs:
            vx, vy = x2 - x1, y2 - y1
            t = max(0.0, min(1.0, ((x - x1) * vx + (y - y1) * vy) / (vx * vx + vy * vy or 1)))
            if n != "GND" and math.hypot(x1 + t * vx - x, y1 + t * vy - y) < r + w + mm(0.25):
                return False
        for vx, vy, vr, n in dots:
            if math.hypot(vx - x, vy - y) < r + vr + mm(0.3):
                return False
        for l, tp, rt, bt, n in boxes:
            if (l, tp, rt, bt) != own and (n != "GND" or r > mm(0.25)) and l - r - mm(0.3) < x < rt + r + mm(0.3) and tp - r - mm(0.3) < y < bt + r + mm(0.3):
                return False
        return True

    added = 0
    for f in b.GetFootprints():
        ref = f.GetReference()
        if ref.rstrip("0123456789") in ("LED", "SW", "D", "ST", "H", "TP") or not f.IsFlipped() or PORT_OWN_GND.match(ref):
            continue
        for p in f.Pads():
            if p.GetNetname() != "GND":
                continue
            bb = p.GetBoundingBox()
            own = (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())
            c = p.GetPosition()
            if any(t.GetStart() == c and t.IsLocked() and t.GetNetname() == "GND" for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T):
                continue                                    # grounded by script already (the dial's parts, dial_copper)
            done = False
            first = []
            if ref.startswith("CL"):                            # the key's "north" is from the +5V pad to the GND pad
                q = f.FindPadByNumber("1").GetPosition()
                n = ((c.x - q.x) / math.hypot(c.x - q.x, c.y - q.y), (c.y - q.y) / math.hypot(c.x - q.x, c.y - q.y))
                first = [(c.x + mm(CAP_VIA[1]) * n[0] - mm(CAP_VIA[0]) * n[1], c.y + mm(CAP_VIA[1]) * n[1] + mm(CAP_VIA[0]) * n[0])]
            for dist in (0, 1.4, 1.7, 2.0, 2.4):
                for ang in range(0, 360, 30):
                    if dist == 0 and (ang or not first):
                        continue
                    x = c.x + mm(dist * math.cos(math.radians(ang))) if dist else first[0][0]
                    y = c.y + mm(dist * math.sin(math.radians(ang))) if dist else first[0][1]
                    if lock and own[0] - mm(0.35) < x < own[2] + mm(0.35) and own[1] - mm(0.35) < y < own[3] + mm(0.35):
                        continue                            # not in the pad itself: the hole would drain its solder
                    if free(x, y, mm(0.3), own) and all(free(c.x + (x - c.x) * q, c.y + (y - c.y) * q, mm(0.2), own) for q in (0.25, 0.5, 0.75)):
                        t = pcbnew.PCB_TRACK(b)
                        t.SetStart(c); t.SetEnd(pcbnew.VECTOR2I(int(x), int(y)))
                        t.SetWidth(mm(W_GND)); t.SetLayer(B); t.SetNet(gnd)
                        b.Add(t)
                        v = pcbnew.PCB_VIA(b)
                        v.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
                        v.SetWidth(pcbnew.F_Cu, mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(gnd)
                        b.Add(v)
                        if lock:
                            t.SetLocked(True); v.SetLocked(True)
                        dots.append((int(x), int(y), mm(0.4), "GND"))
                        added += 1
                        done = True
                        break
                if done:
                    break
            if not done:
                print(f"WARNING no room for a GND via at {ref} pad {p.GetNumber()}")
    print(f"GND stitching vias in the strip: {added}")


def trim(b, pcb, name, fill):
    """Take off the router's own loose track ends (DRC track_dangling), piece by piece; drawn copper stays."""
    import json
    rpt = ROOT / "build" / "kicad-check" / f"{name}-trim.json"
    for _ in range(12):
        subprocess.run([CLI, "pcb", "drc", "--severity-all", "--format", "json", "-o", str(rpt), str(pcb)], capture_output=True)
        loose = {i["uuid"] for v in json.loads(rpt.read_text())["violations"] if v["type"] in ("track_dangling", "via_dangling") for i in v["items"]}
        gone = [t for t in b.GetTracks() if t.m_Uuid.AsString() in loose and not t.IsLocked()]
        if not gone:
            break
        print(f"loose ends taken off: {len(gone)}")
        for t in gone:
            b.Remove(t)
        pcbnew.SaveBoard(str(pcb), b)
        subprocess.run(fill, capture_output=True)
        b = pcbnew.LoadBoard(str(pcb))
    return b


def tie_islands(b):
    """A GND via for every piece of the filled pours that hangs on nothing but its own pads (2026-12-16): placed where the
    piece lies over a piece of another group on the other layer, at least 0.2 mm (via to copper) from every other net and
    0.25 mm (hole to hole 0.5) from every hole. Needs filled zones; refill afterwards. Returns the number of vias."""
    gnd = b.FindNet("GND")
    pieces = []                                             # (layer, polygon of one outline)
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != "GND":
            continue
        for layer in (F, B):
            if z.IsOnLayer(layer) and z.HasFilledPolysForLayer(layer):
                ps = z.GetFilledPolysList(layer)
                pieces += [(layer, pcbnew.SHAPE_POLY_SET(ps.UnitSet(i))) for i in range(ps.OutlineCount())]
    root = list(range(len(pieces)))

    def find(i):
        while root[i] != i:
            i = root[i]
        return i

    items = [(t, (F, B) if t.Type() == pcbnew.PCB_VIA_T else (t.GetLayer(),)) for t in b.GetTracks()]
    pads = [(f, p) for f in b.GetFootprints() for p in f.Pads()]
    items += [(p, [l for l in (F, B) if p.IsOnLayer(l)]) for _, p in pads]
    join = {}                                               # GND copper that touches each other: tracks, vias, pads
    own = [(it, ls) for it, ls in items if it.GetNetname() == "GND"]
    groups = list(range(len(own)))

    def gfind(i):
        while groups[i] != i:
            i = groups[i]
        return i
    ends = {}
    for k, (it, ls) in enumerate(own):
        pts = [it.GetPosition()] if not isinstance(it, pcbnew.PCB_TRACK) or it.Type() == pcbnew.PCB_VIA_T else [it.GetStart(), it.GetEnd()]
        for q in pts:
            for l in ls:
                ends.setdefault((q.x, q.y, l), []).append(k)
    for ks in ends.values():
        for k in ks[1:]:
            groups[gfind(k)] = gfind(ks[0])
    for k, (it, ls) in enumerate(own):
        for l in ls:
            sh = it.GetEffectiveShape(l)
            for i, (pl, ps) in enumerate(pieces):
                if pl == l and ps.Collide(sh, 0):           # a thermal pad is touched by its spokes
                    join.setdefault(gfind(k), []).append(i)
    for js in join.values():
        for i in js[1:]:
            root[find(i)] = find(js[0])
    area = {}
    for i, (_, ps) in enumerate(pieces):
        area[find(i)] = area.get(find(i), 0.0) + ps.Area()
    main_ = max(area, key=area.get)
    other = [(it.GetEffectiveShape(l), l) for it, ls in items if it.GetNetname() != "GND" for l in ls]
    holes = [(t.GetPosition(), t.GetDrillValue() / 2) for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    holes += [(p.GetPosition(), max(p.GetDrillSize().x, p.GetDrillSize().y) / 2) for _, p in pads if p.GetDrillSize().x]
    smd = [(p.GetEffectiveShape(B if p.IsOnLayer(B) else F)) for _, p in pads if p.GetNetname() == "GND" and not p.GetDrillSize().x]
    shut = [z for z in b.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
    added = 0
    for g in sorted((g for g in area if g != main_), key=lambda g: area[g]):
        mine = [i for i in range(len(pieces)) if find(i) == g]
        spot = None
        for i in mine:
            layer, ps = pieces[i]
            bb = ps.BBox()
            for y in range(bb.GetTop(), bb.GetBottom(), mm(0.1)):
                for x in range(bb.GetLeft(), bb.GetRight(), mm(0.1)):
                    q = pcbnew.VECTOR2I(x, y)
                    if not ps.Contains(q):
                        continue
                    if not any(pl != layer and find(j) != g and pj.Contains(q) for j, (pl, pj) in enumerate(pieces)):
                        continue
                    c = pcbnew.SHAPE_CIRCLE(q, mm(0.3))
                    if any(math.hypot(h.x - x, h.y - y) < r + mm(0.15 + 0.51) for h, r in holes) or any(sh.Collide(c, mm(0.21)) for sh, _ in other) \
                            or any(sh.Collide(c, mm(0.1)) for sh in smd) or any(z.Outline().Collide(q, mm(0.3)) for z in shut):
                        continue
                    spot = q
                    break
                if spot:
                    break
            if spot:
                break
        if not spot:
            p = pieces[mine[0]][1].BBox().GetCenter()
            print(f"WARNING no room to tie the GND piece at {MM(p.x):.1f}, {MM(p.y):.1f}")
            continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(spot); v.SetWidth(F, mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(gnd)
        b.Add(v)
        holes.append((spot, mm(0.15)))
        added += 1
    if added:
        print(f"GND pieces tied by a via: {added}")
    return added


def gnd_pours(b):
    box = b.GetBoardEdgesBoundingBox()
    for layer in (F, B):
        z = pcbnew.ZONE(b)
        z.SetLayer(layer)
        z.SetNet(b.FindNet("GND"))
        z.SetZoneName(f"GND_{b.GetLayerName(layer)}")
        o = z.Outline()
        o.NewOutline()
        for x, y in ((box.GetLeft(), box.GetTop()), (box.GetRight(), box.GetTop()),
                     (box.GetRight(), box.GetBottom()), (box.GetLeft(), box.GetBottom())):
            o.Append(x, y)
        z.SetLocalClearance(mm(ZONE_CLEARANCE)); z.SetMinThickness(mm(ZONE_MIN))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.25)); z.SetThermalReliefSpokeWidth(mm(0.4))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        b.Add(z)


def main():
    import json
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    name = args[0]
    if "--dial" in sys.argv:
        redo_dial(name)
        sys.stdout.flush()
        os._exit(0)
    pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
    b = pcbnew.LoadBoard(str(pcb))
    if len(b.GetTracks()):
        sys.exit(f"{pcb.name} already has tracks; re-run tools/pcb_keys.py {name} --force first")
    keys, inner_sign, (lines, _, origin, phi, _) = frame(name)
    r = Router(b, keys, inner_sign, origin, phi, lines, FEED_LANE.get(name, FEED_NEAR), name in FEED_BULK, name)
    r.field()
    port_copper(r, name)
    dial_copper(r, keys)
    print(f"{name}: key field, {r.count} locked segments and vias")
    led_windows(b)
    before = bool(port_parts(b)) and "--strip" in sys.argv
    if before:
        stitch(b, lock=True)
    if "--strip" in sys.argv and name not in DRAWN:
        freeroute(b, name, next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--passes"), "30"))
    for z in [z for z in b.Zones() if z.GetZoneName().startswith("RT_")]:
        b.Remove(z)                                 # only for the router
    # vias the strip router left without a track on the other side
    ends = {}
    for t in b.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T:
            for p in (t.GetStart(), t.GetEnd()):
                ends.setdefault((p.x, p.y), set()).add(t.GetLayer())
    grave = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and not t.IsLocked() and t.GetNetname() != "GND"
             and len(ends.get((t.GetPosition().x, t.GetPosition().y), ())) < 2]
    # the switch-to-diode nets are complete from the field pattern: what the strip router adds there is a stub
    grave += [t for t in b.GetTracks() if not t.IsLocked() and re.search(r"/N_R\d+C\d+$", t.GetNetname())]
    for t in grave:
        b.Remove(t)
    for t in b.GetTracks():                         # the strip router now and then leaves a short piece thinner than the
        if t.Type() != pcbnew.PCB_VIA_T and not t.IsLocked() and t.GetWidth() < mm(0.15):      # 0.15 mm the board allows
            t.SetWidth(mm(0.15))
    if "--no-pours" not in sys.argv:
        if not before:
            stitch(b)
        gnd_pours(b)
    silk_keys.labels(b, name)                       # name, pin-1 marks (tools/silk_labels.py): obstacles of the tidy
    moved, stuck = silk_keys.tidy(b, lines)
    print(f"{name}: silkscreen, {len(moved)} references moved" + (f"; NO ROOM for {' '.join(stuck)}" if stuck else ""))
    fill = [CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o", str(ROOT / "build" / "kicad-check" / f"{name}-fill.rpt"), str(pcb)]
    pcbnew.SaveBoard(str(pcb), b)
    subprocess.run(fill, capture_output=True)
    if "--strip" in sys.argv:
        # What the strip router left open or drew too close (M2 session 9: with the 100 n in front of the expander it
        # leaves one to five row links open on most runs): the hub boards' finishing pass, tools/route_hub.py finish()
        import route_hub as rh
        rh.T_CLR = 0.2                              # the key boards' clearance
        for _ in range(5):
            dropped = rh.drop_violators(b, pcb, name)
            if dropped:
                pcbnew.SaveBoard(str(pcb), b)
                subprocess.run(fill, capture_output=True)
                b = pcbnew.LoadBoard(str(pcb))      # a board that had tracks removed gives no track list any more
            closed = rh.finish(b, pcb, name, anchor=header_anchor(b, r))
            if closed:
                pcbnew.SaveBoard(str(pcb), b)
                subprocess.run(fill, capture_output=True)
                b = pcbnew.LoadBoard(str(pcb))
            if not dropped and not closed:
                break
        if port_parts(b):
            b = trim(b, pcb, name, fill)
            b = pcbnew.LoadBoard(str(pcb))          # with the zones as filled on disk (nothing to finish or trim: b has none)
            for _ in range(3):
                if not tie_islands(b):
                    break
                pcbnew.SaveBoard(str(pcb), b)
                subprocess.run(fill, capture_output=True)
                b = pcbnew.LoadBoard(str(pcb))
    print(f"{name}: {len(b.GetTracks())} segments and vias in all")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
