#!/usr/bin/env python3
"""Hub port wire plan (spec §6 "Board interconnect", §16 "every net matches end to end").

Items 1-6 (JST GH board-to-board headers: mates, pin for pin, end reversal, power contacts, pin counts) went on
2026-12-17: the dial board, their only subject, was merged into right and no other board has such a header
(the pod's battery leads are checked in sch_pod.py). Item 7 stays (added 2026-12-16): every hub receptacle pin
(sch_hub.RECEPTACLE_HUB), through the cable's crossing, meets the module-side net the plan names (sch_keys.RECEPTACLE),
and the board at the far end really has it: wired `left`, `right` and `numpad` (since 2026-12-17; port-module is gone) on
their own receptacle J4, through its series resistors (CS_CONN-1k-CS, INT_CONN-1k-INT, MISO_CONN-150-MISO, CC1 / CC2
5.1k to GND). The pod on a key board's bay header: J1 of left, right and numpad, and the pod's J1, all equal sch_keys.BAY.
Reads the schematics on disk through kicad-cli, like sch_keys.py --verify.

Run with the venv python (the scripts import kicad-sch-api): ../.venv/bin/python check_interconnect.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# hub receptacle net base -> (net at the module receptacle, series part value, net behind it); cable pins: the four
# high-speed pairs cross (sch_hub.cross_checks), every other pin meets the same pin name
WIRE_PLAN = {"SCK": ("SCK", None, None), "MOSI": ("MOSI", None, None), "MISO": ("MISO_CONN", "150", "MISO"),
             "CSO": ("CS_CONN", "1k", "CS"), "INTO": ("INT_CONN", "1k", "INT"), "LEDO": ("LED_DIN", None, None),
             "VBUS": ("+5V", None, None), "CC1": ("CC1", "5.1k", "GND"), "CC2": ("CC2", "5.1k", "GND")}
CABLE = {"A2": "B11", "B2": "A11", "A3": "B10", "B3": "A10", "B11": "A2", "A11": "B2", "B10": "A3", "A10": "B3"}
# board -> receptacle ref (every key board has the port on board since 2026-12-17; was port-module J1 for numpad)
PORTS = {"left": "J4", "right": "J4", "numpad": "J4"}
HW = Path(__file__).resolve().parent.parent / "hardware"


def port_checks(err, notes):
    """Item 7. A hub pin's net (SCK_{p} ...) has its base before the underscore; GND is checked too."""
    import sch_hub
    import sch_keys
    mod = {pin: net for net, pins in sch_keys.RECEPTACLE.items() for pin in pins}
    for net, pins in sch_hub.RECEPTACLE_HUB.items():
        base = net.split("_")[0]
        for hp in pins:
            want = "GND" if base in ("GND",) else WIRE_PLAN[base][0]
            got = mod.get(CABLE.get(hp, hp))
            if got != want and not (base == "GND" and hp == "SH"):
                err(f"wire plan: hub {hp} {net} meets module pin {CABLE.get(hp, hp)} {got}, want {want}")
    want_bay = {p: v for p, v in sch_keys.BAY.items() if v != "SPARE"}
    for board, ref in PORTS.items():
        sch = HW / board / f"{board}.kicad_sch"
        comps, net_of, nodes = sch_keys.read_netlist(sch)
        chk = sch_keys.Checker(f"{board} (port {ref})", comps, net_of, nodes)
        chk.eq("bay header J1 (pod socket)", {p: net_of.get(("J1", str(p))) for p in want_bay}, want_bay)   # the pod's socket meets it pin for pin
        if ref not in comps:
            err(f"{board}: no receptacle {ref} in {sch.name}")
            for e in chk.errors:
                err(e)
            continue
        for net, pins in sch_keys.RECEPTACLE.items():
            for p in pins:
                chk.eq(f"{ref}.{p}", chk.net(ref, p), net)
        for conn, rv, behind in WIRE_PLAN.values():
            if rv:
                pin = sch_keys.RECEPTACLE[conn][0]
                chk.eq(f"{conn} series part", sorted((v, o) for _r, v, o in chk.partner(ref, pin, "R")), [(rv, behind)])
        for e in chk.errors:
            err(e)
        notes.append(f"{'ok ' if not chk.errors else '-- '} hub port -> {board}: {chk.n} assertions")
    pod = HW / "pod" / "pod.kicad_sch"
    if pod.exists():
        _c, net_of, _n = sch_keys.read_netlist(pod)
        got = {p: net_of.get(("J1", str(p))) for p in want_bay}
        if got != want_bay:
            err(f"pod J1 (socket) vs the key boards' bay header: {got} vs {want_bay}")
        else:
            notes.append("ok  pod J1 (socket) <-> key board bay header J1: same nets, pin for pin")


def main():
    errors, notes = [], []
    port_checks(errors.append, notes)
    for line in notes:
        print(line)
    for line in errors:
        print(f"ERR {line}")
    print(f"interconnect: hub port wire plan, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
