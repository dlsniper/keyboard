#!/usr/bin/env python3
"""Route the hub boards (M2 step 2): hub-core, battery, hub-conn, chain-cap.

Run with KiCad's Python (KiCad closed), on a board fresh from tools/pcb_hub.py --force:
    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/route_hub.py <board> [--passes 30]
One command that repeats until the check is clean: tools/route_hub.sh <board> [tries].
On a routed board, without routing again: `--finish` (close what is open), `--tidy` (loose stubs, close via pairs),
`--through-vias` (vias the router's import marked as buried, F to B, become through vias; nothing moves).
(port-module, the module-side port board, was routed here too until 2026-12-17: the port is on the key boards now, drawn by tools/route_keys.py.)

hub-core (2 layers): every track and via by script since 2026-12-17 (core_copper, lists CORE_*), no autorouter; GND pours on both sides.
battery (2 layers): everything by Freerouting, then GND pours on both sides.
chain-cap (2 layers): sixteen scripted lines, no autorouter (cap_copper).

hub-conn (4 layers; user, 2026-11-13): F parts and signals, In1 an unbroken GND plane, In2 power and signals, B signals.
The heavy copper is drawn here, locked, before the autorouter runs; the autorouter then adds the thin rest
(0.2 mm signals, 0.4 mm for the small branches of supply nets) on F, In2 and B and never on In1 (a power layer
in its input):
- chain seam (target pads on B): every pack line has a pad in the north row and one in the south row, in mirrored
  order, so no two of them can be joined on one layer between the rows. North pads go through a via to In2, south
  across the pad block between the columns, and down to B again; on B all ten ends then sit in one row and the
  pairs nest (PACK1 outermost), joined by five lanes south of the pads: the comb. A lane is closed in by the
  lanes around it, so each leaves through two vias and an In2 trunk to its pack column;
- pack column: entry vias, PACK copper to the Schottky's anodes, its cathode tab to VBAT areas and the VBAT vias down to
  the VBAT bus on In2 (along the columns, then up to the battery switch);
- SYS node on F between the two switches, the bulk capacitors and the converter's input capacitors;
- host port (rear strip): VBUS_CONN from the receptacle on an In2 bar to the eFuse's IN pads, VBUS_IN from its OUT
  pads as a trunk on F to the front, then on B to the USB switch;
- converter, as the TPS552892 datasheet layout: VIN and VOUT copper from the strips to the capacitor row, PGND
  between them and out both ends of its strip to vias, SW1 / SW2 through the boot capacitors' pads to the inductor;
- +5V: vias at the output capacitors, a trunk on In2 to the three ports and the 220 uF, vias at each source switch;
- port VBUS: from the switch through vias to an In2 bar and the receptacle's two VBUS through-pins.
Before the autorouter: a GND via beside every SMD GND pad. After it: the In1 plane, GND pours on F, In2 and B, and
a small maze router (finish) for the handful of connections the autorouter leaves open on every run.
[check at the PCB review] AGND is not a separate island: pins 2, 5, 17 and the FSW / FB / COMP / EN parts go to the
In1 plane by their own vias, away from the power loop (the datasheet joins AGND and PGND at the VCC capacitor).
"""
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcb_hub as ph  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
JAR = Path(os.environ.get("FREEROUTING_JAR") or Path.home() / ".kicad-mcp/freerouting.jar")
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
mm, MM = pcbnew.FromMM, pcbnew.ToMM
F, I1, I2, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
ZONE_CLEARANCE, ZONE_MIN = 0.25, 0.2


class Cu:
    """Scripted copper on a placed board. Coordinates in KiCad mm."""

    def __init__(self, b):
        self.b = b
        self.fps = {f.GetReference(): f for f in b.GetFootprints()}
        self.count = 0

    def find(self, prefix, *nets):
        got = [r for r, f in self.fps.items() if r.rstrip("0123456789") == prefix
               and set(nets) <= {p.GetNetname().lstrip("/").split("~")[0] for p in f.Pads()}]     # "~J": split_at_arrays
        if len(got) != 1:
            sys.exit(f"{prefix} with nets {nets}: {got}")
        return got[0]

    def pad(self, ref, num):
        p = self.fps[ref].FindPadByNumber(num).GetPosition()
        return MM(p.x), MM(p.y)

    def mean(self, ref, *nums):
        pts = [self.pad(ref, n) for n in nums]
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)

    def nearest(self, xy, net, value="100n", reach=4.0):
        """The pad on `net` of the nearest capacitor of this value: a decoupling capacitor placed at its pin."""
        d, x, y = min((math.hypot(MM(p.GetPosition().x) - xy[0], MM(p.GetPosition().y) - xy[1]), MM(p.GetPosition().x), MM(p.GetPosition().y))
                      for f in self.fps.values() if f.GetValue() == value for p in f.Pads() if p.GetNetname().lstrip("/") == net)
        if d > reach:
            sys.exit(f"no {value} on {net} within {reach} mm of {xy}")
        return x, y

    def net(self, name):
        n = self.b.FindNet(name) or self.b.FindNet("/" + name)
        if n is None:
            sys.exit(f"no net {name}")
        return n

    def track(self, net, pts, w, layer=F):
        net = self.net(net)
        for p, q in zip(pts, pts[1:]):
            if math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-6:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(pcbnew.VECTOR2I(mm(p[0]), mm(p[1]))); t.SetEnd(pcbnew.VECTOR2I(mm(q[0]), mm(q[1])))
            t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(net); t.SetLocked(True)
            self.b.Add(t)
            self.count += 1

    def via(self, net, x, y, d=0.8, drill=0.4):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        v.SetWidth(F, mm(d)); v.SetDrill(mm(drill)); v.SetNet(self.net(net)); v.SetLocked(True)
        self.b.Add(v)
        self.count += 1


# ---- hub-conn: the heavy copper ------------------------------------------------------------------------------------
LANE_Y = {5: 78.4, 4: 79.8, 3: 81.2, 2: 82.6, 1: 84.0}       # comb lanes on B, innermost pair nearest the pads
LANE_W, STUB_W, TRUNK_W = 1.2, 0.9, 1.2


def chain(c):
    """Chain seam target pads: vias, transfers, comb, trunks to the pack columns (see the header)."""
    j = c.find("J", "AUX_5V", "PACK1")
    pads = {p.GetNumber(): (MM(p.GetPosition().x), MM(p.GetPosition().y), p.GetNetname().lstrip("/")) for p in c.fps[j].Pads()}
    ys = sorted({round(v[1], 2) for v in pads.values()})
    if len(ys) != 2:
        sys.exit(f"chain pads: rows {ys}")
    y_n, y_s = ys
    ends = {}                                                   # pack -> x of its two ends in the south row
    for x, y, net in pads.values():
        north = abs(y - y_n) < 0.01
        if net == "GND":
            vy = y - 2.25 if north else y + 2.28
            c.track(net, [(x, y), (x, vy)], 0.5, B)
            c.via(net, x, vy, 0.6, 0.3)
        elif net == "AUX_5V":                                  # a via each; the autorouter joins the south pin to the north one
            vy = y - 2.25 if north else y + 2.33
            c.track(net, [(x, y), (x, vy)], 1.0 if north else 0.5, B)
            c.via(net, x, vy, 0.6, 0.3)
            if north:
                # user, 2026-11-24 (options UI; not chosen: 0.8 / 0.5 mm in place, leave thin): the Qi feed is a 1.0 mm
                # trunk on B from the north pin to the unfitted fuse (about 13 mOhm, 2 A at about 7 K; the battery boards
                # carry it at 1.5 mm). North between the PACK transfers' vias, west above them, a step south to pass
                # between the two GND vias of the capacitors at the USB switch, two vias under the fuse's pad.
                f1 = c.find("F", "AUX_5V")
                fx, fy = c.pad(f1, "1")
                y_e, y_w = y - 4.48, y - 3.90
                if not (1.2 < y_w - fy < 1.6 and fx < x - 20):
                    sys.exit("AUX_5V: the fuse is not where the trunk expects it")
                c.track(net, [(x, vy), (x, y_e + 0.5), (x - 0.5, y_e), (x - 6.1, y_e), (x - 6.68, y_w), (fx - 0.45, y_w)], 1.0, B)
                for dx in (-0.45, 0.45):
                    c.via(net, fx + dx, y_w, 0.6, 0.3)
                c.track(net, [(fx - 0.45, y_w), (fx + 0.45, y_w)], 0.6)
                c.track(net, [(fx, y_w), (fx, fy)], 1.0)
        else:
            n = int(net[-1])
            if north:
                # robustness review 6 (user, 2026-11-14): two vias at each end of the transfer, not one
                c.track(net, [(x, y), (x, y - 3.35)], STUB_W, B)
                c.via(net, x, y - 2.25); c.via(net, x, y - 3.35)
                c.track(net, [(x, y - 3.35), (x, y - 2.25), (x + 1.27, y - 1.3), (x + 1.27, y_s + 4.53)], STUB_W, I2)
                c.via(net, x + 1.27, y_s + 3.43); c.via(net, x + 1.27, y_s + 4.53)
                c.track(net, [(x + 1.27, y_s + 3.43), (x + 1.27, LANE_Y[n])], STUB_W, B)
                ends.setdefault(n, []).append(x + 1.27)
            else:
                c.track(net, [(x, y), (x, LANE_Y[n])], STUB_W, B)
                ends.setdefault(n, []).append(x)
    for n, xs in ends.items():
        c.track(f"PACK{n}", [(min(xs), LANE_Y[n]), (max(xs), LANE_Y[n])], LANE_W, B)
    # exits: two vias on the lane, an In2 trunk along the lane's own y, then south into the column
    entry = {n: (ph.COL_X0 + ph.COL_W * col + ph.ST_ENTRY[0], ph.COL_Y0 + ph.ST_ENTRY[1]) for col, n in enumerate(ph.COL_PACK)}
    exit_x = {1: None, 2: 116.85, 3: 118.15, 4: 124.75, 5: 122.65}
    for n, (ex, ey) in entry.items():
        net, y = f"PACK{n}", LANE_Y[n]
        if n == 1:                                              # outermost lane: straight south on B
            c.track(net, [(ex, y), (ex, ey + 1.1)], LANE_W, B)
        else:
            x = exit_x[n]
            if not min(ends[n]) < x - 0.55 and x + 0.55 < max(ends[n]):
                sys.exit(f"exit of PACK{n} is off its lane")
            c.via(net, x - 0.55, y); c.via(net, x + 0.55, y)
            s = 1 if (ex if n != 5 else 137.5) > x else -1          # two more along the lane, where the trunk runs over it
            for d in (1.65, 2.75):
                if min(ends[n]) + 0.4 <= x + s * d <= max(ends[n]) - 0.4:
                    c.via(net, x + s * d, y)
                else:
                    print(f"PACK{n}: no lane under an exit via at {x + s * d:.2f}")
            path = [(x, y), (ex, y), (ex, ey + 1.1)] if n != 5 else [(x, y), (137.5, y), (137.5, 84.5), (ex, 84.5), (ex, ey + 1.1)]
            c.track(net, path, TRUNK_W, I2)                     # PACK5 steps round the mounting hole
        for dy in (0.0, 1.1):                                   # four entry vias (robustness review 6)
            c.via(net, ex - 0.55, ey + dy); c.via(net, ex + 0.55, ey + dy)
    return entry


def stages(c, entry):
    """Pack columns: PACK to the Schottky's two anode pads, its cathode tab to the VBAT vias and down to the In2 bus
    (the VBAT heat areas are zones: power_areas)."""
    bus_y = ph.COL_Y0 + ph.ST_VBAT_Y
    last = 0.0
    for col, n in enumerate(ph.COL_PACK):
        x0, pk_ = ph.COL_X0 + ph.COL_W * col, f"PACK{n}"
        ex, ey = entry[n]
        d = c.find("D", pk_, "VBAT")
        (ax1, ay), (ax2, _) = c.pad(d, "1"), c.pad(d, "2")
        sx = (ax1 + ax2) / 2
        c.track(pk_, [(sx, ey), (sx, ay - 1.5)], 2.6)
        for ax in (ax1, ax2):                                   # a track must end in a pad to count as connected
            c.track(pk_, [(ax, ay - 1.5), (ax, ay)], 1.4)
        tv = c.find("D", pk_, "GND")
        c.track(pk_, [c.pad(tv, "1"), (ex - 0.55, c.pad(tv, "1")[1]), (ex - 0.55, ey)], 1.0)
        kx, ky = c.pad(d, "3")
        vx = x0 + 10.9
        c.track("VBAT", [(kx, ky), (vx, ky + 3.0), (vx, bus_y + 0.95)], 2.0)
        for dx in (-1.05, 0.0, 1.05):
            c.via("VBAT", vx + dx, bus_y)
        for dx in (-0.525, 0.525):                              # robustness review 6: five, not three (4.2-5 A)
            c.via("VBAT", vx + dx, bus_y + 0.95)
        hx0, hy0, hx1, hy1 = ph.ST_HEAT                         # heat: top area to the inner-2 area, west of the tab
        for k in range(4):
            for dx in (0.8, 2.2):
                c.via("VBAT", x0 + hx0 + dx, ph.COL_Y0 + hy0 + 1.1 + 1.5 * k, 0.6, 0.3)
        last = max(last, vx)
    # VBAT bus on In2 along the columns, up to the battery switch
    q18 = c.find("Q", "QB_G", "SYS")
    sx, sy = c.pad(q18, "5")
    c.track("VBAT", [(last, bus_y), (86.9, bus_y), (86.9, sy)], 3.0, I2)
    c.track("VBAT", [(sx + 0.6, sy), (87.2, sy)], 2.2)
    for x, y in ((86.4, sy - 1.0), (86.4, sy), (86.4, sy + 1.0), (87.5, sy - 0.5), (87.5, sy + 0.5)):
        c.via("VBAT", x, y)


def sys_node(c):
    """USB switch, battery switch, bulk capacitors, trunk to the converter's input capacitors, VBUS_IN trunk."""
    ix, iy = ph.CONV
    q20, q18 = c.find("Q", "VBUS_IN", "SYS"), c.find("Q", "QB_G", "SYS")
    tx = 79.6
    c.track("SYS", [(tx, c.pad(q20, "5")[1] + 0.2), (tx, iy - 3.4)], 2.2)
    caps = sorted((r for r, f in c.fps.items() if r.startswith("C") and f.GetValue() == "47u"
                   and MM(f.GetPosition().y) < 80), key=lambda r: c.pad(r, "1")[1])
    (x2, y2), (x1, y1) = c.pad(caps[0], "1"), c.pad(caps[1], "1")
    c.track("SYS", [(x2, y2), (x1, y1), (tx - 0.6, y1)], 1.2)
    can = next(r for r, f in c.fps.items() if f.GetValue() == "220u" and "/SYS" in [p.GetNetname() for p in f.Pads()])
    c.track("SYS", [c.pad(can, "1"), (tx, c.pad(can, "1")[1])], 2.0)
    c.track("SYS", [(tx, c.pad(q18, "2")[1]), (c.pad(q18, "2")[0] - 0.45, c.pad(q18, "2")[1])], 1.5)
    gx, gy = c.pad(q18, "4")                      # its gate, the pin beside the three SYS pins: a stub south for the router
    c.track("QB_G", [(gx, gy), (gx, gy + 1.2)], 0.2)
    # converter input: bar along the capacitor row, neck from the VIN strip
    u = c.find("U", "FSW")
    c34 = min((r for r, f in c.fps.items() if r.startswith("C") and "/SYS" in [p.GetNetname() for p in f.Pads()]
               and abs(c.pad(r, "1")[1] - (iy - 3.4)) < 0.01), key=lambda r: c.pad(r, "1")[0])
    c.track("SYS", [(tx, iy - 3.4), c.pad(c34, "1")], 1.3)
    vx = c.pad(u, "7")[0]
    c.track("SYS", [(vx, iy - 1.4), (vx, iy - 3.2)], 0.25)
    # VBUS_IN: down the trunk of host_port(), under the board to the switch
    bx = ph.VBUS_TRUNK_X
    for dx in (-1.0, 0.0, 1.0):
        for y in (68.35, 69.45):
            c.via("VBUS_IN", bx + dx, y)
    qx, qy = c.mean(q20, "1", "2", "3")
    c.track("VBUS_IN", [(bx, 68.9), (80.7, 68.9)], 2.5, B)
    for x in (78.5, 79.6, 80.7):
        c.via("VBUS_IN", x, 68.9)
    c.track("VBUS_IN", [(78.5, 68.9), (80.7, 68.9)], 0.8)
    c.track("VBUS_IN", [(qx, qy - 0.35), (qx, 68.9)], 1.5)


HOST_VIAS = [(x, y) for x in (70.9, 72.1) for y in (46.9, 47.9, 48.9)]     # VBUS_CONN, inner 2 to the eFuse's side


def host_port(c):
    """Host port in the rear strip (placement: pcb_hub.host_port). VBUS_CONN: the receptacle's pin pairs (A9/B4, A4/B9;
    their barrels join the layers) onto a 2 mm bar on inner 2 along the front of the pin rows, six vias, an area on top
    at the IN pads and the input capacitors. VBUS_IN: an area on top at the OUT pads, the SMF6.0A and the output
    capacitor, then a 3 mm trunk on top to the front. DMODE, PGTH and GND go inwards to the exposed pad, three vias in it.
    Receptacle: D+ (A6, B6) joined on top and D- (A7, B7) on the bottom, crossing between the rows; CC2 (B5, rear row) out
    on the bottom through the lane between the rows and past the GND pins. The areas are in power_areas()."""
    u, j = c.find("U", "HOST_OVP"), c.find("J", "VBUS_CONN", "CC1", "USB_DP")
    nets = {p.GetNumber(): p.GetNetname().lstrip("/") for p in c.fps[u].Pads()}
    if {nets[str(n)] for n in range(4, 9)} != {"VBUS_IN"} or {nets[str(n)] for n in range(9, 15)} != {"VBUS_CONN"} \
            or {nets[n] for n in ("1", "3", "16", "21")} != {"GND"}:
        sys.exit(f"eFuse pads carry other nets than the copper is drawn for: {nets}")
    ex, ey = c.pad(u, "21")
    if not (c.pad(u, "4")[0] < ex < c.pad(u, "13")[0] and c.pad(u, "17")[1] < ey < c.pad(u, "7")[1]):
        sys.exit("eFuse is not turned as the copper expects")
    for n in ("1", "3", "16"):
        x, y = c.pad(u, n)
        c.track("GND", [(x, y), (ex + (0.5 if x > ex else -0.5), y)], 0.2)
    for dy in (-0.9, 0.0, 0.9):
        c.via("GND", ex, ey + dy, 0.6, 0.3)
    # VBUS_CONN
    front = c.pad(j, "A9")[1] + 2.19                            # 0.84 mm from the bar to the pin row's pads
    for a, bb in (("A9", "B4"), ("A4", "B9")):
        if abs(c.pad(j, a)[0] - c.pad(j, bb)[0]) > 0.01 or {c.fps[j].FindPadByNumber(n).GetNetname() for n in (a, bb)} != {"/VBUS_CONN"}:
            sys.exit("host receptacle: VBUS pins are not in pairs")
        c.track("VBUS_CONN", [(c.pad(j, a)[0], front), c.pad(j, bb)], 0.5, I2)
        c.track("VBUS_CONN", [c.pad(j, a), c.pad(j, bb)], 0.3)
    vx = sum(x for x, _ in HOST_VIAS) / len(HOST_VIAS)
    c.track("VBUS_CONN", [(c.pad(j, "A4")[0], front), (vx, front)], 2.0, I2)
    c.track("VBUS_CONN", [(vx, front), (vx, HOST_VIAS[0][1] + 0.2)], 2.0, I2)
    for x, y in HOST_VIAS:
        c.via("VBUS_CONN", x, y, 0.6, 0.3)
    r_div = c.find("R", "VBUS_CONN", "HOST_OVP")
    dx, dy = c.pad(r_div, "1")
    c.track("VBUS_CONN", [(dx, dy), (dx, 46.8)], 0.4)
    # VBUS_IN trunk
    c.track("VBUS_IN", [(ph.VBUS_TRUNK_X, 48.2), (ph.VBUS_TRUNK_X, 68.9)], 3.0)
    # small signals at the eFuse's north pins
    r_lim, r_gnd, r_ov = c.find("R", "HOST_ILIM", "HOST_ILIM_M"), c.find("R", "HOST_ILIM_M", "GND"), c.find("R", "HOST_OVP", "GND")
    c.track("HOST_ILIM", [c.pad(u, "17"), c.pad(r_lim, "1")], 0.2)
    c.track("HOST_ILIM_M", [c.pad(r_lim, "2"), c.pad(r_gnd, "1")], 0.2)
    (x, y), (rx, ry) = c.pad(u, "19"), c.pad(c.find("R", "HOST_IMON", "GND"), "1")
    c.track("HOST_IMON", [(x, y), (x, ry + 0.65), (x - 0.65, ry), (rx, ry)], 0.2)
    (x, y), (rx, ry) = c.pad(u, "20"), c.pad(c.find("R", "GP22", "+3V3"), "2")
    c.track("GP22", [(x, y - 0.3), (x - 0.25, y - 0.55), (rx + 1.15, y - 0.55), (rx, ry)], 0.2)
    c.track("GP22", [(x, y), (x, y - 0.3)], 0.2)
    (x, y), (rx, ry) = c.pad(u, "15"), c.pad(r_ov, "1")
    gap = (c.pad(r_gnd, "1")[0] + rx) / 2                       # between the two resistors' pads
    c.track("HOST_OVP", [(x, y), (gap - 0.8, y), (gap, y - 0.8), (gap, ry + 0.5), (gap + 0.5, ry), (rx, ry), c.pad(r_div, "2")], 0.2)
    # receptacle pairs
    for a, bb, layer in (("A6", "B6", F), ("A7", "B7", B)):
        c.track(c.fps[j].FindPadByNumber(a).GetNetname(), [c.pad(j, a), c.pad(j, bb)], 0.2, layer)
    esd = c.find("U", "USB_DP", "USB_DN", "VBUS_IN")            # its GND via, between the inner-2 bar and the pad
    (gx, gy) = c.pad(esd, "2")
    c.track("GND", [(gx, gy), (gx, front + 1.55)], 0.2)
    c.via("GND", gx, front + 1.55, 0.6, 0.3)
    # D+ and D- through the array to the stack connector, so that a strike passes it first (tools/esd_stub.py)
    stack = c.find("J", "USB_DP", "USB_DN", "SCK")
    dp, dn = [{q.GetNumber() for q in c.fps[esd].Pads() if q.GetNetname() == f"/{n}"} for n in ("USB_DP", "USB_DN")]
    if (dp, dn) != ({"1", "6"}, {"3", "4"}) or c.pad(esd, "1")[0] < c.pad(esd, "3")[0]:
        sys.exit("host port: the USBLC6 is not turned as the copper expects")
    (ax, ay), (p1x, p1y), (p6x, p6y), (sx, sy) = c.pad(j, "A6"), c.pad(esd, "1"), c.pad(esd, "6"), c.pad(stack, "7")
    c.track("USB_DP", [(ax, ay), (ax, p1y - 1.2 - (p1x - ax)), (p1x, p1y - 1.2), (p1x, p1y), (p6x, p6y),
                       (p6x, sy - 0.4 - (sx - p6x)), (sx, sy - 0.4), (sx, sy)], 0.2)
    (ax, ay), (p3x, p3y), (p4x, p4y), (sx, sy) = c.pad(j, "A7"), c.pad(esd, "3"), c.pad(esd, "4"), c.pad(stack, "9")
    c.track("USB_DN", [(ax, ay), (ax, p3y - 0.7 - (p3x - ax)), (p3x, p3y - 0.7), (p3x, p3y), (p4x, p4y), (p4x, p4y + 1.26)], 0.2)
    c.via("USB_DN", p4x, p4y + 1.26, 0.6, 0.3)
    c.track("USB_DN", [(p4x, p4y + 1.26), (sx - (sy - p4y - 1.26), p4y + 1.26), (sx, sy)], 0.2, B)
    (bx, by), mid = c.pad(j, "B5"), (c.pad(j, "A5")[1] + c.pad(j, "B5")[1]) / 2
    lane = (c.pad(j, "B1")[0] - 0.35 + min(p.GetPosition().x for p in c.fps[j].Pads() if p.GetNumber() == "SH") / 1e6 + 0.45) / 2   # between the GND pins and the shell lug
    c.track("CC2", [(bx, by), (bx - 0.425, mid), (lane, mid), (lane, c.pad(j, "A5")[1] + 0.7)], 0.2, B)


def converter(c):
    ix, iy = ph.CONV
    u = c.find("U", "FSW")
    if not (c.pad(u, "7")[0] > ix > c.pad(u, "11")[0] and abs(c.pad(u, "9")[0] - ix) < 0.01):
        sys.exit("converter: VIN strip is not east of the VOUT strip")
    row = sorted((r for r, f in c.fps.items() if r.startswith("C") and abs(c.pad(r, "1")[1] - (iy - 3.4)) < 0.01
                  and MM(f.GetPosition().x) < 80), key=lambda r: c.pad(r, "1")[0])
    out = [r for r in row if c.fps[r].FindPadByNumber("1").GetNetname() == "/+5V"]
    # +5V: strips 11-13 to the capacitor row, bar, vias, In2 trunk
    c.track("+5V", [(c.pad(u, "12")[0], iy - 1.75), (c.pad(u, "12")[0], iy - 3.4)], 1.25)
    c.track("+5V", [c.pad(out[-1], "1"), c.pad(out[0], "1")], 1.3)
    vy = iy - 1.6
    c.track("+5V", [c.pad(out[0], "1"), (55.7, vy)], 2.2)
    for x in (54.6, 55.7, 56.8):                  # robustness review 6: 0.6 mm drills (no room for a second row beside the
        c.via("+5V", x, vy, 1.0, 0.6)             # capacitor pads): one and a half times the barrel of a 0.4 mm via each
    # PGND: north between the VIN and VOUT capacitors to a bar along their GND pads with a via row; south between the
    # boot capacitors to vias under the inductor
    y_g = min(c.pad(r, "2")[1] for r in row)
    c.track("GND", [(ix, iy - 1.4), (ix, iy - 2.3), (ix - 0.1, iy - 2.5)], 0.3)
    c.track("GND", [(ix - 0.1, iy - 2.5), (ix - 0.1, y_g)], 0.85)
    c.via("GND", ix - 0.1, iy - 2.35, 0.6, 0.3); c.via("GND", ix - 0.1, iy - 3.2, 0.6, 0.3)    # robustness review 5
    c.track("GND", [(c.pad(row[0], "2")[0], y_g), (c.pad(row[-1], "2")[0], y_g)], 1.3)
    for r in row:
        x, y = c.pad(r, "2")
        if y - y_g > 0.01:
            c.track("GND", [(x, y), (x, y_g)], 1.0)
    x = c.pad(row[0], "2")[0] - 0.7
    c.track("GND", [(x, y_g - 1.0), (c.pad(row[-1], "2")[0] + 0.6, y_g - 1.0)], 0.9)
    while x < c.pad(row[-1], "2")[0] + 0.7:
        c.via("GND", x, y_g - 1.0, 0.6, 0.3)
        x += 1.5
    c.track("GND", [(ix, iy + 1.4), (ix, iy + 4.5)], 0.3)
    c.track("GND", [(ix, iy + 4.5), (ix, iy + 11.2)], 0.9)
    for dy in (5.6, 7.0, 8.4, 9.8, 11.2):
        c.via("GND", ix, iy + dy, 0.6, 0.3)
    # switch nodes
    ind = c.find("L", "L1")
    for net, pin, cap, lpad in (("L1", "8", c.find("C", "BOOT1"), "1"), ("L2", "10", c.find("C", "BOOT2"), "2")):
        sx = c.pad(u, pin)[0]
        s = 1 if sx > ix else -1
        cx, cy = c.pad(cap, "2")
        if c.fps[cap].FindPadByNumber("2").GetNetname() != "/" + net or abs(cx - (ix + s * 0.96)) > 0.05:
            sys.exit(f"boot capacitor {cap}: pad 2 is not on {net} at the strip")
        lx, ly = c.pad(ind, lpad)
        if (lx - ix) * s < 1:
            sys.exit("inductor is turned the wrong way")
        c.track(net, [(sx, iy + 1.4), (sx, iy + 2.8)], 0.25)
        c.track(net, [(cx, cy), (ix + s * 1.9, iy + 5.5), (ix + s * 2.3, iy + 6.4)], 0.9)
    # VCC: pin 18 west into the 1 uF at the pins, on to the 22 uF below it (PCB review; user, 2026-11-14)
    vx, vy = c.pad(u, "18")
    cs_, cv = (next(r for r, f in c.fps.items() if f.GetValue() == v and "/VCC5" in [p.GetNetname() for p in f.Pads()]) for v in ("1u", "22u"))
    (sx, sy), (bx, by) = c.pad(cs_, "1"), c.pad(cv, "1")
    if not (vx - 2.2 < sx < vx - 1.2 and abs(sy - vy) < 0.4 and bx < sx - 1.5 and by > sy + 2):
        sys.exit("converter: the VCC capacitors are not where the copper expects them")
    c.track("VCC5", [(vx, vy + 0.2), (sx, vy + 0.2)], 0.3)
    c.track("VCC5", [(sx - 0.375, vy + 0.2), (sx - 0.375, by - 0.6), (bx + 1.05, by)], 0.3)
    gx, gy = c.pad(cs_, "2")
    c.track("GND", [(gx, gy), (gx - 0.225, gy + 1.05)], 0.4)
    c.via("GND", gx - 0.225, gy + 1.05, 0.6, 0.3)
    ax, ay = c.pad(u, "17")                       # GND pin beside it: its own via, between the COMP track and the 1 uF
    c.track("GND", [(ax, ay), (ax - 0.5, ay), (ax - 0.75, ay - 0.25), (sx - 0.875, ay - 0.25)], 0.2)
    c.via("GND", sx - 0.875, ay - 0.25, 0.6, 0.3)
    # 22 uF: its GND pad to the plane at once
    gx, gy = c.pad(cv, "2")
    c.track("GND", [(gx - 0.8, gy + 1.45), (gx - 0.8, gy), (gx + 0.8, gy), (gx + 0.8, gy + 1.45)], 0.8)
    c.via("GND", gx - 0.8, gy + 1.45, 0.6, 0.3); c.via("GND", gx + 0.8, gy + 1.45, 0.6, 0.3)
    # COMP and FB (PCB review; places in tools/pcb_hub.py): pin 15 straight west into the 470 p, on between that
    # capacitor's own pads (under its body) and down to the 12 k and the 15 n below it; pin 14 north-west round the
    # 470 p to the divider. Every ground end has its own via to the plane (user, 2026-11-14: quiet corner, no separate island).
    c40, r89, c39 = c.find("C", "COMP", "GND"), c.find("R", "COMP", "COMP_C"), c.find("C", "COMP_C", "GND")
    r87, r88 = c.find("R", "+5V", "FB"), c.find("R", "FB", "GND")
    (x15, y15), (ax, ay), (rx, ry) = c.pad(u, "15"), c.pad(c40, "1"), c.pad(r89, "1")
    if not (ax < x15 - 2 and abs(ay - y15) < 0.5 and rx < ax - 2 and ry > ay + 1.5 and c.pad(c39, "1")[1] > c.pad(r89, "2")[1]):
        sys.exit("converter: the COMP parts are not where the copper expects them")
    c.track("COMP", [(x15, y15), (ax, y15)], 0.2)
    c.track("COMP", [(ax, ay), (ax - 0.85, ay + 0.3), (ax - 0.85, ry - 0.55), (rx + 1.15, ry), (rx, ry)], 0.2)
    c.track("COMP_C", [c.pad(r89, "2"), c.pad(c39, "1")], 0.2)
    gx, gy = c.pad(c40, "2")
    c.track("GND", [(gx, gy), (gx + 0.285, gy + 1.4)], 0.4)
    c.via("GND", gx + 0.285, gy + 1.4, 0.6, 0.3)
    gx, gy = c.pad(c39, "2")
    c.track("GND", [(gx, gy), (gx, gy + 1.4)], 0.4)
    c.via("GND", gx, gy + 1.4, 0.6, 0.3)
    (x14, y14), (fx, fy) = c.pad(u, "14"), c.pad(r87, "2")
    c.track("FB", [(x14, y14), (x14 - 0.6, y14), (x14 - 1.45, y14 - 0.85), (fx + 2.0, y14 - 0.85), (fx + 1.0, fy - 0.9), (fx + 0.85, fy - 0.4),
                   (fx + 0.6, fy), (fx, fy)], 0.2)
    c.track("FB", [(fx, fy), c.pad(r88, "1")], 0.2)
    px, py = c.pad(r87, "1")
    c.track("+5V", [(px, py), (px, iy - 1.5)], 0.4)


def rail_5v(c):
    """+5V trunk on In2 to the 220 uF and the three ports; port VBUS to the receptacle."""
    iy = ph.CONV[1]
    ty = ph.TRUNK_Y
    ports = sorted(MM(f.GetPosition().x) for r, f in c.fps.items() if "MODULE PORT" in f.GetValue())
    feeds = []                                      # where each port's feed leaves the trunk: the trunk ends at the last one
    can = next(r for r, f in c.fps.items() if f.GetValue() == "220u" and "/+5V" in [p.GetNetname() for p in f.Pads()])
    cx, cy = c.pad(can, "1")
    c.track("+5V", [(63.0, ty), (63.0, cy - 2.2)], 2.4, I2)
    c.track("+5V", [(cx, cy), (63.0, cy - 2.2)], 2.0)
    for x in (61.8, 63.0, 64.2):
        c.via("+5V", x, cy - 2.2)
    for px in ports:
        p = next(r[-1] for r, f in c.fps.items() if "MODULE PORT" in f.GetValue() and abs(MM(f.GetPosition().x) - px) < 0.01
                 for r in [f.GetValue()])
        u, j, vb = c.find("U", f"REF_{p}"), c.find("J", f"SCK_{p}"), f"VBUS_{p}"
        ux, uy = c.mean(u, "2", "3", "4", "5")
        if ux < px + 10:
            sys.exit(f"port {p}: the source switch's input pins do not face east")
        bx = px + 13.2
        notch = [100 - ny for nx, ny in ph.g.CORE_XY if 100 + nx - 5.5 < px + 12.2 + 1.5 and ty < 100 - ny < uy]
        if notch:                                   # port C: the feed passes west of the east-front post's notch, then back under the switch
            turn = notch[0] + ph.g.BOSS_D / 2 + ph.g.NOTCH_CLR + 2.2
            c.track("+5V", [(px + 9.2, ty), (px + 9.2, turn), (px + 12.2, turn + 3.0), (px + 12.2, uy + 0.6)], 3.0, I2)
            feeds.append(px + 9.2)
        else:
            c.track("+5V", [(px + 12.2, ty), (px + 12.2, uy + 0.6)], 3.0, I2)
            feeds.append(px + 12.2)
        for x, y in ((bx, uy - 0.55), (bx, uy + 0.55), (px + 12.2, uy)):       # EN and FLT, the pins above and below, leave east past them
            c.via("+5V", x, y)
        c.track("+5V", [(bx, uy - 0.55), (bx, uy + 0.55)], 0.8)
        c.track("+5V", [(bx, uy), (ux + 0.6, uy)], 1.5)
        x7, y7 = c.pad(u, "7")                                                # the fifth input pin, on the north side: its own via
        c.track("+5V", [(x7, y7), (x7, y7 - 0.6), (x7 + 0.65, y7 - 1.0)], 0.2)
        c.via("+5V", x7 + 0.65, y7 - 1.0, 0.6, 0.3)
        ox, oy = c.mean(u, "14", "15")
        c.track(vb, [(ox, oy), (px + 7.6, oy), (px + 6.6, oy + 1.0)], 0.7)     # slanted: CC2, the pin beside it, leaves west
        c.track(vb, [(px + 6.6, oy + 1.0), (px + 6.6, 135.8)], 1.2)
        gx, gy = c.pad(u, "12")
        c.track("GND", [(gx, gy), (gx + 0.85, gy)], 0.2)
        c.via("GND", *c.pad(u, "21"), 0.6, 0.3)                  # the GND pin between CC1 and CC2: to the exposed pad
        for d in (-0.85, 0.85):                                  # PCB review: more than one via under the exposed pad
            c.via("GND", c.pad(u, "21")[0], c.pad(u, "21")[1] + d, 0.6, 0.3)
        c.via(vb, px + 6.6, 133.4); c.via(vb, px + 6.6, 134.6); c.via(vb, px + 6.6, 135.8)     # three (robustness review 6)
        # In2 bar close in front of the A row (just clear of the locating peg), not further north: the band it covers
        # takes no via, and the A row's signals need theirs between the row and the ESD arrays
        by = c.pad(j, "A1")[1] + 4.92 - 5.6
        c.track(vb, [(px + 6.6, 134.6), (px + 6.6, by), (px + 1.2, by)], 1.0, I2)    # from the first via: both carry
        c.track(vb, [(px + 1.2, by), (px - 1.2, by)], 0.5, I2)
        for a, bb in (("A9", "B4"), ("A4", "B9")):
            tx, ty2 = c.pad(j, bb)
            c.track(vb, [(tx, by), (tx, ty2)], 0.5, I2)
            c.track(vb, [c.pad(j, a), (tx, ty2)], 0.3)
        tvs = c.find("D", vb, "GND")                             # PCB review: at the vias, its VBUS pads in the top area (power_areas)
        if not (abs(c.pad(tvs, "5")[0] - (px + 6.8)) < 0.01 and 136.9 < c.pad(tvs, "5")[1] < 137.7):
            sys.exit(f"port {p}: the VBUS TVS is not at the VBUS vias")
        receptacle(c, j, p)
    c.track("+5V", [(55.7, iy - 1.6), (55.7, ty), (max(feeds), ty)], 3.0, I2)      # no stub past the last feed (ports[-1] + 9.2)


def receptacle(c, j, p):
    """Module-port receptacle (Shou Han TYPE-C 24P QCHT; was Amphenol 12401548E4-2A, same pin grid), the pins the autorouter does not get out. x, y from its origin,
    y negative towards the board. A row (SMD, y -4.92) leaves north on top: a 1.3 mm stub out of every signal pad, and its
    three GND pads go south to the GND through-pins instead of to vias (a via north of the row shuts its neighbours in). B pins: the row at y -3.71 stands in front of
    the row at y -3.01 with 0.15 mm between neighbours, so of the rear row only the pins beside the two wide gaps get
    north (MOSI on the bottom, MISO on inner 2, SCK on the bottom, each a stub past the front row), and the two in the
    middle (LED data, CC2) leave south and go round the shell pin and the locating peg on the bottom."""
    ox, oy = c.pad(j, "A1")[0] + 2.75, c.pad(j, "A1")[1] + 4.92
    def at(x, y):
        return ox + x, oy + y
    for a, b_, x, y in (("A1", "B12", -2.8, -3.71), ("A12", "B1", 2.8, -3.71), ("B11", None, -2.4, -3.01), ("B8", None, -0.8, -3.01)):
        got = c.pad(j, b_ or a)
        if abs(got[0] - at(x, y)[0]) > 0.01 or abs(got[1] - at(x, y)[1]) > 0.01:
            sys.exit(f"receptacle {j}: pin {b_ or a} is not where the escape pattern expects it")
    c.track("GND", [c.pad(j, "A1"), c.pad(j, "B12")], 0.2)
    c.track("GND", [c.pad(j, "A12"), at(2.68, -4.5), at(2.68, -3.9)], 0.2)        # into B1's pad on the side away from the peg
    ax, ay = c.pad(j, "A3")
    c.track("GND", [(ax, ay), (ax, ay + 0.55), c.pad(j, "B12")], 0.2)
    for pad in ("A2", "A5", "A6", "A7", "A8", "A10", "A11"):                  # so that no neighbour's track closes a pad in
        x, y = c.pad(j, pad)
        c.track(c.fps[j].FindPadByNumber(pad).GetNetname(), [(x, y), (x, y - 1.3)], 0.2)
    c.track(f"MOSI_{p}", [at(-2.4, -3.01), at(-2.1, -3.35), at(-2.1, -4.6)], 0.2, B)
    c.track(f"MISO_{p}", [at(-1.6, -3.01), at(-1.9, -3.35), at(-1.9, -4.6)], 0.2, I2)
    c.track(f"SCK_{p}", [at(2.4, -3.01), at(2.1, -3.35), at(2.1, -4.6)], 0.2, B)
    c.track(f"CSO_{p}", [at(0.4, -3.71), at(0.4, -4.6)], 0.2, B)
    c.track(f"INTO_{p}", [at(-0.4, -3.71), at(-0.4, -4.6)], 0.2, B)
    c.track(f"LEDO_{p}", [at(-0.8, -3.01), at(-0.8, -2.1), at(-4.85, -2.1), at(-4.85, -5.6)], 0.2, B)
    c.track(f"CC2_{p}", [at(0.8, -3.01), at(0.8, -2.1), at(4.85, -2.1), at(4.85, -5.6)], 0.2, B)


def fanout(c):
    """A short stub straight out of every signal pad of the fine-pitch parts (SOT-363, VSSOP, WQFN), so that each pin
    keeps its way out when the autorouter fills the space round the part. NOT USED: with these stubs Freerouting does
    much worse (about 30 connections left open instead of 3 to 12)."""
    ends = [(t.GetNetname(), q.x, q.y) for t in c.b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T for q in (t.GetStart(), t.GetEnd())]
    for ref, f in sorted(c.fps.items()):
        if not any(k in str(f.GetFPID().GetLibItemName()) for k in ("SOT-363", "VSSOP", "WQFN")):
            continue
        fc = f.GetPosition()
        for p in f.Pads():
            net, bb = p.GetNetname(), p.GetBoundingBox()
            w, h = MM(bb.GetWidth()), MM(bb.GetHeight())
            if not net or net == "GND" or net.startswith("unconnected") or not p.GetNumber() or min(w, h) > 0.7:
                continue
            if any(n == net and bb.GetLeft() <= x <= bb.GetRight() and bb.GetTop() <= y <= bb.GetBottom() for n, x, y in ends):
                continue                                        # already has scripted copper
            x, y = MM(p.GetPosition().x), MM(p.GetPosition().y)
            if w >= h:
                end = (x + math.copysign(w / 2 + 0.5, x - MM(fc.x)), y)
            else:
                end = (x, y + math.copysign(h / 2 + 0.5, y - MM(fc.y)))
            c.track(net, [(x, y), end], min(0.2, w, h))


def decoupling(c):
    """PCB review: supply pins straight to the 100 n placed beside them (tools/pcb_hub.py)."""
    u = c.find("U", "LED_A", "LEDB_A")                           # 74AHCT125, LED data
    for pin, net in (("13", "+5V"), ("14", "+5V"), ("12", "GND")):
        c.track(net, [c.pad(u, pin), c.nearest(c.pad(u, pin), net)], 0.4)
    for f in list(c.fps.values()):                               # 74LVC125A, one per port
        if f.GetValue() == "74LVC125A":
            xy = c.pad(f.GetReference(), "14")
            c.track("+3V3", [xy, c.nearest(xy, "+3V3")], 0.4)


def hub_conn_copper(b):
    c = Cu(b)
    decoupling(c)
    entry = chain(c)
    stages(c, entry)
    host_port(c)
    sys_node(c)
    converter(c)
    rail_5v(c)
    return c.count                                # fanout(c) was tried here: Freerouting then leaves about 30 connections open


# ---- pod-power: the converters' pins (tools/pcb_pod.py; M3b session 3) -------------------------------------------
def pod_power_copper(b):
    """Power board of a cable-free module (4 layers). Locked before the autorouter, 0.25 mm, each under 3 mm long:
    TPS630701 (U2): VIN pins 12 / 13 straight up into the input capacitor's pad, VOUT pins 7 / 8 straight down into
    the first output capacitor's pad, FB (5) round the open pin 6 to the same pad, the L1 / L2 strips (11 / 9) out to
    the inductor's pads with the PGND strip (10) between them to a via between the inductor's pads.
    TPS629210 (U1, turned by 180 degrees): VIN (6) and GND (5) to the input capacitor standing beside them, SW (4)
    to the inductor. Everything else is the autorouter's (Power class 0.5 mm for the supply nets).
    Review 1 / 15 and the user's wider pack path (2026-11-14): see the comments below."""
    c = Cu(b)
    u2, u1 = c.find("U", "L5A"), c.find("U", "SW_3V3")
    cin = c.nearest(c.pad(u2, "13"), "VPACK", "10u")            # the 0603 at the pins (review 1)
    cout = c.nearest(c.pad(u2, "5"), "+5V_RAW", "10u")          # the 0603 output capacitor under pins 5 / 7 / 8
    bulk_in = c.nearest((cin[0] + 0.5, cin[1] - 1.9), "VPACK", "10u")
    bulk_out = c.nearest(c.pad(u2, "8"), "+5V_RAW", "22u")
    (x15, y15), (x14, y14), (x5, y5) = c.pad(u2, "15"), c.pad(u2, "14"), c.pad(u2, "5")
    if not (abs(cin[0] - 0.775 - x14) < 0.05 and 1.0 < y14 - cin[1] < 1.6 and bulk_in[1] < cin[1] - 1.5 and bulk_in[0] > x14 + 1.0):
        sys.exit("pod-power: the 5 V converter's 0603 input capacitor does not straddle pin 14, or the bulk one is not above it")
    for n in ("12", "13"):
        x, y = c.pad(u2, n)
        c.track("VPACK", [(x, y), (x, cin[1] + 0.2)], 0.25)
    c.track("VPACK", [(cin[0] + 0.2, cin[1]), (cin[0] + 0.2, bulk_in[1] + 0.4)], 0.8)
    gx = cin[0] - 1.55                                          # the 0603's GND pad: pin 15 straight into it, a via above it
    c.track("GND", [(x15, y15), (x15, cin[1] + 0.2)], 0.25)
    c.track("GND", [(gx, cin[1]), (gx, cin[1] - 0.92)], 0.4)
    c.via("GND", gx, cin[1] - 0.92, 0.6, 0.3)
    # EN (14) between the 0603's pads, over the via, west and down between the 0603 and the pull-down, to the pull-down's pad
    rp = c.nearest((x14, y14), "EN_5V_F", "100k", reach=6.0)
    ex, ey = gx - 0.7, cin[1] - 1.57
    if not (rp[0] < ex - 1.5 and abs(rp[1] - (cin[1] - 0.37)) < 0.1):
        sys.exit("pod-power: the 5 V enable's pull-down is not west of the 0603 input capacitor")
    c.track("EN_5V_F", [(x14, y14), (x14, ey), (ex, ey), (ex, rp[1] + 0.95), (rp[0], rp[1] + 0.95), rp], 0.15)
    if not (0.4 < cout[1] - y5 - 0.3 < 1.2 and abs(cout[0] - x5) < 0.3 and bulk_out[0] > cout[0] + 1.2):
        sys.exit("pod-power: the 5 V converter's 0603 output capacitor is not under pin 5")
    by = cout[1] - 0.13
    c.track("+5V_RAW", [(x5, y5), (x5, by)], 0.2)
    for n in ("7", "8"):
        x, y = c.pad(u2, n)
        c.track("+5V_RAW", [(x, y), (x, by)], 0.25)
    c.track("+5V_RAW", [(cout[0], by), (bulk_out[0], by), (bulk_out[0], bulk_out[1] - 0.3)], 0.6)
    ox = cout[0] - 1.55
    c.track("GND", [(ox, cout[1]), (ox, cout[1] + 1.02)], 0.4)
    c.via("GND", ox, cout[1] + 1.02, 0.6, 0.3)
    ind = c.find("L", "L5A")
    (ax, ay), (bx, by) = c.pad(ind, "1"), c.pad(ind, "2")
    (x11, y11), (x9, y9), (x10, y10) = c.pad(u2, "11"), c.pad(u2, "9"), c.pad(u2, "10")
    if not (ay < y11 < y10 < y9 < by and ax > x11 + 3):
        sys.exit("pod-power: the 5 V inductor's pads are not beside the strips they belong to")
    # review: inductor 1.15 mm from the strips' ends; 0.25 mm only while the three run side by side, then 0.6 mm;
    # PGND to two vias between the inductor's pads, two more vias at each bulk capacitor's GND pad (plane: inner 1)
    c.track("L5A", [(x11, y11), (ax - 2.7, y11), (ax - 2.0, ay + 0.2)], 0.25)
    c.track("L5A", [(ax - 2.0, ay + 0.2), (ax - 1.0, ay + 0.2)], 0.6)
    c.track("L5B", [(x9, y9), (bx - 2.7, y9), (bx - 2.0, by - 0.2)], 0.25)
    c.track("L5B", [(bx - 2.0, by - 0.2), (bx - 1.0, by - 0.2)], 0.6)
    c.track("GND", [(x10, y10), (ax - 1.9, y10)], 0.25)
    c.track("GND", [(ax - 1.1, y10), (ax + 0.1, y10)], 0.5)
    for dx in (-1.1, 0.1):
        c.via("GND", ax + dx, y10, 0.6, 0.3)
    for cap, out in ((bulk_in, 1.25), (bulk_out, 0.72)):         # 0.72: the LED rail cap's IN pad stands 1.4 mm east of the pad
        gx, gy = cap[0] + 2.95, cap[1]
        c.track("GND", [(gx, gy - 0.5), (gx + out, gy - 0.5)], 0.5)
        c.track("GND", [(gx, gy + 0.5), (gx + out, gy + 0.5)], 0.5)
        for dy in (-0.5, 0.5):
            c.via("GND", gx + out, gy + dy, 0.6, 0.3)
    # review 15: 100 nF at the TPS2553's IN pin (pin 1), GND end to a via
    u3 = c.find("U", "ILIM")
    ix, iy = c.pad(u3, "1")
    ci = c.nearest((ix, iy), "+5V_RAW", "100n")
    if not (ci[0] > ix + 1.0 and 1.0 < iy - ci[1] < 2.2):
        sys.exit("pod-power: the LED rail cap's 100 nF is not above its IN pin")
    c.track("+5V_RAW", [ci, (ix + 0.5, iy - 0.75), (ix, iy)], 0.4)
    c.track("GND", [(ci[0], ci[1] - 1.55), (ci[0], ci[1] - 2.5)], 0.4)
    c.via("GND", ci[0], ci[1] - 2.5, 0.6, 0.3)
    j1, f1 = c.find("J", "BAT+"), c.find("F", "BAT+")
    (px, py), (qx, qy) = c.pad(j1, "1"), c.pad(f1, "1")
    if not (qx < px and qy > py + 8):
        sys.exit("pod-power: the fuse is not in front of the pack plug")
    c.track("BAT+", [(px, py), (px + 2.15, py), (px + 2.15, qy - 3.9), (px + 0.65, qy - 2.6), (qx + 0.6, qy - 2.6), (qx, qy - 1.3)], 1.0)   # review: the pack current on top, 1 mm
    # user, 2026-11-14: the pack path stays wide behind the fuse too: fuse to the FET's drain 0.8 mm, and VPACK 1 mm on
    # top from the FET's source up to the 47 uF can and east, behind the enable resistors, into the 5 V converter's bulk capacitor
    q1 = c.find("Q", "GATE")
    (dx_, dy_), (sx_, sy_) = c.pad(q1, "3"), c.pad(q1, "2")
    c.track("VFUSE", [c.pad(f1, "2"), (dx_ - 0.25, dy_)], 0.8)
    can = c.nearest((sx_, sy_ - 8), "VPACK", "47u")
    tx, ty = sx_ - 0.24, bulk_in[1] - 0.4
    if not (abs(can[0] - tx) < 1.5 and can[1] < ty - 3 and ty < rp[1] - 1.4):
        sys.exit("pod-power: the VPACK trunk has no lane between the 47 uF can and the enable resistors")
    c.track("VPACK", [(tx, sy_), (tx, can[1])], 1.0)
    c.track("VPACK", [(tx, ty), (bulk_in[0] + 0.1, ty)], 1.0)
    (vx, vy), (gx, gy), (sx, sy) = c.pad(u1, "6"), c.pad(u1, "5"), c.pad(u1, "4")
    cv = c.nearest((vx, vy), "VPACK", "10u")
    cg = c.nearest((gx, gy), "GND", "10u")
    if not (cv[0] < vx - 1 and cv[1] > vy and cg[1] < gy):
        sys.exit("pod-power: the 3.3 V converter's input capacitor does not stand beside pins 5 / 6")
    c.track("VPACK", [(vx, vy), (vx - 0.66, vy), (cv[0] + 0.7, cv[1] - 0.5)], 0.25)
    c.track("GND", [(gx, gy), (gx - 0.66, gy), (cg[0] + 0.7, cg[1] + 0.5)], 0.25)
    l1 = c.find("L", "SW_3V3")
    lx, ly = c.pad(l1, "1")
    if not (lx > sx + 1.5 and abs(ly - sy) < 1.5):
        sys.exit("pod-power: the 3.3 V inductor is not beside the SW pin")
    c.track("SW_3V3", [(sx, sy), (lx - 0.2, sy)], 0.25)
    # VOS (pin 3), user, 2026-11-24 (options UI; not chosen: leave the autorouter's 8.5 mm between the inductor's lands):
    # no via fits at the pin (0.73 mm between the chip's pads and the SW land), so 0.2 mm south past the SW land, a via
    # under the inductor's edge, on B (GND plane between) to a second via at the output capacitor's pad: the sense
    # point is the capacitor, nothing of it lies between the lands. TP2's feed may join it (no current).
    (ox, oy), (cx, cy) = c.pad(u1, "3"), c.nearest(c.pad(u1, "3"), "+3V3", "22u", reach=6.0)
    if not (abs(cx - (lx + 0.925)) < 0.3 and 2.0 < oy - cy < 3.5 and abs(lx - 1.81 - ox) < 0.1):
        sys.exit("pod-power: the 3.3 V output capacitor is not above the gap between the inductor's lands")
    v1, v2 = (lx - 0.25, ly + 2.0), (cx, cy + 1.45)
    c.track("+3V3", [(ox, oy), (ox + 0.7, oy), (ox + 0.7, v1[1] - 0.3), (ox + 1.0, v1[1]), v1], 0.2)
    c.track("+3V3", [v1, (v1[0], v2[1] + (v2[0] - v1[0])), v2], 0.2, B)
    c.track("+3V3", [v2, (cx, cy + 0.5)], 0.3)
    for v in (v1, v2):
        c.via("+3V3", *v, 0.6, 0.3)
    # the inductor's output into the capacitor's pad from the east, scripted too: left to the autorouter, it joined the
    # inductor to the sense via and sent the load current through the 0.2 mm sense line (first try, 2026-11-24)
    l2x, l2y = c.pad(l1, "2")
    c.track("+3V3", [(l2x, l2y), (l2x, cy + (l2x - cx - 0.9)), (cx + 0.9, cy), (cx, cy)], 0.6)
    return c.count


def pod_copper(b):
    """Radio pod (4 layers): nothing is scripted; the module's own rule area keeps the antenna end free and
    tools/pcb_pod.py --check proves it on the routed board.
    +5V (user, 2026-11-24, options UI; not chosen: 0.5 oz as routed at 0.4 mm, 1 oz inner copper): the LED rail from the
    lead's pin 1 to the bay socket is a 0.8 mm trunk on inner 2 (0.5 oz: about 36 mOhm, 20 mV at the 565 mA cap; the
    autorouter's 0.4 mm line was 76 mOhm), a 0.8 mm via beside the lead's pad, the two socket pins joined on top."""
    c = Cu(b)
    j2, j1 = c.find("J", "+5V", "EN_5V"), c.find("J", "+5V", "LED_DIN")
    (jx, jy), (bx, by), (ax, ay) = c.pad(j2, "1"), c.pad(j1, "2"), c.pad(j1, "1")
    xt = jx - 2.45
    if not (by > jy + 20 and 0 < bx - xt < 4 and abs(ax - bx) < 0.01):
        sys.exit("pod: the bay socket is not in front of the lead's connector")
    c.track("+5V", [(jx, jy), (jx + 1.5, jy)], 0.5)
    c.via("+5V", jx + 1.5, jy)
    c.track("+5V", [(jx + 1.5, jy), (xt, jy + jx + 1.5 - xt), (xt, by - (bx - xt)), (bx, by)], 0.8, I2)
    c.track("+5V", [(bx, by), (ax, ay)], 0.8)
    return c.count


# ---- chain-cap: sixteen straight lines ---------------------------------------------------------------------------
def cap_copper(b):
    """Riser pin n to spring pin n, 9 mm apart. Every line has to pass one row of foreign pins: the riser's far row
    passes the riser's near row on F, the riser's near row passes the strip's near row on B, each through the 0.84 mm
    gap between two pads as a 0.4 mm neck 2.5 mm long (about 3 mOhm) between two 0.75 mm diagonals (pin 1's pad is square), 1.2 mm wide on the straight."""
    c = Cu(b)
    riser = next(r for r, f in c.fps.items() if "RISER" in f.GetValue())
    strip = next(r for r, f in c.fps.items() if "SPRING" in f.GetValue())
    far = max(c.pad(riser, str(n))[1] for n in range(1, 17))
    for n in range(1, 17):
        (x, yr), (xs, ys) = c.pad(riser, str(n)), c.pad(strip, str(n))
        if abs(x - xs) > 0.01 or yr - ys < 8:
            sys.exit(f"cap board: pin {n} of the strip is not straight behind the riser pin")
        net = f"LINE{n}"
        if abs(yr - far) < 0.01:
            y0, layer = yr, F
        else:
            y0, layer = ys + 5.08, B
            c.track(net, [(x, yr), (x, y0)], 1.2, layer)
        c.track(net, [(x, y0), (x + 1.27, y0 - 1.27)], 0.75, layer)
        c.track(net, [(x + 1.27, y0 - 1.27), (x + 1.27, y0 - 3.81)], 0.4, layer)
        c.track(net, [(x + 1.27, y0 - 3.81), (x, y0 - 5.08)], 0.75, layer)
        c.track(net, [(x, y0 - 5.08), (x, ys)], 1.2, layer)
    return c.count


# ---- hub-core (2 layers): every track by script since 2026-12-17, no autorouter --------------------------------------------
# Hub coordinates (x, y). Signals 0.25 mm on a 0.3175 mm grid that starts at stack pin 1 (tracks two steps apart, 0.2 mm gap
# at the least), F mostly along x, B mostly along y; the Pico's pins stand midway between the stack's columns, so a track
# reaches the stack straight through the gap between two Pico pins. The lists hold for the placement in CORE_AT only.
CORE_TRACKS = {
    "BOOTSEL": [(F, [(-14.955, 17.505), (-15.16, 17.5)]),
        (F, [(-14.955, 17.505), (-14.955, 12.742), (-14.32, 12.107), (-14.32, 10.52), (-13.367, 9.568), (-11.463, 9.568), (-11.145, 9.25), (28.225, 9.25)]),
        (B, [(28.225, 9.25), (28.225, -24.405), (29.177, -25.358)]),
        (B, [(29.177, -25.358), (29.25, -25.5)])],
    "CC1_SENSE": [(F, [(18.7, 42.27), (17.43, 41), (17.43, 38.142), (16.477, 38.142), (13.938, 35.602), (-3.208, 35.602)]),
        (B, [(-5.43, 28.935), (-5.43, 28.89)]),
        (B, [(-3.208, 35.602), (-3.208, 31.475), (-3.525, 31.157), (-3.842, 31.157), (-5.112, 29.887), (-5.112, 29.253), (-5.43, 28.935)])],
    "CC2_SENSE": [(F, [(-7.97, 28.617), (-7.97, 28.89)]),
        (F, [(12.35, 27.03), (-5.43, 27.03), (-6.383, 27.983), (-7.335, 27.983), (-7.97, 28.617)]),
        (B, [(18.7, 39.73), (18.7, 28.3), (17.747, 27.348), (12.668, 27.348), (12.35, 27.03)])],
    "CS_A": [(F, [(-13.05, 11.155), (-13.05, 11.11)]),
        (F, [(-11.78, 14.012), (-13.05, 12.742), (-13.05, 11.155)]),
        (B, [(-6.7, 42.27), (-7.652, 41.318), (-7.652, 40.682), (-7.97, 40.365), (-7.97, 31.793), (-9.24, 31.793), (-11.78, 29.253), (-11.78, 14.012)])],
    "CS_B": [(F, [(-6.7, 39.73), (-5.43, 38.46), (-4.795, 38.46), (-4.795, 37.825), (-4.478, 37.508), (-3.842, 37.508)]),
        (B, [(-3.842, 37.508), (-3.842, 33.697), (-5.747, 31.793), (-6.065, 31.475), (-6.065, 29.887), (-6.7, 29.253), (-6.7, 9.885), (3.777, 9.885), (4.73, 10.838)]),
        (B, [(4.73, 10.838), (4.73, 11.11)])],
    "CS_C": [(F, [(-4.16, 42.27), (-3.208, 41.318), (-2.572, 41.318), (-2.255, 41), (-0.35, 41), (-0.35, 38.778)]),
        (F, [(0.92, 12.742), (18.7, 12.742), (19.97, 11.473), (19.97, 11.155)]),
        (F, [(19.97, 11.155), (19.97, 11.11)]),
        (B, [(-0.35, 38.778), (-0.033, 38.46), (-0.033, 37.825), (0.285, 37.508), (0.285, 34.968), (0.92, 34.333), (0.92, 12.742)])],
    "DET_A": [(B, [(-18.13, 11.155), (-18.13, 11.11)]),
        (B, [(13.62, 42.27), (13.303, 42.27), (12.35, 43.222), (12.033, 43.54), (-10.51, 43.54), (-10.51, 33.38), (-11.463, 32.428), (-14.32, 32.428), (-16.86, 29.887), (-16.86, 12.425), (-18.13, 11.155)])],
    "DET_B": [(F, [(-2.89, 11.155), (-2.89, 11.11)]),
        (F, [(10.445, 13.377), (-0.985, 13.377), (-2.89, 11.473), (-2.89, 11.155)]),
        (B, [(13.62, 39.73), (12.35, 38.46), (12.35, 30.205), (12.033, 30.205), (11.398, 29.57), (11.08, 29.253), (11.08, 27.665), (10.445, 27.03), (10.445, 13.377)])],
    "DET_C": [(B, [(12.35, 11.155), (12.35, 11.11)]),
        (B, [(16.16, 42.27), (16.477, 42.27), (17.43, 41.318), (17.747, 41), (19.97, 41), (19.97, 32.11), (21.875, 30.205), (22.192, 29.887), (22.192, 12.425), (13.62, 12.425), (12.35, 11.155)])],
    "EN_A": [(F, [(-20.67, 11.155), (-20.67, 11.11)]),
        (F, [(8.54, 42.27), (7.27, 43.54), (-13.05, 43.54), (-13.05, 31.475), (-14.32, 30.205), (-14.32, 28.3), (-14.637, 27.983), (-14.637, 21.315), (-17.177, 18.775), (-18.13, 18.775), (-20.67, 16.235), (-20.67, 11.155)])],
    "EN_B": [(F, [(8.54, 39.73), (6, 37.19), (-2.255, 37.19)]),
        (B, [(-5.43, 11.155), (-5.43, 11.11)]),
        (B, [(-2.255, 37.19), (-2.255, 31.475), (-3.525, 30.205), (-3.842, 29.887), (-3.842, 29.57), (-4.16, 29.253), (-4.16, 12.742), (-5.43, 11.473), (-5.43, 11.155)])],
    "EN_C": [(B, [(9.81, 11.155), (9.81, 11.11)]),
        (B, [(11.08, 42.27), (9.81, 41), (9.81, 38.778), (9.492, 38.46), (9.492, 34.015), (8.223, 32.745), (8.223, 29.57), (8.54, 29.253), (8.54, 27.983), (8.857, 27.665), (8.857, 11.155), (9.81, 11.155)])],
    "GND": [(F, [(-32.417, -25.675), (-31.148, -26.945), (6.635, -26.945), (6.635, -25.675)]),
        (F, [(-30.195, 0.995), (-31.148, 0.043), (-32.735, 0.043), (-32.735, -1.228)]),
        (F, [(-23.21, 28.935), (-23.21, 28.89)]),
        (F, [(-21.94, 39.73), (-21.94, 34.968), (-23.21, 33.697), (-23.21, 28.935)]),
        (F, [(-21.94, 39.73), (-21.94, 41.635), (-20.035, 43.54), (-16.225, 43.54), (-15.59, 42.905), (-15.59, 39.73), (-16.86, 39.73)]),
        (F, [(-15.59, 39.73), (-14.32, 39.73)]),
        (F, [(-11.78, 33.062), (-11.78, 30.205), (-10.51, 28.935)]),
        (F, [(-11.78, 39.73), (-11.78, 39.095), (-9.24, 36.555), (-8.605, 35.92), (-8.605, 35.285), (-4.478, 35.285)]),
        (F, [(-10.51, 10.838), (-9.557, 9.885), (2.19, 9.885), (2.19, 10.838)]),
        (F, [(-10.51, 28.617), (-10.51, 11.155)]),
        (F, [(-10.51, 28.617), (-10.51, 28.89)]),
        (F, [(-4.16, 39.73), (-4.16, 39.413), (-2.89, 38.142), (4.095, 38.142), (5.365, 39.413), (5.683, 39.73), (6, 39.73)]),
        (F, [(-0.667, 38.142), (-0.667, 37.825)]),
        (F, [(0.285, 30.205), (0.92, 30.205), (2.19, 28.935)]),
        (F, [(2.19, 9.885), (13.938, 9.885), (14.89, 10.838)]),
        (F, [(2.19, 10.838), (2.19, 11.11)]),
        (F, [(2.19, 28.935), (2.19, 28.89)]),
        (F, [(6, 39.73), (7.27, 41), (14.572, 41), (14.89, 40.682), (16.16, 40.682), (16.16, 39.73)]),
        (F, [(6.635, -26.945), (25.367, -26.945), (26.637, -25.675)]),
        (F, [(6.635, -25.675), (6.75, -25.5)]),
        (F, [(14.572, 41), (14.89, 41.318), (14.89, 43.54), (19.97, 43.54), (19.97, 41), (21.24, 39.73)]),
        (F, [(14.89, 10.838), (14.89, 11.11)]),
        (F, [(19.97, 43.54), (26.955, 43.54), (27.59, 42.905), (27.59, 41.635), (28.225, 41), (29.495, 41), (30.13, 40.365), (30.13, 39.095), (30.765, 38.46), (35.21, 38.46), (36.48, 39.73)]),
        (F, [(26.637, -25.675), (26.75, -25.5)]),
        (B, [(-40.355, 0.995), (-40.35, 1.27)]),
        (B, [(-32.735, -1.545), (-33.053, -1.545), (-34.005, -2.498), (-40.99, -2.498), (-41.625, -1.863), (-41.625, -0.275), (-40.355, 0.995)]),
        (B, [(-32.735, -1.545), (-32.735, -25.04), (-32.417, -25.358)]),
        (B, [(-32.735, -1.545), (-32.73, -1.27)]),
        (B, [(-32.417, -25.358), (-32.5, -25.5)]),
        (B, [(-30.83, 39.73), (-30.92, 39.73)]),
        (B, [(-30.195, 1.312), (-30.19, 1.27)]),
        (B, [(-23.21, 9.885), (-23.21, 5.44), (-25.75, 2.9), (-28.925, 2.9), (-30.195, 1.63), (-30.195, 1.312)]),
        (B, [(-23.21, 10.838), (-23.21, 11.11)]),
        (B, [(-21.94, 39.73), (-23.21, 38.46), (-30.83, 38.46), (-30.83, 39.73)]),
        (B, [(-14.32, 39.73), (-11.78, 39.73)]),
        (B, [(-11.78, 39.73), (-11.78, 33.062)]),
        (B, [(-10.51, 10.838), (-11.145, 10.838), (-11.78, 10.203), (-12.098, 9.885), (-23.21, 9.885), (-23.21, 10.838)]),
        (B, [(-10.51, 10.838), (-10.51, 11.11)]),
        (B, [(-4.478, 35.285), (-4.478, 39.413), (-4.16, 39.73)]),
        (B, [(-0.667, 37.825), (-0.667, 31.157), (0.285, 30.205)]),
        (B, [(14.89, 28.935), (14.89, 28.89)]),
        (B, [(16.16, 39.73), (16.16, 35.602), (15.525, 34.968), (15.525, 29.57), (14.89, 28.935)])],
    "GP22": [(F, [(-0.35, 28.617), (-0.35, 28.89)]),
        (F, [(23.78, 42.27), (25.05, 41), (25.05, 27.665), (0.603, 27.665), (-0.35, 28.617)])],
    "INT_A": [(B, [(-15.59, 11.155), (-15.59, 11.11)]),
        (B, [(-1.62, 42.27), (-1.938, 42.27), (-2.89, 41.318), (-3.208, 41), (-5.43, 41), (-5.43, 36.237), (-7.335, 34.333), (-7.335, 31.475), (-8.605, 30.205), (-9.24, 29.57), (-9.24, 12.742), (-14.32, 12.742), (-15.59, 11.473), (-15.59, 11.155)])],
    "INT_B": [(B, [(-1.62, 39.73), (-1.62, 35.285), (-1.302, 34.968), (-1.302, 29.887), (-1.62, 29.57), (-1.62, 28.3), (-0.667, 27.348), (-0.35, 27.03), (-0.35, 11.155)]),
        (B, [(-0.35, 11.155), (-0.35, 11.11)])],
    "INT_C": [(B, [(0.92, 42.27), (1.873, 41.318), (1.873, 40.682), (2.19, 40.365), (2.19, 38.778), (2.507, 38.46), (2.507, 36.237), (3.143, 35.602), (3.143, 29.57), (3.46, 29.253), (3.46, 27.983), (3.777, 27.665), (3.777, 12.425), (5.048, 12.425), (6, 11.473), (6, 10.52), (6.635, 9.885), (16.16, 9.885), (17.113, 10.838), (17.43, 10.838)]),
        (B, [(17.43, 10.838), (17.43, 11.11)])],
    "LED_A": [(F, [(-7.97, 11.155), (-7.97, 11.11)]),
        (F, [(7.588, 32.428), (-6.7, 32.428), (-9.24, 29.887), (-9.24, 12.425), (-7.97, 11.155)]),
        (B, [(3.46, 42.27), (4.73, 41), (4.73, 35.92), (5.048, 35.92), (7.588, 33.38), (7.588, 32.428)])],
    "LED_B": [(B, [(3.46, 39.73), (3.46, 37.825), (3.777, 37.508), (3.777, 31.793), (5.048, 30.523), (5.365, 30.205), (5.365, 29.887), (6, 29.253), (6, 27.983), (6.317, 27.665), (6.317, 14.012), (6.952, 13.377), (6.952, 11.155), (7.27, 11.155)]),
        (B, [(7.27, 11.155), (7.27, 11.11)])],
    "LED_C": [(F, [(8.857, 36.237), (13.303, 36.237)]),
        (F, [(13.938, 30.205), (16.16, 30.205), (17.43, 28.935)]),
        (F, [(17.43, 28.935), (17.43, 28.89)]),
        (B, [(6, 42.27), (7.27, 41), (7.27, 36.555), (8.54, 36.555), (8.857, 36.237)]),
        (B, [(13.303, 36.237), (13.303, 34.968), (13.938, 34.333), (13.938, 30.205)])],
    "MISO": [(F, [(-9.24, 33.062), (19.335, 33.062)]),
        (B, [(-9.24, 39.73), (-9.24, 33.062)]),
        (B, [(19.335, 33.062), (19.335, 29.57), (19.97, 28.935)]),
        (B, [(19.97, 28.935), (19.97, 28.89)])],
    "MOSI": [(F, [(-9.24, 42.27), (-9.24, 41.953), (-8.287, 41), (-7.97, 40.682), (-7.97, 35.92), (-4.16, 35.92), (-3.842, 35.602), (-3.842, 35.285), (-3.525, 34.968), (11.715, 34.968)]),
        (B, [(9.81, 28.935), (9.81, 28.89)]),
        (B, [(11.715, 34.968), (11.715, 32.11), (10.762, 31.157), (10.762, 30.523), (10.445, 30.205), (10.445, 29.57), (9.81, 28.935)])],
    "PORT_FLT": [(F, [(2.19, 31.793), (6.952, 31.793)]),
        (B, [(0.92, 39.73), (0.92, 36.237), (1.555, 35.602), (1.555, 33.062), (2.19, 32.428), (2.19, 31.793)]),
        (B, [(6.952, 31.793), (6.952, 29.253), (7.27, 28.935)]),
        (B, [(7.27, 28.935), (7.27, 28.89)])],
    "PWR_SW_A": [(B, [(-27.337, -25.358), (-27.5, -25.5)]),
        (B, [(26.32, 42.27), (26.003, 42.27), (25.05, 41.318), (24.733, 41), (22.51, 41), (22.51, 31.157), (22.828, 30.84), (22.828, -18.69), (20.288, -21.23), (-24.797, -21.23), (-27.337, -23.77), (-27.337, -25.358)])],
    "PWR_SW_B": [(B, [(-29.878, -25.675), (-30, -25.5)]),
        (B, [(26.32, 39.73), (26.32, -21.547), (23.78, -24.087), (13.938, -24.087), (11.398, -26.628), (11.08, -26.945), (-29.878, -26.945), (-29.878, -25.675)])],
    "RUN": [(F, [(-2.89, 28.935), (-2.89, 28.89)]),
        (F, [(23.78, 39.73), (23.78, 39.095), (23.145, 38.46), (23.145, 34.015), (20.605, 31.475), (7.905, 31.475), (7.588, 31.157), (0.285, 31.157), (-0.985, 29.887), (-1.938, 29.887), (-2.89, 28.935)]),
        (B, [(9.175, -25.358), (9.25, -25.5)]),
        (B, [(23.78, 39.73), (23.78, -20.595), (21.24, -23.135), (11.08, -23.135), (9.175, -25.04), (9.175, -25.358)])],
    "SCK": [(F, [(-11.78, 42.27), (-11.78, 41.953), (-10.828, 41), (-10.51, 40.682), (-10.51, 38.778), (-10.193, 38.46), (-9.557, 38.46), (-8.922, 37.825), (-8.605, 37.825)]),
        (F, [(-8.605, 33.697), (12.985, 33.697)]),
        (B, [(-8.605, 37.825), (-8.605, 33.697)]),
        (B, [(12.35, 28.935), (12.35, 28.89)]),
        (B, [(12.985, 33.697), (12.985, 29.57), (12.35, 28.935)])],
    "SCL": [(F, [(-37.498, 4.487), (-37.498, 3.535), (-36.545, 2.583), (-36.545, 0.677), (-36.862, 0.36), (-36.862, -1.228), (-37.815, -1.228)]),
        (F, [(-36.862, -1.228), (-36.862, -1.545), (-35.91, -2.498), (-27.02, -2.498), (-25.75, -1.228), (-25.75, 10.838)]),
        (F, [(-25.75, 8.615), (28.543, 8.615), (28.86, 8.932), (28.86, 39.73)]),
        (F, [(-25.75, 10.838), (-25.75, 11.11)]),
        (B, [(-38.767, 42.27), (-38.54, 42.27)]),
        (B, [(-37.815, -1.228), (-39.085, 0.043), (-39.085, 20.997), (-41.943, 20.997), (-42.26, 21.315), (-42.895, 21.315), (-43.212, 21.633), (-43.212, 42.27), (-41.943, 43.54), (-40.038, 43.54), (-38.767, 42.27)]),
        (B, [(-37.815, -1.228), (-37.81, -1.27)])],
    "SDA": [(F, [(-38.45, 39.73), (-38.54, 39.73)]),
        (F, [(-37.815, 1.312), (-37.81, 1.27)]),
        (F, [(-37.498, 6.71), (-38.45, 5.758), (-38.45, 1.312), (-37.815, 1.312)]),
        (F, [(-37.498, 6.71), (-37.5, 6.9)]),
        (F, [(-28.608, 7.98), (-36.545, 7.98), (-37.498, 7.027)]),
        (F, [(-27.655, 41.318), (-29.878, 41.318), (-30.195, 41), (-37.18, 41), (-38.45, 39.73)]),
        (F, [(-22.575, 43.54), (-22.892, 43.222), (-23.21, 43.222), (-23.21, 35.602), (-24.48, 34.333), (-24.48, 21.95), (-27.02, 19.41), (-27.02, 12.425), (-28.29, 11.155)]),
        (F, [(28.86, 42.27), (28.86, 43.222), (27.907, 44.175), (-22.258, 44.175), (-22.575, 43.858), (-22.575, 43.54)]),
        (B, [(-28.29, 10.838), (-28.29, 8.297), (-28.608, 7.98)]),
        (B, [(-28.29, 10.838), (-28.29, 11.11)]),
        (B, [(-22.575, 43.54), (-25.75, 43.54), (-27.655, 41.635), (-27.655, 41.318)])],
    "SP1": [(F, [(-35.91, 39.73), (-36, 39.73)]),
        (F, [(31.4, 42.27), (28.86, 44.81), (-25.433, 44.81), (-25.433, 43.858), (-25.75, 43.54), (-25.75, 42.27), (-28.29, 39.73), (-29.56, 38.46), (-35.91, 38.46), (-35.91, 39.73)]),
        (B, [(-36.227, 39.73), (-37.18, 40.682), (-37.18, 41), (-42.26, 41), (-42.578, 40.682), (-42.578, 21.95), (-39.085, 21.95), (-36.545, 19.41), (-36.545, 0.677), (-36.227, 0.36), (-36.227, -0.275), (-35.275, -1.228)]),
        (B, [(-35.275, -1.228), (-35.27, -1.27)])],
    "SP2": [(F, [(-40.355, -1.228), (-40.35, -1.27)]),
        (F, [(-35.91, 42.27), (-36, 42.27)]),
        (F, [(-34.958, 44.175), (-42.578, 44.175), (-43.847, 42.905), (-43.847, 23.855), (-41.307, 21.315), (-40.99, 21.315), (-39.72, 20.045), (-39.72, 4.487), (-41.625, 2.583), (-41.625, 0.043), (-40.355, -1.228)]),
        (F, [(31.4, 39.73), (32.67, 41), (32.67, 46.08), (-33.053, 46.08), (-34.958, 44.175), (-34.958, 43.222), (-35.91, 42.27)])],
    "SP3": [(B, [(-35.275, 1.312), (-35.27, 1.27)]),
        (B, [(-33.37, 39.73), (-33.46, 39.73)]),
        (B, [(-18.13, 44.175), (-18.13, 37.825), (-19.082, 36.873), (-32.735, 36.873), (-35.275, 34.333), (-35.275, 1.312)]),
        (B, [(33.94, 42.27), (32.67, 43.54), (12.985, 43.54), (12.35, 44.175), (-29.56, 44.175), (-29.56, 41.953), (-30.512, 41), (-32.1, 41), (-33.37, 39.73)])],
    "SP4": [(B, [(-33.37, 42.27), (-33.46, 42.27)]),
        (B, [(33.94, 39.73), (35.21, 41), (35.21, 44.81), (-30.83, 44.81), (-33.37, 42.27)])],
    "USB_DN": [(B, [(-28.29, 20.997), (-28.46, 21)]),
        (B, [(-28.29, 20.997), (-28.29, 25.125), (-25.75, 27.665), (-20.035, 27.665), (-19.4, 28.3), (-19.4, 33.697), (-16.86, 36.237), (-15.59, 37.508), (-15.59, 42.27), (-14.32, 42.27)])],
    "USB_DP": [(F, [(-22.258, 27.03), (-18.13, 27.03), (-17.177, 27.983), (-16.86, 28.3), (-16.86, 38.46), (-17.495, 38.46), (-18.13, 39.095), (-18.13, 41), (-16.86, 42.27)]),
        (B, [(-28.29, 19.093), (-28.46, 19)]),
        (B, [(-28.29, 19.093), (-24.797, 19.093), (-22.258, 21.633), (-22.258, 27.03)])],
    "USB_PRESENT": [(F, [(4.73, 28.935), (4.73, 28.89)]),
        (F, [(9.81, 30.205), (6.317, 30.205), (5.048, 28.935), (4.73, 28.935)]),
        (B, [(11.08, 39.73), (11.08, 34.015), (10.127, 33.062), (10.127, 31.157), (9.81, 30.84), (9.81, 30.205)])],
    "VBAT_SENSE": [(F, [(-13.05, 28.935), (-13.05, 28.89)]),
        (F, [(21.24, 42.27), (22.51, 41), (22.51, 38.778), (22.192, 38.46), (22.192, 34.65), (12.668, 34.65), (12.35, 34.333), (-9.24, 34.333), (-9.557, 34.015), (-11.78, 34.015), (-12.415, 33.38), (-12.415, 29.57), (-13.05, 28.935)])],
}
CORE_VIAS = {
    "BOOTSEL": [(28.225, 9.25)],
    "CC1_SENSE": [(-3.208, 35.602)],
    "CC2_SENSE": [(12.35, 27.03)],
    "CS_A": [(-11.78, 14.012)],
    "CS_B": [(-3.842, 37.508)],
    "CS_C": [(-0.35, 38.778), (0.92, 12.742)],
    "DET_B": [(10.445, 13.377)],
    "EN_B": [(-2.255, 37.19)],
    "GND": [(-11.78, 33.062), (-4.478, 35.285), (-0.667, 37.825), (0.285, 30.205)],
    "LED_A": [(7.588, 32.428)],
    "LED_C": [(8.857, 36.237), (13.303, 36.237), (13.938, 30.205)],
    "MISO": [(-9.24, 33.062), (19.335, 33.062)],
    "MOSI": [(11.715, 34.968)],
    "PORT_FLT": [(2.19, 31.793), (6.952, 31.793)],
    "SCK": [(-8.605, 33.697), (-8.605, 37.825), (12.985, 33.697)],
    "SDA": [(-28.608, 7.98), (-27.655, 41.318), (-22.575, 43.54)],
    "USB_DP": [(-22.258, 27.03)],
    "USB_PRESENT": [(9.81, 30.205)],
}
CORE_POWER = [                  # net, width, layer, points
    ("+5V", 0.8, F, [(-24.48, 42.27), (-24.48, 39.73), (-25.75, 38.4), (-25.75, 36.05)]),
    ("+5V", 0.8, F, [(-25.75, 36.05), (-29.05, 36.05), (-29.05, 37.6), (-35.5, 37.6), (-35.5, 8.9), (-27.65, 8.9), (-27.65, 1.27), (-27.65, -1.27)]),
    ("+5V", 0.6, F, [(-35.5, 37.6), (-43, 37.6), (-43, 42.27), (-41.08, 42.27)]),
    ("VSYS", 0.8, F, [(-25.75, 32.75), (-25.75, 28.89)]),
    ("VSYS", 0.8, F, [(-29.05, 32.75), (-25.75, 32.75)]),
    ("+3V3", 0.8, F, [(-18.13, 28.89), (-18.13, 36), (-19.4, 37.3), (-19.4, 42.27)]),
    ("+3V3", 0.5, F, [(-18.13, 32.75), (-22, 32.75)]),
    ("+3V3", 0.8, B, [(-18.13, 28.89), (-18.13, 13.6), (-32.73, 13.6), (-32.73, 1.27)]),
    ("+3V3", 0.5, F, [(-32.73, 1.27), (-32.73, 5), (-31.55, 5)]),
    ("+3V3", 0.4, F, [(-32.73, 4.5), (-35.5, 4.5)]),
    ("+3V3", 0.4, F, [(-34.3, 4.5), (-34.3, 6.9), (-35.5, 6.9)]),
    ("+3V3", 0.5, B, [(-19.4, 39.73), (-19.4, 37.6), (-41.08, 37.6), (-41.08, 39.73)]),
]
CORE_GND_VIAS = [               # ties the two pours; the ones between the tracks bring back pour that KiCad drops where no GND pad stands
    (-45, -16.5), (-44.75, 36), (-44, -27), (-44, -9), (-44, 0), (-44, 9), (-44, 45), (-39, 30), (-38, 9), (-33.5, -18),
    (-33.5, -9), (-33.5, 0), (-33, -27), (-33, 27), (-33, 45), (-32.75, 35.75), (-26, 40), (-23.25, 26.75), (-22, -27.75), (-22, -18),
    (-22, -9), (-22, 0), (-22, 7.75), (-22, 20.75), (-16, 21), (-12.75, 27), (-11, -27.75), (-11, -18), (-11, -9), (-11, 0),
    (-11, 7.75), (-8, 20), (-7, 37), (-3, 13), (-2, 26), (0, -27.75), (0, -18), (0, -9), (0, 0), (8, 20),
    (10.25, 37), (11, -27.75), (11, -18), (11, -9), (11, 0), (11, 7.75), (11.25, 26.25), (21, 33), (22, -27.75), (22, -18),
    (22, -9), (22, 0), (33, -27), (33, -18), (33, -9), (33, 0), (33, 9), (33, 18), (33, 27), (33, 36),
    (34, 44), (44, -27), (44, -16.25), (44, -9), (44, 0), (44, 9), (44, 18), (44, 27), (44, 36), (44, 45), (-5, 17), (-5, 25), (5, 15), (5, 23),
]
CORE_AT = {("A1", "1"): (-28.29, 11.11), ("J1", "1"): (-24.48, 42.27), ("J2", "1"): (-41.08, 39.73), ("J3", "1"): (-27.65, 1.27),
           ("SW1", "1"): (-27.5, -25.5), ("SW2", "1"): (9.25, -25.5), ("SW3", "1"): (29.25, -25.5)}


def core_copper(b):
    c = Cu(b)
    for (ref, num), (x, y) in CORE_AT.items():
        px, py = c.pad(ref, num)
        if math.hypot(px - 100 - x, 100 - py - y) > 0.02:
            sys.exit(f"hub-core: {ref} pin {num} is at {px - 100:.2f}, {100 - py:.2f}, the track lists are drawn for {x}, {y}")
    k = lambda pts: [(100 + x, 100 - y) for x, y in pts]
    for net, w, layer, pts in CORE_POWER:
        c.track(net, k(pts), w, layer)
    for net, runs in CORE_TRACKS.items():
        for layer, pts in runs:
            c.track(net, k(pts), 0.25, layer)
    for net, spots in CORE_VIAS.items():
        for x, y in spots:
            c.via(net, 100 + x, 100 - y, 0.6, 0.3)
    for x, y in CORE_GND_VIAS:
        c.via("GND", 100 + x, 100 - y, 0.6, 0.3)
    return c.count


# ---- end of hub-core's lists
ANT_BAND_A, ANT_BAND_T = -16.0, 4.15   # pod: ground-free band at the antenna, bay a from here eastwards (2026-11-23: the whole width, Raytac asks for 3.8 mm; was -3.6), this deep from the rear edge
# ---- autorouter ----------------------------------------------------------------------------------------------------
def _one_layer(layer):
    s = pcbnew.LSET()
    s.AddLayer(layer)
    return s


def keep_out(b, x0, y0, x1, y1, name, fills=False, ring=False, layer=None):
    """Rule area (no tracks, no vias, all copper layers; fills=True: no zone copper either), KiCad units. The RT_ ones
    are for the router only and are taken off the board again after it has run."""
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetLayerSet(pcbnew.LSET.AllCuMask() if layer is None else _one_layer(layer))
    z.SetZoneName(name)
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowPads(False)
    z.SetDoNotAllowZoneFills(fills); z.SetDoNotAllowFootprints(False)
    o = z.Outline()
    o.NewOutline()
    pts = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    if ring:                                        # the circle inside the box, as a 24-gon
        cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2
        pts = [(cx + r * math.cos(k * math.pi / 12), cy + r * math.sin(k * math.pi / 12)) for k in range(24)]
    for x, y in pts:
        o.Append(int(x), int(y))
    b.Add(z)


def corner_vias(b, per_corner=3, reach=3.2):
    """Pod, after the last tidy pass: extra GND vias round the four corners of the radio module's pad field (Raytac's RF
    layout sheet: "via holes in GROUND area as many as possible, especially around the four corners"). Free 0.6 / 0.3 mm
    vias into the pours and the In1 plane, outside the module's body and every rule area that forbids vias."""
    gnd = b.FindNet("GND")
    u = next((f for f in b.GetFootprints() if "MDBT50Q" in f.GetValue()), None)
    if u is None:
        return 0
    r, edge = mm(0.3), b.GetBoardEdgesBoundingBox()
    px, py = [p.GetPosition().x for p in u.Pads()], [p.GetPosition().y for p in u.Pads()]
    body = (min(px) - mm(0.7), min(py) - mm(0.7), max(px) + mm(0.7), max(py) + mm(0.7))
    no_via = [(k.GetLeft(), k.GetTop(), k.GetRight(), k.GetBottom()) for z in [z for f in b.GetFootprints() for z in f.Zones()] + list(b.Zones())
              if z.GetIsRuleArea() and z.GetDoNotAllowVias() for k in [z.GetBoundingBox()]]
    pads = [(k.GetLeft(), k.GetTop(), k.GetRight(), k.GetBottom(), p.GetNetname()) for f in b.GetFootprints() for p in f.Pads() for k in [p.GetBoundingBox()]]
    segs = [(t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetWidth() // 2, t.GetNetname()) for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T]
    dots = [(t.GetPosition().x, t.GetPosition().y, t.GetWidth(F) // 2) for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]

    def box_d(x, y, k):
        return math.hypot(max(k[0] - x, 0, x - k[2]), max(k[1] - y, 0, y - k[3]))

    def seg_d(x, y, q):
        vx, vy = q[2] - q[0], q[3] - q[1]
        t = max(0.0, min(1.0, ((x - q[0]) * vx + (y - q[1]) * vy) / (vx * vx + vy * vy or 1)))
        return math.hypot(q[0] + t * vx - x, q[1] + t * vy - y)

    def ok(x, y):
        if not (edge.GetLeft() + mm(0.6) < x < edge.GetRight() - mm(0.6) and edge.GetTop() + mm(0.6) < y < edge.GetBottom() - mm(0.6)):
            return False
        if box_d(x, y, body) == 0 or any(box_d(x, y, k) < r + mm(0.2) for k in no_via):
            return False
        if any(box_d(x, y, k) < r + (mm(0.1) if k[4] == "GND" else mm(0.2)) for k in pads):
            return False
        if any(q[5] != "GND" and seg_d(x, y, q) < r + q[4] + mm(0.2) for q in segs):
            return False
        return not any(math.hypot(d[0] - x, d[1] - y) < r + d[2] + mm(0.3) for d in dots)

    added, step = 0, mm(0.4)
    for cx, cy in ((body[0], body[1]), (body[2], body[1]), (body[0], body[3]), (body[2], body[3])):
        n = int(mm(reach) // step)
        spots = sorted(((cx + i * step, cy + j * step) for i in range(-n, n + 1) for j in range(-n, n + 1)),
                       key=lambda q: math.hypot(q[0] - cx, q[1] - cy))
        got = 0
        for x, y in spots:
            if got == per_corner or math.hypot(x - cx, y - cy) > mm(reach):
                break
            if ok(x, y):
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
                v.SetWidth(F, mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(gnd); v.SetLocked(True)
                b.Add(v)
                dots.append((int(x), int(y), r))
                got += 1
        added += got
    print(f"GND vias round the module's corners: {added} added")
    return added


def router_fences(b, name):
    """What the router does not know: KiCad's clearance to the receptacles' locating pegs and to the board edge."""
    for f in b.GetFootprints():
        if "QCHT" in str(f.GetFPID().GetLibItemName()):
            for p in f.Pads():
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    c, r = p.GetPosition(), max(p.GetSize().x, p.GetSize().y) // 2 + mm(0.2)
                    keep_out(b, c.x - r, c.y - r, c.x + r, c.y + r, f"RT_PEG_{f.GetReference()}")
            if name != "hub-conn":                      # the pod's receptacle routes clean without it
                continue
            # Shou Han's A pads reach 0.2 mm nearer the B row than Amphenol's did: the router squeezed B6 / B7 on top
            # between the rows into A6 / A7 and KiCad then took the segments off (2026-11-24); they leave on the bottom
            a1, a12 = f.FindPadByNumber("A1").GetPosition(), f.FindPadByNumber("A12").GetPosition()
            cx, sy = (a1.x + a12.x) // 2, 1 if f.FindPadByNumber("B7").GetPosition().y > a1.y else -1
            ya, yb = a1.y + sy * mm(0.45), a1.y + sy * mm(1.53)
            keep_out(b, cx - mm(0.6), min(ya, yb), cx + mm(0.6), max(ya, yb), f"RT_BROW_{f.GetReference()}", layer=pcbnew.F_Cu)
    e, d = b.GetBoardEdgesBoundingBox(), mm(0.25)
    keep_out(b, e.GetLeft(), e.GetTop(), e.GetRight(), e.GetTop() + d, "RT_EDGE")
    keep_out(b, e.GetLeft(), e.GetBottom() - d, e.GetRight(), e.GetBottom(), "RT_EDGE")
    keep_out(b, e.GetLeft(), e.GetTop(), e.GetLeft() + d, e.GetBottom(), "RT_EDGE")
    keep_out(b, e.GetRight() - d, e.GetTop(), e.GetRight(), e.GetBottom(), "RT_EDGE")


def drop_layer(text, layer):
    """Take a copper layer out of the router's input: its entry and every pad, via and keep-out shape on it. The vias
    keep their names, so KiCad still imports them as through vias. Tried first and not enough: a track keep-out over the
    layer (the router then places no via at all) and the layer as type power (it routes on it all the same)."""
    text, n = re.subn(r"\(layer %s\s+\(type signal\)\s+\(property\s+\(index \d+\)\s+\)\s+\)\s*" % re.escape(layer), "", text)
    if n != 1:
        sys.exit(f"DSN: layer entry of {layer} not found")
    heads = ("(shape ", "(keepout ", "(wire_keepout ", "(via_keepout ", "(plane ")
    while layer in text:
        i = text.find(layer)
        j = max(text.rfind(h, 0, i) for h in heads)
        if j < 0:
            sys.exit(f"DSN: {layer} outside a shape")
        depth, k = 0, j
        while True:
            depth += {"(": 1, ")": -1}.get(text[k], 0)
            k += 1
            if depth == 0:
                break
        text = text[:j] + text[k:]
    return text


def freeroute(b, name, passes, drop_gnd):
    work = ROOT / "build" / "route" / name
    work.mkdir(parents=True, exist_ok=True)
    dsn, ses = work / f"{name}.dsn", work / f"{name}.ses"
    if not pcbnew.ExportSpecctraDSN(b, str(dsn)):
        sys.exit("DSN export failed")
    if drop_gnd:                                    # GND is the plane's job: the router gets the net with one pin only,
        text = drop_layer(dsn.read_text(), "In1.Cu")   # and a board without In1 (see drop_layer)
        text = text.replace("(clearance 150)", "(clearance 160)")   # its 0.15 mm comes out a hair under KiCad's
        i = text.index("(net GND")
        depth, j = 0, i
        while True:
            depth += {"(": 1, ")": -1}.get(text[j], 0)
            j += 1
            if depth == 0:
                break
        pins = re.search(r"\(pins\s+(\S+)", text[i:j])
        dsn.write_text(text[:i] + f"(net GND (pins {pins.group(1).rstrip(')')}))" + text[j:])
    ses.unlink(missing_ok=True)
    with open(work / "freerouting.log", "w") as log:
        subprocess.run(["java", "-jar", str(JAR), "-de", str(dsn), "-do", str(ses), "-mp", str(passes),
                        "--gui.enabled=false"], stdout=log, stderr=subprocess.STDOUT, timeout=3300)
    if not ses.exists():
        sys.exit(f"Freerouting wrote no session file; see build/route/{name}/freerouting.log")
    if not pcbnew.ImportSpecctraSES(b, str(ses)):
        sys.exit("SES import failed")


# ---- ESD arrays in the path (robustness review 4; user, 2026-11-14) ------------------------------------------------
def split_at_arrays(b):
    """The autorouter joins a net's pads in whatever order is shortest, so an ESD array often hung on a stub while the
    receptacle pin went straight on to the resistor or chip. For the router only, every array pad's net is cut in two
    at the array: the receptacle's pins (and the scripted escape tracks) move to a net of their own that ends in a
    0.3 mm pad just outside the array pad; the rest of the net keeps the array pad. merge_at_arrays() then joins the
    two with a short track into the array pad, so a strike passes the array before anything else (tools/esd_stub.py
    measures the result)."""
    done, fps = [], list(b.GetFootprints())
    tracks = list(b.GetTracks())
    for u in sorted((f for f in fps if f.GetValue() == "TPD4E1U06"), key=lambda f: f.GetReference()):
        uc = u.GetPosition()
        for p in u.Pads():
            net = p.GetNetname()
            jp = [q for f in fps if f.GetReference().startswith("J") and any(k in f.GetValue() for k in ("USB-C", "MODULE PORT"))
                  for q in f.Pads() if q.GetNetname() == net]
            if not net or net == "GND" or net.startswith("unconnected") or not jp:
                continue
            c, box = p.GetPosition(), p.GetBoundingBox()
            dx, dy = c.x - uc.x, c.y - uc.y
            if abs(dx) >= abs(dy):
                q = pcbnew.VECTOR2I(int(c.x + math.copysign(box.GetWidth() // 2 + mm(0.45), dx)), c.y)
            else:
                q = pcbnew.VECTOR2I(c.x, int(c.y + math.copysign(box.GetHeight() // 2 + mm(0.45), dy)))
            near = [o for f in fps for o in f.Pads() if o is not p and o.GetNetname() != net
                    and o.IsOnLayer(F) and o.GetBoundingBox().GetInflated(mm(0.33)).Contains(q)]
            near += [v for v in tracks if v.Type() == pcbnew.PCB_VIA_T and (v.GetPosition() - q).EuclideanNorm() < v.GetWidth(F) // 2 + mm(0.33)]
            if near:
                print(f"no room for the path pad at {u.GetReference()}.{p.GetNumber()} ({net})")
                continue
            ni = pcbnew.NETINFO_ITEM(b, net + "~J")
            b.Add(ni)
            for o in jp:
                o.SetNet(ni)
            for tr in tracks:
                if tr.GetNetname() == net:
                    tr.SetNet(ni)
            fp = pcbnew.FOOTPRINT(b)
            fp.SetReference(f"VJ{len(done) + 1}")
            fp.SetFPID(pcbnew.LIB_ID("keyboard", "path_pad"))
            fp.SetPosition(q)
            pad = pcbnew.PAD(fp)
            pad.SetNumber("1")
            pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
            ls = pcbnew.LSET()
            ls.AddLayer(F)
            pad.SetLayerSet(ls)
            pad.SetShape(F, pcbnew.PAD_SHAPE_CIRCLE)
            pad.SetSize(F, pcbnew.VECTOR2I(mm(0.3), mm(0.3)))
            pad.SetPosition(q)
            pad.SetNet(ni)
            fp.Add(pad)
            b.Add(fp)
            done.append((net, ni, fp, jp, (q.x, q.y), (c.x, c.y)))
    print(f"ESD arrays: {len(done)} nets cut at their array for the router")
    return done


def merge_at_arrays(b, done):
    for net, ni, fp, jp, q, c in done:
        n0 = b.FindNet(net)
        for tr in b.GetTracks():
            if tr.GetNetCode() == ni.GetNetCode():
                tr.SetNet(n0)
        for o in jp:
            o.SetNet(n0)
        b.Remove(fp)
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(*q)); t.SetEnd(pcbnew.VECTOR2I(*c))
        t.SetWidth(mm(0.2)); t.SetLayer(F); t.SetNet(n0); t.SetLocked(True)
        b.Add(t)
        b.Remove(ni)


# ---- ground ----------------------------------------------------------------------------------------------------------
def gnd_vias(b):
    """A GND via beside every SMD GND pad on the top side (in the pad for an exposed pad), tied to it by a short track."""
    gnd = b.FindNet("GND")
    edge = b.GetBoardEdgesBoundingBox()
    segs, dots, boxes = [], [], []
    no_via = [(k.GetLeft(), k.GetTop(), k.GetRight(), k.GetBottom()) for z in [z for f in b.GetFootprints() for z in f.Zones()] + list(b.Zones())
              if z.GetIsRuleArea() and z.GetDoNotAllowVias() for k in [z.GetBoundingBox()]]
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            dots.append((t.GetPosition().x, t.GetPosition().y, t.GetWidth(F) // 2, t.GetNetname()))
        else:
            segs.append((t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetWidth() // 2, t.GetNetname(), t.GetLayer()))
    for f in b.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            smd = p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
            if smd and not (p.IsOnLayer(F) or p.IsOnLayer(B)):
                continue                                        # paste-only apertures
            boxes.append((bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom(), p.GetNetname(),
                          (F if p.IsOnLayer(F) else B) if smd else None, (f.GetReference(), p.GetNumber(), bb.GetLeft(), bb.GetTop())))

    def seg_d(x, y, s):
        vx, vy = s[2] - s[0], s[3] - s[1]
        t = max(0.0, min(1.0, ((x - s[0]) * vx + (y - s[1]) * vy) / (vx * vx + vy * vy or 1)))
        return math.hypot(s[0] + t * vx - x, s[1] + t * vy - y)

    def box_d(x, y, bx):
        return math.hypot(max(bx[0] - x, 0, x - bx[2]), max(bx[1] - y, 0, y - bx[3]))

    def via_ok(x, y, r, own, near):
        if not (edge.GetLeft() + mm(0.6) < x < edge.GetRight() - mm(0.6) and edge.GetTop() + mm(0.6) < y < edge.GetBottom() - mm(0.6)):
            return False
        if any(k[0] - r - mm(0.2) < x < k[2] + r + mm(0.2) and k[1] - r - mm(0.2) < y < k[3] + r + mm(0.2) for k in no_via):
            return False                                        # a footprint's own rule area (the pod's antenna end)
        ns, nd, nb = near
        if any(s[5] != "GND" and seg_d(x, y, s) < r + s[4] + mm(0.2) for s in ns):
            return False
        if any(math.hypot(d[0] - x, d[1] - y) < r + d[2] + mm(0.25) for d in nd):
            return False
        return not any(bx[6] != own and box_d(x, y, bx) < r + mm(0.2) for bx in nb)

    def path_ok(x0, y0, x1, y1, r, own, near):
        ns, nd, nb = near
        for q in (0.15, 0.3, 0.45, 0.6, 0.75, 0.9):
            x, y = x0 + (x1 - x0) * q, y0 + (y1 - y0) * q
            if any(s[5] != "GND" and s[6] == F and seg_d(x, y, s) < r + s[4] + mm(0.16) for s in ns):
                return False
            if any(d[3] != "GND" and math.hypot(d[0] - x, d[1] - y) < r + d[2] + mm(0.16) for d in nd):
                return False
            if any(bx[6] != own and bx[4] != "GND" and bx[5] in (F, None) and box_d(x, y, bx) < r + mm(0.16) for bx in nb):
                return False
        return True

    added, missed = 0, []
    for f in b.GetFootprints():
        if f.IsFlipped():
            continue
        for p in f.Pads():
            if p.GetNetname() != "GND" or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or not p.IsOnLayer(F):
                continue
            bb = p.GetBoundingBox()
            c = p.GetPosition()
            w, h = bb.GetWidth(), bb.GetHeight()
            reach = max(w, h) / 2 + mm(4.6)
            near = ([s for s in segs if seg_d(c.x, c.y, s) < reach + s[4]], [d for d in dots if math.hypot(d[0] - c.x, d[1] - c.y) < reach + mm(1)],
                    [bx for bx in boxes if box_d(c.x, c.y, bx) < reach])
            pb = (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())
            if any(d[3] == "GND" and box_d(d[0], d[1], pb) < mm(0.05) for d in near[1]) or \
                    any(s[5] == "GND" and s[6] == F and min(box_d(s[0], s[1], pb), box_d(s[2], s[3], pb)) < 1 for s in near[0]):
                continue                                        # scripted copper already ties this pad to a via
            spot = None
            own = (f.GetReference(), p.GetNumber(), bb.GetLeft(), bb.GetTop())
            if min(w, h) > mm(0.95) and w * h > mm(1.5) * mm(1.0) and f.GetReference()[0] in "UD" and via_ok(c.x, c.y, mm(0.3), own, near):
                spot = (c.x, c.y)                               # exposed pad: via in the pad
            else:
                tw = min(mm(0.4), max(mm(0.2), min(w, h)))
                for dist in (0.9, 1.2, 1.5, 1.9, 2.4, 3.0, 3.6, 4.2):
                    for ang in range(0, 360, 15):
                        dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
                        x = c.x + int(dx * (w / 2 + mm(dist))) if abs(dx) > 0.01 else c.x
                        y = c.y + int(dy * (h / 2 + mm(dist))) if abs(dy) > 0.01 else c.y
                        if via_ok(x, y, mm(0.3), own, near) and path_ok(c.x, c.y, x, y, tw // 2, own, near):
                            spot = (x, y)
                            break
                    if spot:
                        break
                if spot:
                    t = pcbnew.PCB_TRACK(b)
                    t.SetStart(c); t.SetEnd(pcbnew.VECTOR2I(int(spot[0]), int(spot[1])))
                    t.SetWidth(tw); t.SetLayer(F); t.SetNet(gnd); t.SetLocked(True)
                    b.Add(t)
                    segs.append((c.x, c.y, int(spot[0]), int(spot[1]), tw // 2, "GND", F))
            if spot is None:
                missed.append(f"{f.GetReference()}.{p.GetNumber()}")
                continue
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(pcbnew.VECTOR2I(int(spot[0]), int(spot[1])))
            v.SetWidth(F, mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(gnd); v.SetLocked(True)
            b.Add(v)
            dots.append((int(spot[0]), int(spot[1]), mm(0.3), "GND"))
            added += 1
    print(f"GND vias at SMD pads: {added}" + (f"; no room at {' '.join(missed)} (left to the finishing pass)" if missed else ""))
    return [tuple(m.split(".")) for m in missed]


def gnd_pours(b, layers, solid=()):
    box = b.GetBoardEdgesBoundingBox()
    for layer in layers:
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
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER if layer in solid else pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        b.Add(z)


# ---- power areas (PCB review, 2026-11-14) -------------------------------------------------------------------------
def power_areas(c, name):
    """Copper areas where a scripted track cannot be wide enough, and the vias that go with them. Returns
    ([(net, zone name, layer, points)], [(net, x, y)] vias of 0.6 / 0.3).
    hub-conn converter: the TPS552892's VIN, VOUT and switch strips are 0.25 mm wide at 0.5 mm pitch, so each leaves
    through a neck no longer than the 0.25 mm it takes to clear the small pins beside it and then opens into an area
    (VIN: the SYS bar of the input capacitors; VOUT: the output capacitor bar and its three vias; SW1 / SW2: down to
    the inductor's pads); a PGND via right at each end of the PGND strip. Ports: the VBUS path as an area on top
    (switch to the vias) and on inner 2 (vias to the receptacle's through-pins), and more vias under each source
    switch's exposed pad."""
    areas, vias = [], []
    if name == "hub-conn":
        ix, iy = ph.CONV
        u = c.find("U", "FSW")
        x7, x8, x10, x11, x13 = (c.pad(u, n)[0] for n in ("7", "8", "10", "11", "13"))
        yn, ys = iy - 1.7, iy + 1.7                                 # the strips' ends
        ind = c.find("L", "L1")
        (l1x, l1y), (l2x, _) = c.pad(ind, "1"), c.pad(ind, "2")
        areas.append(("SYS", "SYS_conv", F, [(x7 - 0.125, yn + 0.2), (x7 - 0.125, yn - 0.25), (x7 - 0.44, yn - 0.5), (x7 - 0.44, yn - 2.4),
                                             (x7 + 12.56, yn - 2.4), (x7 + 12.56, yn - 0.25), (x7 + 0.125, yn - 0.25), (x7 + 0.125, yn + 0.2)]))
        areas.append(("+5V", "5V_conv", F, [(x13 - 0.125, yn + 0.62), (x13 - 0.125, yn - 0.25), (57.5, yn - 0.25), (57.5, yn + 0.6),
                                            (53.9, yn + 0.6), (53.9, yn - 2.4), (x11 + 0.34, yn - 2.4), (x11 + 0.34, yn - 0.25),
                                            (x11 + 0.125, yn - 0.25), (x11 + 0.125, yn + 0.62)]))
        areas.append(("L1", "SW1_conv", F, [(x8 - 0.125, ys - 0.2), (x8 + 0.125, ys - 0.2), (x8 + 0.125, ys + 0.25), (l1x + 1.0, ys + 0.25),
                                            (l1x + 1.0, l1y + 3.3), (x8 - 0.125, l1y + 3.3)]))
        areas.append(("L2", "SW2_conv", F, [(x10 + 0.125, ys - 0.2), (x10 - 0.125, ys - 0.2), (x10 - 0.125, ys + 0.25), (l2x - 1.0, ys + 0.25),
                                            (l2x - 1.0, l1y + 3.3), (x10 + 0.125, l1y + 3.3)]))
        # cost session A: the Schottkys' heat (1.0 W at 2.5 A) leaves through the cathode tab into VBAT copper
        hx0, hy0, hx1, hy1 = ph.ST_HEAT
        for col, n in enumerate(ph.COL_PACK):
            x0, y0 = ph.COL_X0 + ph.COL_W * col, ph.COL_Y0
            for lname, layer in (("top", F), ("in2", I2)):
                areas.append(("VBAT", f"VBAT_heat{n}_{lname}", layer, [(x0 + hx0, y0 + hy0), (x0 + hx1, y0 + hy0), (x0 + hx1, y0 + hy1), (x0 + hx0, y0 + hy1)]))
        # host port: VBUS_CONN at the eFuse's IN pads and the input capacitors, VBUS_IN at its OUT pads
        areas.append(("VBUS_CONN", "VBUS_CONN_top", F, [(66.65, 48.05), (67.55, 48.05), (67.55, 46.14), (74.2, 46.14), (74.2, 50.95), (66.65, 50.95)]))
        areas.append(("VBUS_IN", "VBUS_IN_top", F, [(58.6, 46.4), (64.3, 46.4), (64.3, 46.64), (65.45, 46.64), (65.45, 48.05), (66.35, 48.05),
                                                    (66.35, 50.0), (60.5, 50.0), (58.6, 48.4)]))
        # robustness review 5: the PGND via 0.65 mm from the strip's end (was 1.1) and a second one behind it
        # (drawn in converter(), before the router: as late additions they found no room in two tries of three)
        vias += [("GND", ix, ys + 2.9)]
        for f in c.fps.values():
            if "MODULE PORT" not in f.GetValue():
                continue
            p, px = f.GetValue()[-1], MM(f.GetPosition().x)
            sw, j = c.find("U", f"REF_{p}"), c.find("J", f"SCK_{p}")
            ox, oy = c.mean(sw, "14", "15")
            by = c.pad(j, "A1")[1] + 4.92 - 5.6
            areas.append((f"VBUS_{p}", f"VBUS_{p}_top", F, [(px + 5.9, oy - 0.4), (ox + 0.3, oy - 0.4), (ox + 0.3, oy + 0.4), (px + 7.9, oy + 0.4),
                                                           (px + 7.7, 136.4), (px + 7.7, 137.75), (px + 5.9, 137.75)]))     # down over the TVS0500's VBUS pads
            areas.append((f"VBUS_{p}", f"VBUS_{p}_in2", I2, [(px - 3.2, by - 2.8), (px + 5.9, by - 2.8), (px + 5.9, min(by - 3.9, 132.8)), (px + 7.4, min(by - 3.9, 132.8)), (px + 7.4, by + 3.1), (px - 3.2, by + 3.1)]))
            tx, ty = c.pad(sw, "21")
            box = c.fps[sw].FindPadByNumber("21").GetBoundingBox()
            w, h = MM(box.GetWidth()), MM(box.GetHeight())
            d = 0.85
            vias += [("GND", tx + (sx * d if w > h else 0), ty + (0 if w > h else sx * d), True) for sx in (-1, 1) if max(w, h) >= 2 * d + 0.6]   # inside the pad
    return areas, vias


def add_areas(c, name):
    if name == "battery":       # PCB review: a pack line changes layer through one via; make it as good as the 1.5 mm track
        n = 0                   # (0.9 mm drill: barrel cross-section about that of 1.5 mm of 1 oz copper)
        for v in c.b.GetTracks():
            if v.Type() == pcbnew.PCB_VIA_T and v.GetNetname() != "GND" and v.GetDrill() < mm(0.9):
                v.SetWidth(F, mm(1.5)); v.SetDrill(mm(0.9))
                n += 1
        return n
    areas, vias = power_areas(c, name)
    have = {z.GetZoneName() for z in c.b.Zones()}
    n = 0
    for net, zname, layer, pts in areas:
        if zname in have:
            continue
        z = pcbnew.ZONE(c.b)
        z.SetLayer(layer); z.SetNet(c.net(net)); z.SetZoneName(zname); z.SetAssignedPriority(2)
        o = z.Outline()
        o.NewOutline()
        for x, y in pts:
            o.Append(mm(x), mm(y))
        z.SetLocalClearance(mm(0.2)); z.SetMinThickness(mm(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        c.b.Add(z)
        n += 1
    for net, x, y, *in_pad in vias:
        q = pcbnew.VECTOR2I(mm(x), mm(y))
        if any(t.Type() == pcbnew.PCB_VIA_T and (t.GetPosition() - q).EuclideanNorm() < mm(0.3) for t in c.b.GetTracks()):
            continue
        v = pcbnew.PCB_VIA(c.b)
        v.SetPosition(q); v.SetWidth(F, mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(c.net(net)); v.SetLocked(True)
        tracks_ok = all(t.GetNetname() == v.GetNetname() or (
            math.hypot(t.GetPosition().x - q.x, t.GetPosition().y - q.y) >= mm(0.3 + 0.16) + t.GetWidth(F) / 2 if t.Type() == pcbnew.PCB_VIA_T
            else _seg_dist(q, t.GetStart(), t.GetEnd()) >= mm(0.3 + 0.21) + t.GetWidth() / 2) for t in c.b.GetTracks())
        if not (tracks_ok if in_pad else _via_clear(c.b, v, q)):
            print(f"no room for the {net} via at {x:.2f}, {y:.2f}")
            continue
        c.b.Add(v)
        n += 1
    return n


# ---- finishing: a small maze router for what the autorouter leaves open ------------------------------------------
CELL = 0.1                       # grid, mm
T_W, T_CLR = 0.2, 0.15           # track it draws, clearance it keeps (plus 0.4 of a cell for the grid's own error)
RIPUP = False                    # rip-up and retry is written (finish) but off: on hub-conn it tore up the tracks round the
                                 # stack connector and ended with more open connections than it began with (9 -> 18)


def seg_seg(a, b_):
    """Smallest distance between two segments (x1, y1, x2, y2)."""
    def pt(px, py, s_):
        vx, vy = s_[2] - s_[0], s_[3] - s_[1]
        t = max(0.0, min(1.0, ((px - s_[0]) * vx + (py - s_[1]) * vy) / (vx * vx + vy * vy or 1e-12)))
        return math.hypot(s_[0] + t * vx - px, s_[1] + t * vy - py)
    d1 = (a[2] - a[0]) * (b_[1] - a[1]) - (a[3] - a[1]) * (b_[0] - a[0])
    d2 = (a[2] - a[0]) * (b_[3] - a[1]) - (a[3] - a[1]) * (b_[2] - a[0])
    d3 = (b_[2] - b_[0]) * (a[1] - b_[1]) - (b_[3] - b_[1]) * (a[0] - b_[0])
    d4 = (b_[2] - b_[0]) * (a[3] - b_[1]) - (b_[3] - b_[1]) * (a[2] - b_[0])
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(pt(a[0], a[1], b_), pt(a[2], a[3], b_), pt(b_[0], b_[1], a), pt(b_[2], b_[3], a))


def finish(b, pcb, name, extra=(), anchor=None):
    """Close the connections KiCad's DRC still lists as open. Lee / A* on a 0.1 mm grid (0.05 mm for gaps under 6 mm)
    over F, In2 and B (never In1),
    0.2 mm tracks and 0.6 / 0.3 vias, obstacles taken from the board as it is (other nets' tracks, vias, pads, holes,
    board edge, each grown by half a track plus the clearance); the net's own copper is free ground. One connection
    at a time, each seeing the ones before it; the search area grows when a first try finds nothing. With RIPUP (off,
    see there) the autorouter's own tracks would stop counting as obstacles in a last try and those in the way be
    taken out. Zones are ignored: they are refilled afterwards. What it cannot close stays open for the next try of
    tools/route_hub.sh.
    `extra`: (ref, pad) of GND pads that got no via; each is taken to the nearest GND via.
    `anchor`: (net -> item, inside(x, y)): an open end inside that area starts at the given item instead (left's port);
    with it no via goes into an SMD pad (it would drain the solder; DRC does not say so)
    and none closer than 0.5 mm, hole to hole, to one of the same net."""
    import heapq
    import json
    rpt = ROOT / "build" / "kicad-check" / f"{name}-finish.json"
    subprocess.run([CLI, "pcb", "drc", "--severity-all", "--format", "json", "-o", str(rpt), str(pcb)], capture_output=True)
    todo = json.loads(rpt.read_text())["unconnected_items"]
    for u in todo if anchor else ():
        for k, it in enumerate(u["items"][:2]):
            m = re.search(r"\[(\S+)\]", it["description"])
            if m and m.group(1) in anchor[0] and anchor[1](it["pos"]["x"], it["pos"]["y"]):
                u["items"][k] = anchor[0][m.group(1)]
    gv = [t.GetPosition() for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "GND"]
    extra = list(extra)
    for u in todo:                                  # a GND pad that only its pour island holds: same cure
        for it in u["items"][:2]:
            m = re.match(r"Pad (\S+) \[GND\] of (\S+) on F\.Cu", it["description"])
            if m and any("Zone" in o["description"] for o in u["items"][:2]) and (m.group(2), m.group(1)) not in extra:
                extra.append((m.group(2), m.group(1)))
    for ref, num in extra:
        p = b.FindFootprintByReference(ref).FindPadByNumber(num).GetPosition()
        if any(math.hypot(q.x - p.x, q.y - p.y) < mm(0.6) for q in gv):
            continue
        q = min(gv, key=lambda q: math.hypot(q.x - p.x, q.y - p.y))
        todo.append({"items": [{"description": f"Pad {num} [GND] of {ref} on F.Cu", "pos": {"x": MM(p.x), "y": MM(p.y)}},
                               {"description": "Via [GND] drop", "pos": {"x": MM(q.x), "y": MM(q.y)}}]})
    layers = (F, I2 if b.GetCopperLayerCount() > 2 else None, B)      # 2-layer boards (key boards): the middle one is shut
    lname = {"F.Cu": 0, "In2.Cu": 1, "B.Cu": 2}
    edge = b.GetBoardEdgesBoundingBox()
    ex0, ey0, ex1, ey1 = MM(edge.GetLeft()) + 0.45, MM(edge.GetTop()) + 0.45, MM(edge.GetRight()) - 0.45, MM(edge.GetBottom()) - 0.45

    def lay(d):
        m = re.search(r"on (F\.Cu|In2\.Cu|B\.Cu)", d)
        return (0, 1, 2) if ("PTH" in d or d.startswith("Via") or not m) else (lname[m.group(1)],)

    def solve(net, a, z, margin, soft, cs):
        grow_t, grow_v = T_W / 2 + T_CLR + 0.4 * cs, 0.3 + T_CLR + 0.4 * cs
        (ax, ay), (zx, zy) = (a["pos"]["x"], a["pos"]["y"]), (z["pos"]["x"], z["pos"]["y"])
        gx0, gy0 = max(ex0, min(ax, zx) - margin), max(ey0, min(ay, zy) - margin)
        gx1, gy1 = min(ex1, max(ax, zx) + margin), min(ey1, max(ay, zy) + margin)
        nx, ny = int((gx1 - gx0) / cs) + 1, int((gy1 - gy0) / cs) + 1
        blocked = [bytearray(nx * ny) if l is not None else bytearray(b"\x01") * (nx * ny) for l in layers]
        own = [bytearray(nx * ny) for _ in layers]
        vblock = bytearray(nx * ny)

        def stamp(arr, kind, g, grow):
            if kind == "seg":
                x1, y1, x2, y2, r = g
                r += grow
                if r <= 0:
                    return
                i0, i1 = max(0, int((min(x1, x2) - r - gx0) / cs)), min(nx - 1, int((max(x1, x2) + r - gx0) / cs) + 1)
                j0, j1 = max(0, int((min(y1, y2) - r - gy0) / cs)), min(ny - 1, int((max(y1, y2) + r - gy0) / cs) + 1)
                vx, vy = x2 - x1, y2 - y1
                l2 = vx * vx + vy * vy or 1e-12
                rr = r * r
                for j in range(j0, j1 + 1):
                    y = gy0 + j * cs
                    row = j * nx
                    for i in range(i0, i1 + 1):
                        x = gx0 + i * cs
                        t = ((x - x1) * vx + (y - y1) * vy) / l2
                        t = 0.0 if t < 0 else 1.0 if t > 1 else t
                        dx, dy = x1 + t * vx - x, y1 + t * vy - y
                        if dx * dx + dy * dy <= rr:
                            arr[row + i] = 1
            else:
                l, t, r_, bt = g[0] - grow, g[1] - grow, g[2] + grow, g[3] + grow
                if r_ <= l or bt <= t:
                    return
                i0, i1 = max(0, int(math.ceil((l - gx0) / cs))), min(nx - 1, int((r_ - gx0) / cs))
                j0, j1 = max(0, int(math.ceil((t - gy0) / cs))), min(ny - 1, int((bt - gy0) / cs))
                for j in range(j0, j1 + 1):
                    for i in range(i0, i1 + 1):
                        arr[j * nx + i] = 1

        def item(kind, g, on, n, extra_=0.0):
            if kind == "seg":
                if max(g[0], g[2]) + 1.5 < gx0 or min(g[0], g[2]) - 1.5 > gx1 or max(g[1], g[3]) + 1.5 < gy0 or min(g[1], g[3]) - 1.5 > gy1:
                    return
            elif g[2] + 1.5 < gx0 or g[0] - 1.5 > gx1 or g[3] + 1.5 < gy0 or g[1] - 1.5 > gy1:
                return
            for k in on:
                if n == net:                                    # free ground only where a new track stays inside the old copper:
                    if kind == "box" or g[4] - T_W / 2 > 0.02:  # pads, vias, wide tracks; a thin track is no ground and no obstacle
                        stamp(own[k], kind, g, -T_W / 2)
                else:
                    stamp(blocked[k], kind, g, grow_t + extra_)
            if n != net:
                stamp(vblock, kind, g, grow_v + extra_)

        for t in b.GetTracks():
            n = t.GetNetname()
            if soft and n != net and not t.IsLocked():
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                p, r = t.GetPosition(), MM(t.GetWidth(F)) / 2
                item("seg", (MM(p.x), MM(p.y), MM(p.x), MM(p.y), r), (0, 1, 2), n)
                if anchor and n == net:                         # use the net's old via or keep 0.5 mm between the holes
                    stamp(vblock, "seg", (MM(p.x), MM(p.y), MM(p.x), MM(p.y), MM(t.GetDrillValue()) / 2), 0.15 + 0.5 + 0.05)
            elif t.GetLayer() in layers:
                item("seg", (MM(t.GetStart().x), MM(t.GetStart().y), MM(t.GetEnd().x), MM(t.GetEnd().y), MM(t.GetWidth()) / 2),
                     (layers.index(t.GetLayer()),), n)
        for f in b.GetFootprints():
            for p in f.Pads():
                bb = p.GetBoundingBox()
                g = (MM(bb.GetLeft()), MM(bb.GetTop()), MM(bb.GetRight()), MM(bb.GetBottom()))
                att = p.GetAttribute()
                if att == pcbnew.PAD_ATTRIB_SMD:
                    if p.IsOnLayer(F) or p.IsOnLayer(B):
                        item("box", g, (0,) if p.IsOnLayer(F) else (2,), p.GetNetname())
                        if anchor and p.GetNetname() == net:    # no via in a solder pad, the net's own included
                            stamp(vblock, "box", g, 0.35)
                else:
                    item("box", g, (0, 1, 2), p.GetNetname() if att == pcbnew.PAD_ATTRIB_PTH else "-", 0.2 if att == pcbnew.PAD_ATTRIB_NPTH else 0.0)
        for zn in b.Zones():                                    # rule areas that take no tracks (LED windows, standoffs)
            if zn.GetIsRuleArea() and zn.GetDoNotAllowTracks():
                bb = zn.GetBoundingBox()
                item("box", (MM(bb.GetLeft()), MM(bb.GetTop()), MM(bb.GetRight()), MM(bb.GetBottom())), (0, 1, 2), "-")

        def cell(x, y):
            return min(nx - 1, max(0, int(round((x - gx0) / cs)))), min(ny - 1, max(0, int(round((y - gy0) / cs))))

        def ok(k, i, j):
            c = j * nx + i
            return own[k][c] or not blocked[k][c]
        (si, sj), (ti, tj) = cell(ax, ay), cell(zx, zy)
        goal = {(k, ti, tj) for k in lay(z["description"])}
        for gx, gy, gl in z.get("also", ()):                    # any other pad of the net will do as well
            if gx0 <= gx <= gx1 and gy0 <= gy <= gy1:
                goal |= {(k, *cell(gx, gy)) for k in gl}
        tij = sorted({(g_[1], g_[2]) for g_ in goal})
        drop = z["description"].endswith("drop")                # a GND pad: the first spot where a via fits will do
        heap, cost, prev = [], {}, {}
        for k in lay(a["description"]):
            cost[(k, si, sj)] = 0.0
            heapq.heappush(heap, (0.0, k, si, sj))
        end = None
        while heap:
            _, k, i, j = heapq.heappop(heap)
            if (k, i, j) in goal or drop and k == 0 and not vblock[j * nx + i] and abs(i - si) + abs(j - sj) > 6:
                end = (k, i, j)
                break
            c0 = cost[(k, i, j)]
            steps = []
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                i2, j2 = i + di, j + dj
                if not (0 <= i2 < nx and 0 <= j2 < ny):
                    continue
                free = ok(k, i2, j2) or (k, i2, j2) in goal
                if free and di and dj and not (ok(k, i2, j) and ok(k, i, j2)):
                    free = False
                if free:
                    steps.append(((k, i2, j2), 1.414 if di and dj else 1.0))
            c = j * nx + i
            if not vblock[c] or own[0][c] and own[1][c] and own[2][c]:
                steps += [((k2, i, j), 40.0) for k2 in (0, 1, 2) if k2 != k and (ok(k2, i, j) or (k2, i, j) in goal)]
            for nb, w in steps:
                c1 = c0 + w
                if c1 < cost.get(nb, 1e18):
                    cost[nb] = c1
                    prev[nb] = (k, i, j)
                    h = min(max(abs(nb[1] - i_), abs(nb[2] - j_)) + 0.414 * min(abs(nb[1] - i_), abs(nb[2] - j_)) for i_, j_ in tij)
                    heapq.heappush(heap, (c1 + h, *nb))
        if end is None:
            return None
        path = [end]
        while path[-1] in prev:
            path.append(prev[path[-1]])
        path.reverse()
        pts = [(path[0][0], ax, ay)] + [(k, gx0 + i * cs, gy0 + j * cs) for k, i, j in path]
        if drop and end not in goal:
            dropped = [(pts[-1][1], pts[-1][2])]
        else:
            dropped = []
            if (end[1], end[2]) == (ti, tj):
                pts.append((path[-1][0], zx, zy))
            else:                                               # ended on another pad of the net: to its centre
                gx, gy = min(((gx, gy) for gx, gy, _ in z["also"]), key=lambda q: math.hypot(q[0] - pts[-1][1], q[1] - pts[-1][2]))
                pts.append((path[-1][0], gx, gy))
        segs, vias, run = [], [], [pts[0]]
        for q in pts[1:]:
            if q[0] != run[-1][0]:                              # layer change: a via, unless a through pad or a via stands there
                x, y = run[-1][1], run[-1][2]
                segs += [(run[0][0], p_[1], p_[2], q_[1], q_[2]) for p_, q_ in zip(run, run[1:])]
                c = int((y - gy0) / cs + 0.5) * nx + int((x - gx0) / cs + 0.5)
                if not (own[0][c] and own[1][c] and own[2][c]):
                    vias.append((x, y))
                run = [(q[0], x, y), q] if (q[1], q[2]) != (x, y) else [q]
            elif len(run) > 1 and abs((q[1] - run[-1][1]) * (run[-1][2] - run[-2][2]) - (q[2] - run[-1][2]) * (run[-1][1] - run[-2][1])) < 1e-9:
                run[-1] = q                                     # same direction: one segment
            else:
                run.append(q)
        segs += [(run[0][0], p_[1], p_[2], q_[1], q_[2]) for p_, q_ in zip(run, run[1:])]
        return segs, vias + dropped

    done = 0
    for u in todo:
        a, z = u["items"][0], u["items"][1]
        if "Zone" in a["description"] or "Zone" in z["description"]:
            continue
        net = re.search(r"\[(.+?)\]", a["description"]).group(1)
        smd = [it for it in (a, z) if re.match(r"Pad \S+ \[", it["description"])]
        if len(smd) == 1 and net != "GND":                      # a lone SMD pad against the rest of its net: start at the pad,
            a, z = smd[0], dict(z if smd[0] is a else a)        # and any other pad of the net is as good an end as the one DRC names
            z["also"] = [(MM(p.GetPosition().x), MM(p.GetPosition().y), (0, 1, 2) if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH else (0,))
                         for f in b.GetFootprints() for p in f.Pads()
                         if p.GetNetname() == net and (p.IsOnLayer(F) or p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH)
                         and math.hypot(MM(p.GetPosition().x) - a["pos"]["x"], MM(p.GetPosition().y) - a["pos"]["y"]) > 0.05]
        got, how = None, ""
        gap = math.hypot(a["pos"]["x"] - z["pos"]["x"], a["pos"]["y"] - z["pos"]["y"])
        tries = ((5.0, False, CELL), (14.0, False, CELL), (30.0, False, CELL)) + (((8.0, True, CELL), (20.0, True, CELL)) if RIPUP else ())
        if gap < 6:                                             # a short gap in a tight spot: the fine grid first
            tries = ((2.5, False, CELL / 2),) + tries
        for margin, soft, cs in tries:
            got = solve(net, a, z, margin, soft, cs)
            if got:
                how = " after rip-up" if soft else ""
                break
        where = f"{net} ({a['pos']['x']:.1f}, {a['pos']['y']:.1f}) - ({z['pos']['x']:.1f}, {z['pos']['y']:.1f})"
        if not got:
            print(f"  finish: NO PATH for {where}")
            continue
        segs, vias = got
        ripped = 0
        if how:
            for t in list(b.GetTracks()):
                if t.IsLocked() or t.GetNetname() == net:
                    continue
                if t.Type() == pcbnew.PCB_VIA_T:
                    p, r = t.GetPosition(), MM(t.GetWidth(F)) / 2
                    q = (MM(p.x), MM(p.y), MM(p.x), MM(p.y))
                    hit = any(seg_seg(q, s_[1:]) < r + T_W / 2 + T_CLR + 0.01 for s_ in segs) or \
                        any(math.hypot(q[0] - x, q[1] - y) < r + 0.3 + 0.26 for x, y in vias)
                elif t.GetLayer() in layers:
                    k, r = layers.index(t.GetLayer()), MM(t.GetWidth()) / 2
                    q = (MM(t.GetStart().x), MM(t.GetStart().y), MM(t.GetEnd().x), MM(t.GetEnd().y))
                    hit = any(s_[0] == k and seg_seg(q, s_[1:]) < r + T_W / 2 + T_CLR + 0.01 for s_ in segs) or \
                        any(seg_seg(q, (x, y, x, y)) < r + 0.3 + T_CLR + 0.01 for x, y in vias)
                else:
                    hit = False
                if hit:
                    b.Remove(t)
                    ripped += 1
        cu = Cu(b)
        for k, x1, y1, x2, y2 in segs:
            if layers[k] is not None:
                cu.track(net, [(x1, y1), (x2, y2)], T_W, layers[k])
        for x, y in vias:
            cu.via(net, x, y, 0.6, 0.3)
        done += 1
        print(f"  finish: {where}: {len(segs)} segments, {len(vias)} vias{how}" + (f", {ripped} autorouted items taken out" if ripped else ""))
    return done


def drop_violators(b, pcb, name):
    """Take out the autorouter's tracks that KiCad's DRC reports for clearance (it squeezes past a pad now and then);
    finish() then draws the connection again."""
    import json
    rpt = ROOT / "build" / "kicad-check" / f"{name}-finish.json"
    subprocess.run([CLI, "pcb", "drc", "--severity-all", "--format", "json", "-o", str(rpt), str(pcb)], capture_output=True)
    lid = {"F.Cu": F, "In2.Cu": I2, "B.Cu": B}
    grave = []
    for v in json.loads(rpt.read_text())["violations"]:
        if v["severity"] != "error" or v["type"] not in ("clearance", "hole_clearance", "copper_edge_clearance", "shorting_items", "tracks_crossing"):
            continue
        for it in v["items"]:
            m = re.match(r"Track \[(.+?)\] on (\S+), length ([0-9.]+) mm", it["description"])
            if not m or m.group(2) not in lid:
                continue
            for t in b.GetTracks():
                if t.Type() == pcbnew.PCB_VIA_T or t.IsLocked() or t.GetNetname() != m.group(1) or t.GetLayer() != lid[m.group(2)]:
                    continue
                if abs(MM(t.GetLength()) - float(m.group(3))) < 0.0006 and min(
                        math.hypot(MM(q.x) - it["pos"]["x"], MM(q.y) - it["pos"]["y"]) for q in (t.GetStart(), t.GetEnd())) < MM(t.GetLength()) + 0.01:
                    grave.append(t)
    seen = set()
    for t in grave:
        key = (t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetLayer())
        if key not in seen:
            seen.add(key)
            b.Remove(t)
    if seen:
        print(f"  finish: {len(seen)} autorouted segments with a clearance error removed")
    return len(seen)


def _seg_dist(q, a, e):
    vx, vy = e.x - a.x, e.y - a.y
    k = max(0.0, min(1.0, ((q.x - a.x) * vx + (q.y - a.y) * vy) / (vx * vx + vy * vy or 1)))
    return math.hypot(a.x + k * vx - q.x, a.y + k * vy - q.y)


def _via_clear(b, via, q, r=None):
    """Would `via` (or a round piece of copper of radius r on In2), put at q, keep 0.16 mm from other nets' copper?"""
    rr = r or via.GetWidth(F) / 2
    net = via.GetNetname() if r is None else via
    for t in b.GetTracks():
        if t.GetNetname() == net:
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            if math.hypot(t.GetPosition().x - q.x, t.GetPosition().y - q.y) < rr + t.GetWidth(F) / 2 + mm(0.16):
                return False
        elif (r is None or t.GetLayer() == I2) and _seg_dist(q, t.GetStart(), t.GetEnd()) < rr + t.GetWidth() / 2 + mm(0.16):
            return False
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() != net and (r is None or p.IsOnLayer(I2)):
                bb = p.GetBoundingBox()
                if math.hypot(max(bb.GetLeft() - q.x, 0, q.x - bb.GetRight()), max(bb.GetTop() - q.y, 0, q.y - bb.GetBottom())) < rr + mm(0.26):
                    return False
    return True


def tidy(b):
    """After routing: (1) take out thin signal stubs that end in nothing (escape stubs the autorouter did not pick up,
    its own leftovers) and unlocked vias that join nothing, again and again until none is left; GND and wide copper
    are never touched. An end counts as held, as KiCad sees it, when it lies in a pad, a via or the copper of another
    track of its net. (2) Via pairs whose holes are closer than the board's 0.5 mm: the unlocked one is pushed away
    by the missing few hundredths, its track ends with it. Returns (removed, pushed)."""
    removed = pushed = 0
    pads = [(p.GetBoundingBox(), p.GetNetname(), p) for f in b.GetFootprints() for p in f.Pads() if p.GetNetname()]
    while True:
        tr = [t for t in b.GetTracks() if t.GetNetname() != "GND"]
        segs = [t for t in tr if t.Type() != pcbnew.PCB_VIA_T]
        vias = [t for t in tr if t.Type() == pcbnew.PCB_VIA_T]

        def held(t, q):
            for bb, net, p in pads:
                if net == t.GetNetname() and p.IsOnLayer(t.GetLayer()) and bb.Contains(q):
                    return True
            for v in vias:
                if v.GetNetname() == t.GetNetname() and math.hypot(v.GetPosition().x - q.x, v.GetPosition().y - q.y) <= v.GetWidth(F) / 2:
                    return True
            for o in segs:
                if o is t or o.GetLayer() != t.GetLayer() or o.GetNetname() != t.GetNetname():
                    continue
                a, e = o.GetStart(), o.GetEnd()
                vx, vy = e.x - a.x, e.y - a.y
                k = max(0.0, min(1.0, ((q.x - a.x) * vx + (q.y - a.y) * vy) / (vx * vx + vy * vy or 1)))
                if math.hypot(a.x + k * vx - q.x, a.y + k * vy - q.y) <= o.GetWidth() / 2:
                    return True
            return False
        grave = [t for t in segs if (t.GetWidth() <= mm(0.25) or not t.IsLocked()) and not (held(t, t.GetStart()) and held(t, t.GetEnd()))]
        for v in vias:
            if v.IsLocked():
                continue
            c = v.GetPosition()
            on = {t.GetLayer() for t in segs if t.GetNetname() == v.GetNetname() and t not in grave
                  and min(math.hypot(q.x - c.x, q.y - c.y) for q in (t.GetStart(), t.GetEnd())) <= v.GetWidth(F) / 2}
            if len(on) < 2 and not any(net == v.GetNetname() and bb.Contains(c) for bb, net, p in pads):
                grave.append(v)
        if not grave:
            break
        for t in grave:
            b.Remove(t)
        removed += len(grave)
    vias = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    for i, v in enumerate(vias):
        for w in vias[:i]:
            a, c = w.GetPosition(), v.GetPosition()
            d = math.hypot(c.x - a.x, c.y - a.y)
            lack = mm(0.5) + (v.GetDrill() + w.GetDrill()) / 2 - d
            if lack <= 0 or d == 0 or lack > mm(0.2):
                continue
            need = mm(0.52) + (v.GetDrill() + w.GetDrill()) / 2
            # straight apart first, then more and more sideways; the first of the two that is free to move and stays
            # clear. Second round (2026-11-23): a locked 0.6 / 0.3 via of the script may move too (two such pairs on hub-conn)
            for turn, fixed_too in [(t, k) for k in (False, True) for t in (0, 30, -30, 60, -60, 90, -90)]:
                for mv, st in ((v, w), (w, v)):
                    if mv.IsLocked() and not (fixed_too and mv.GetWidth(F) <= mm(0.6)):
                        continue
                    o, f = mv.GetPosition(), st.GetPosition()
                    ux, uy = (o.x - f.x) / d, (o.y - f.y) / d
                    ca, sa = math.cos(math.radians(turn)), math.sin(math.radians(turn))
                    dx, dy = ux * ca - uy * sa, ux * sa + uy * ca
                    along = (o.x - f.x) * dx + (o.y - f.y) * dy            # step s along (dx, dy) with |o + s d - f| = need
                    step = -along + math.sqrt(max(0.0, along * along - d * d + need * need))
                    n = pcbnew.VECTOR2I(int(o.x + dx * step), int(o.y + dy * step))
                    if step <= mm(0.45) and _via_clear(b, mv, n) and not any(
                            x is not mv and x is not st and math.hypot(x.GetPosition().x - n.x, x.GetPosition().y - n.y)
                            < mm(0.5) + (x.GetDrill() + mv.GetDrill()) / 2 for x in vias):
                        break
                else:
                    continue
                break
            else:
                print(f"  tidy: via pair at {MM(a.x):.2f}, {MM(a.y):.2f} left as it is (no room to push)")
                continue
            for t in b.GetTracks():
                if t.Type() != pcbnew.PCB_VIA_T and t.GetNetname() == mv.GetNetname():
                    if t.GetStart() == o:
                        t.SetStart(n)
                    if t.GetEnd() == o:
                        t.SetEnd(n)
            mv.SetPosition(n)
            pushed += 1
    print(f"  tidy: {removed} loose stubs and vias removed, {pushed} vias pushed apart")
    return removed, pushed


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    name = args[0]
    if "--tidy" in sys.argv:                        # on a routed board: only the tidy pass
        pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
        b = pcbnew.LoadBoard(str(pcb))
        if name == "hub-conn":                      # boards routed before the port VBUS bar started at its first via
            c = Cu(b)
            for f in list(c.fps.values()):
                if "MODULE PORT" in f.GetValue():
                    px = MM(f.GetPosition().x)
                    have = any(t.GetLayer() == I2 and t.GetNetname().endswith(f"VBUS_{f.GetValue()[-1]}") and abs(MM(t.GetStart().y) - 134.6) < 0.01
                               for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T)
                    spots = [pcbnew.VECTOR2I(mm(px + 6.6), mm(134.6 + i * 0.1)) for i in range(13)]
                    if not have and all(_via_clear(b, "/" + f"VBUS_{f.GetValue()[-1]}", q, mm(0.5)) for q in spots):
                        c.track(f"VBUS_{f.GetValue()[-1]}", [(px + 6.6, 134.6), (px + 6.6, 135.8)], 1.0, I2)
        tidy(b)
        pcbnew.SaveBoard(str(pcb), b)
        subprocess.run([CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o", str(ROOT / "build" / "kicad-check" / f"{name}-fill.rpt"), str(pcb)], capture_output=True)
        sys.stdout.flush()
        os._exit(0)
    if "--through-vias" in sys.argv:                # on a routed board: vias marked "buried" (F to B) become through vias
        pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
        b = pcbnew.LoadBoard(str(pcb))
        n = 0
        for v in b.GetTracks():
            if v.Type() == pcbnew.PCB_VIA_T and v.GetViaType() != pcbnew.VIATYPE_THROUGH:
                if (v.TopLayer(), v.BottomLayer()) != (F, B):
                    sys.exit(f"{name}: a via does not span F to B, not touched")
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
                n += 1
        pcbnew.SaveBoard(str(pcb), b)
        subprocess.run([CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o", str(ROOT / "build" / "kicad-check" / f"{name}-fill.rpt"), str(pcb)], capture_output=True)
        print(f"{name}: {n} vias set to through")
        sys.stdout.flush()
        os._exit(0)
    if "--power-areas" in sys.argv:                 # on a routed board: only the power areas and their vias
        pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
        b = pcbnew.LoadBoard(str(pcb))
        print(f"{name}: {add_areas(Cu(b), name)} power areas and vias added")
        pcbnew.SaveBoard(str(pcb), b)
        subprocess.run([CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o", str(ROOT / "build" / "kicad-check" / f"{name}-fill.rpt"), str(pcb)], capture_output=True)
        sys.stdout.flush()
        os._exit(0)
    if "--reoutline" in sys.argv:                   # routed hub-conn: the outline of hub_geom.py, copper untouched
        import pcb_keys as pk
        import pcb_hub as ph
        g = ph.g
        pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
        b = pcbnew.LoadBoard(str(pcb))
        x0, y0 = ph.K(-g.CONN_X, g.CONN_REAR)       # the four edge lines are moved in place (removing drawings from a
        x1, y1 = ph.K(g.CONN_X, g.CONN_FRONT)       # loaded board made the next GetFootprints() crash)
        box = b.GetBoardEdgesBoundingBox()
        cx, cy = MM(box.GetCenter().x), MM(box.GetCenter().y)
        for d in b.GetDrawings():
            if d.GetLayer() == pcbnew.Edge_Cuts:
                (sx, sy), (ex, ey) = ((MM(q.x), MM(q.y)) for q in (d.GetStart(), d.GetEnd()))
                d.SetStart(pcbnew.VECTOR2I(mm(x0 if sx < cx else x1), mm(y0 if sy < cy else y1)))
                d.SetEnd(pcbnew.VECTOR2I(mm(x0 if ex < cx else x1), mm(y0 if ey < cy else y1)))
        old = (MM(box.GetLeft()), MM(box.GetTop()), MM(box.GetRight()), MM(box.GetBottom()))
        pcbnew.SaveBoard(str(pcb), b)
        # the four GND zones keep their settings; only their rectangles grow (remaking them with gnd_pours() on a
        # loaded board failed in the Python bindings). Corner by corner, in the zone outlines only.
        text = pcb.read_text()
        new = (x0 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.05)
        num = lambda v: f"{v:.4f}".rstrip("0").rstrip(".")
        def grow(m):
            pts = re.findall(r"\(xy ([-\d.]+) ([-\d.]+)\)", m.group(0))
            if len(pts) != 4 or any(min(abs(float(x) - old[0]), abs(float(x) - old[2])) > 0.01 or min(abs(float(y) - old[1]), abs(float(y) - old[3])) > 0.01 for x, y in pts):
                return m.group(0)
            out = m.group(0)
            for x, y in pts:
                nx = new[0] if abs(float(x) - old[0]) < 0.01 else new[2]
                ny = new[1] if abs(float(y) - old[1]) < 0.01 else new[3]
                out = out.replace(f"(xy {x} {y})", f"(xy {num(nx)} {num(ny)})", 1)
            return out
        text, n = re.subn(r"\(polygon\s*\(pts[^()]*(?:\(xy [-\d.]+ [-\d.]+\)\s*)+\)\s*\)", grow, text)
        pcb.write_text(text)
        subprocess.run([CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o", str(ROOT / "build" / "kicad-check" / f"{name}-fill.rpt"), str(pcb)], capture_output=True)
        print(f"{name}: outline {2 * g.CONN_X:.0f} x {g.CONN_REAR - g.CONN_FRONT:.0f} mm, pours remade")
        sys.stdout.flush()
        os._exit(0)
    if "--finish" in sys.argv:                      # on a routed board: only the finishing pass
        pcb = Path(os.environ.get("HUB_PCB", ROOT / "hardware" / name / f"{name}.kicad_pcb"))
        b = pcbnew.LoadBoard(str(pcb))
        fill = [CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o", str(ROOT / "build" / "kicad-check" / f"{name}-fill.rpt"), str(pcb)]
        for _ in range(5):
            n = drop_violators(b, pcb, name) + finish(b, pcb, name)
            if not n:
                break
            pcbnew.SaveBoard(str(pcb), b)
            subprocess.run(fill, capture_output=True)
        sys.stdout.flush()
        os._exit(0)
    passes = next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--passes"), "30")
    pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
    b = pcbnew.LoadBoard(str(pcb))
    if len(b.GetTracks()):
        sys.exit(f"{pcb.name} already has tracks; re-run tools/pcb_hub.py (pod boards: pcb_pod.py) --force {name} first")
    four = name in ("hub-conn", "pod", "pod-power")
    if name == "hub-core":
        print(f"{name}: {core_copper(b)} scripted segments and vias")
        sys.argv.append("--no-route")               # only the pours are left to do
    if name == "chain-cap":
        print(f"{name}: {cap_copper(b)} scripted segments")
        pcbnew.SaveBoard(str(pcb), b)
        sys.stdout.flush()
        os._exit(0)
    if four:
        copper = {"hub-conn": hub_conn_copper,
                  "pod": pod_copper, "pod-power": pod_power_copper}[name]
        print(f"{name}: {copper(b)} scripted segments and vias")
        if name == "pod-power":                     # the cut-away front-east corner (pcb_pod.NOTCH): the router, the via
            e = b.GetBoardEdgesBoundingBox()        # pass and the finishing pass know the outline only as a rectangle
            keep_out(b, mm(132.5 - 0.35), mm(115.4 - 0.35), e.GetRight() + mm(1), e.GetBottom() + mm(1), "EDGE_notch")
            keep_out(b, e.GetLeft() - mm(1), mm(109.0 - 0.35), mm(104.0 + 0.35), e.GetBottom() + mm(1), "EDGE_notch_w")
        if name == "pod":                           # user, 2026-11-14 (review item 5): no copper of any kind beside the
            e = b.GetBoardEdgesBoundingBox()        # antenna along the rear edge, from the USB-C shell's lug to the east edge
            keep_out(b, mm(100 + ANT_BAND_A), e.GetTop() - mm(1), e.GetRight() + mm(1), e.GetTop() + mm(ANT_BAND_T), "ANT_band", fills=True)
        gnd_vias(b)                                 # before the router, so that it leaves them their room
        router_fences(b, name)
    cut = []
    if "--no-route" not in sys.argv:
        cut = split_at_arrays(b) if name == "hub-conn" else []
        freeroute(b, name, passes, drop_gnd=four)   # (a second run from its own result starts over: no gain)
    on_plane = [t for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == I1]
    if on_plane:
        print(f"WARNING {len(on_plane)} tracks on the GND plane layer")
    for z in [z for z in b.Zones() if z.GetZoneName().startswith("RT_")]:
        b.Remove(z)                                 # only for the router; KiCad's own hole rules take over
    for v in b.GetTracks():                         # imported vias take the net class drill: 0.4 mm in a 0.6 mm via
        if v.Type() == pcbnew.PCB_VIA_T and not v.IsLocked() and v.GetWidth(F) < mm(0.7):
            v.SetDrill(mm(0.3))
    if four:                                        # review: with inner 1 taken out of the router's input its vias come back
        for v in b.GetTracks():                     # marked as buried (F to B); the older 4-layer boards still carry that mark
            if v.Type() == pcbnew.PCB_VIA_T:
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
    thin = [t for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetWidth() < mm(0.15)]
    for t in thin:                                  # the router necks a few stubs down below the board's minimum
        t.SetWidth(mm(0.15))
    missed = []
    if four:
        missed = gnd_vias(b)                        # pads that had no room before
        gnd_pours(b, (F, I1, I2, B))
        add_areas(Cu(b), name)
    else:
        gnd_pours(b, (F, B))
        add_areas(Cu(b), name)
    fill = [CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o", str(ROOT / "build" / "kicad-check" / f"{name}-fill.rpt"), str(pcb)]
    pcbnew.SaveBoard(str(pcb), b)
    subprocess.run(fill, capture_output=True)
    for _ in range(5 if four and "--no-route" not in sys.argv else 0):      # what the autorouter left open or got wrong
        dropped = drop_violators(b, pcb, name)
        if dropped:
            pcbnew.SaveBoard(str(pcb), b)
            subprocess.run(fill, capture_output=True)
        closed = finish(b, pcb, name, missed)
        if closed:
            pcbnew.SaveBoard(str(pcb), b)
            subprocess.run(fill, capture_output=True)
        if not dropped and not closed:
            break
    if cut:                                         # only now: what the autorouter left open on a cut net was closed by
        merge_at_arrays(b, cut)                     # finish() inside that half (joined earlier, MOSI_B's A11 went round its array)
        pcbnew.SaveBoard(str(pcb), b)
        subprocess.run(fill, capture_output=True)
    if four and "--no-route" not in sys.argv:
        tidy(b)
        pcbnew.SaveBoard(str(pcb), b)
        subprocess.run(fill, capture_output=True)
        if finish(b, pcb, name):                    # tidy takes a via that lands in the middle of a wide trunk for a loose one
            pcbnew.SaveBoard(str(pcb), b)           # (M2 session 9: PACK3 at D18, three tries in five): draw such a link again
            subprocess.run(fill, capture_output=True)
    if name == "pod" and "--no-route" not in sys.argv and corner_vias(b):
        pcbnew.SaveBoard(str(pcb), b)
        subprocess.run(fill, capture_output=True)
    print(f"{name}: {len(b.GetTracks())} segments and vias in all")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
