#!/usr/bin/env python3
"""Board-to-board header audit (spec §6 "Board interconnect", §16 "every net matches end to end").

Reads the PARTS tables of the sch_*.py scripts (the schematics' source of truth) and checks:
  1. every JST GH header is either mated to its partner or listed as pending (rev 9 key boards not drawn yet);
  2. mated headers agree pin for pin, through an explicit per-pair net alias table;
  3. mated headers share footprint pin count and MPN;
  4. end-reversal: pin k faces pin N+1-k. A power pin may only face its own net; GND facing a signal is an
     error unless allowlisted with its reason (spec §6 table);
  5. every power net has >= 2 contacts, and every non-GND net on >= 2 contacts is a power net;
  6. pin counts are unique per header type (the battery pair shares 4 by design).
  7. hub port wire plan (added 2026-12-16): every hub receptacle pin (sch_hub.RECEPTACLE_HUB), through the cable's
     crossing, meets the module-side net the plan names (sch_keys.RECEPTACLE), and the board at the far end really
     has it: wired `left` and `right` on their own receptacle J4, through its series resistors (CS_CONN-1k-CS, INT_CONN-1k-INT,
     MISO_CONN-150-MISO, CC1 / CC2 5.1k to GND); `numpad` still through port-module J1 (until its
     merge session). The pod on a key board's bay header: J1 of left and of right, and the pod's J1, all equal sch_keys.BAY.
     Reads the schematics on disk through kicad-cli, like sch_keys.py --verify.

Run with the venv python (the scripts import kicad-sch-api): ../.venv/bin/python check_interconnect.py
"""

import importlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Rev 9: only the boards still in hardware/. Archived rev 8 boards (archive/rev8/) are not read.
BOARDS = ["dial"]

POWER = {
    "dial": set(),
}

# (board, ref), (board, ref), {net on the second board: net on the first}
MATES = []

# mate lives on a rev 9 key board that has no schematic yet (roadmap M1)
PENDING = {
    ("dial", "J901"): "right key board J_DIAL",
}

# (board, ref, net that faces GND when reversed): why it is harmless
GND_SIGNAL_OK = {}

SHARED_COUNT = {"J_BAT_A", "J_BAT_B", "J_BAT"}


def load():
    headers = {}
    for board in BOARDS:
        mod = importlib.import_module(f"sch_{board}")
        for ref, _sym, value, fp, _pos, pins, fields in mod.PARTS:
            if "JST_GH" not in fp:
                continue
            n = int(re.search(r"_1x(\d+)-", fp).group(1))
            nets = {int(k): v for k, v in pins.items()}
            if sorted(nets) != list(range(1, n + 1)):
                raise SystemExit(f"{board} {ref}: pins {sorted(nets)} do not cover 1..{n} of {fp}")
            headers[(board, ref)] = {"name": value, "n": n, "fp": fp, "mpn": fields.get("MPN"), "nets": nets}
    return headers


def cls(board, net):
    if net == "GND":
        return "gnd"
    return "power" if net in POWER[board] else "signal"


# hub receptacle net base -> (net at the module receptacle, series part value, net behind it); cable pins: the four
# high-speed pairs cross (sch_hub.cross_checks), every other pin meets the same pin name
WIRE_PLAN = {"SCK": ("SCK", None, None), "MOSI": ("MOSI", None, None), "MISO": ("MISO_CONN", "150", "MISO"),
             "CSO": ("CS_CONN", "1k", "CS"), "INTO": ("INT_CONN", "1k", "INT"), "LEDO": ("LED_DIN", None, None),
             "VBUS": ("+5V", None, None), "CC1": ("CC1", "5.1k", "GND"), "CC2": ("CC2", "5.1k", "GND")}
CABLE = {"A2": "B11", "B2": "A11", "A3": "B10", "B3": "A10", "B11": "A2", "A11": "B2", "B10": "A3", "A10": "B3"}
# board -> receptacle ref; numpad moves to its own board when its merge session is done
PORTS = {"left": "J4", "right": "J4", "numpad": "J1"}
PORT_SCH = {"left": "left", "right": "right", "numpad": "port-module"}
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
        sch = HW / PORT_SCH[board] / f"{PORT_SCH[board]}.kicad_sch"
        comps, net_of, nodes = sch_keys.read_netlist(sch)
        chk = sch_keys.Checker(f"{board} (port {ref} on {PORT_SCH[board]})", comps, net_of, nodes)
        if board in ("left", "right"):     # the pod's socket meets the bay header J1 pin for pin
            chk.eq("bay header J1 (pod socket)", {p: net_of.get(("J1", str(p))) for p in want_bay}, want_bay)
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
    headers = load()
    errors, notes = [], []
    err = errors.append
    port_checks(err, notes)

    mated = set()
    for a, b, alias in MATES:
        mated |= {a, b}
        ha, hb = headers[a], headers[b]
        tag = f"{a[0]} {a[1]} ({ha['name']}) <-> {b[0]} {b[1]} ({hb['name']})"
        if ha["n"] != hb["n"]:
            err(f"{tag}: {ha['n']} vs {hb['n']} pins")
            continue
        if ha["mpn"] != hb["mpn"]:
            err(f"{tag}: MPN {ha['mpn']} vs {hb['mpn']}")
        unused = set(alias) - set(hb["nets"].values())
        if unused:
            err(f"{tag}: alias for nets not on the header {sorted(unused)}")
        for k in range(1, ha["n"] + 1):
            na, nb = ha["nets"][k], hb["nets"][k]
            if na != alias.get(nb, nb):
                err(f"{tag}: pin {k} {na} vs {nb}")
            if cls(a[0], na) != cls(b[0], nb):
                err(f"{tag}: pin {k} class {cls(a[0], na)} vs {cls(b[0], nb)}")
        notes.append(f"ok  {tag}: {ha['n']} pins")

    for key, h in sorted(headers.items()):
        if key in mated and key in PENDING:
            err(f"{key}: both mated and pending")
        elif key not in mated and key not in PENDING:
            err(f"{key[0]} {key[1]} ({h['name']}): no mate and not pending")
        elif key in PENDING:
            notes.append(f"--  {key[0]} {key[1]} ({h['name']}): mate pending on {PENDING[key]}")

    for (board, ref), h in sorted(headers.items()):
        tag = f"{board} {ref} ({h['name']})"
        n, nets = h["n"], h["nets"]
        for k in range(1, n // 2 + 1):
            p, q = nets[k], nets[n + 1 - k]
            if p == q:
                continue
            cp, cq = cls(board, p), cls(board, q)
            if "power" in (cp, cq):
                err(f"{tag} reversed: pin {k} {p} faces pin {n + 1 - k} {q}")
            elif {cp, cq} == {"gnd", "signal"}:
                sig = p if cp == "signal" else q
                if (board, ref, sig) in GND_SIGNAL_OK:
                    notes.append(f"ok  {tag} reversed: {sig} faces GND ({GND_SIGNAL_OK[(board, ref, sig)]})")
                else:
                    err(f"{tag} reversed: signal {sig} faces GND (pins {k}/{n + 1 - k})")
        counts = {}
        for net in nets.values():
            counts[net] = counts.get(net, 0) + 1
        for net, c in counts.items():
            if cls(board, net) == "power" and c < 2:
                err(f"{tag}: power net {net} on {c} contact")
            if cls(board, net) == "signal" and c > 1:
                err(f"{tag}: {net} on {c} contacts but not in POWER[{board!r}]")

    by_count = {}
    for (board, ref), h in sorted(headers.items()):
        name = "J_BAT" if h["name"] in SHARED_COUNT else h["name"]
        prev = by_count.setdefault(h["n"], name)
        if prev != name:
            err(f"{board} {ref} ({h['name']}): {h['n']} pins also used by {prev}")

    for p in POWER:
        seen = {net for (board, _ref), h in headers.items() if board == p for net in h["nets"].values()}
        for net in sorted(POWER[p] - seen):
            err(f"POWER[{p!r}] lists {net}, which is on no header")

    for line in notes:
        print(line)
    for line in errors:
        print(f"ERR {line}")
    print(f"interconnect: {len(headers)} headers, {len(MATES)} mated pairs, {len(PENDING)} pending, "
          f"{len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
