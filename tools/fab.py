#!/usr/bin/env python3
"""Fab outputs for every board (roadmap M2 step 5): Gerbers, drill files, placement file, BOM and fab notes.

    python3 tools/fab.py [board ...]        # default: all boards and panels; output in build/fab/<board>/ (generated, not committed)

Per board: <board>-gerbers.zip (Gerber X2 + Excellon, plated and non-plated holes apart), <board>-cpl.csv
(placement, JLCPCB column names; none for a board without parts), <board>-bom.csv (from the schematic, grouped;
MPN where the schematic has one, no distributor numbers: sourcing is done at the order), fab-notes.txt,
<board>-assembly-top.pdf / -bottom.pdf (fab layer: every reference inside its part; the bottom one mirrored, as seen).
build/fab/README.md sums them up. The table below is the source of what the board files do not say: copper
weights, thickness, how many per keyboard, what to ask the board house. A board with DRC errors, open
connections or a schematic-parity error is not exported.

Panels (user, options UI, 2026-12-17): left and numpad are ordered as ONE design, the panel left-numpad, built and
checked by tools/pcb_panel.py (run with KiCad's python; skipped when its last run passed and nothing it reads changed
since). Its files in build/fab/left-numpad/ are made from the panel's board file (Gerbers, drill, assembly drawings) and
from the two boards' own placement files and BOMs (moved, references prefixed L_ / N_: both boards have an R1). The two
boards are still exported alone: the panel's files come from them, and they are the fallback if a board house refuses
the panel. Asking for a panel exports its boards first.
"""
import csv
import json
import math
import re
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
OUT = ROOT / "build" / "fab"

OZ = {1.0: "1 oz (35 um)", 0.5: "0.5 oz (17.5 um)"}
RULES = "least track / gap 0.15 mm, least via 0.6 / 0.3 mm, copper to board edge 0.3 mm (tools/pcb_keys.py RULES)"
KEY_ASM = ("All SMD parts are on the BOTTOM side (hot-swap sockets, diodes, reverse-mount LEDs through their board "
           "windows, expander, rail switch). The two pin headers go on the TOP side, by hand.")
# Key boards with their own USB-C port (port merge, was the board port-module: left and right 2026-12-16, numpad 2026-12-17)
PORT_ASM = (KEY_ASM.replace("rail switch). The two pin headers", "rail switch, and since the port merge (2026-12-16 / 17) the USB-C receptacle J4, "
                            "the 3.3 V regulator U20, the ESD arrays U21 / U22, the VBUS TVS D1, the Schottky D2 and their passives). "
                            "The two pin headers (J1 bay, always fitted, and J2 spare)") + " J4 is assembled by JLC: its tails are reflowed.")
PORT_NOTES = ["Port merged into the key board (user, 2026-12-16; numpad 2026-12-17): the module-side USB-C port (the board `port-module` until then) sits on this 2-layer board, "
              "lead-free HASL (no ENIG, no inner copper).",
              "Receptacle J4 Shou Han TYPE-C 24P QCHT (JLC C456013, bottom side): 0.4 mm plated holes in 0.65 mm pads (0.125 mm annular ring), "
              "0.5 mm pitch SMD row on HASL: ask the board house (docs/board-house-questions.md).",
              "Hole to hole: 0.40 mm between the receptacle's own 0.4 mm holes (its drawing); no via pair under 0.50 mm.",
              "AP2112K-3.3 (U20, SOT-23-5) feeds +3V3 through the Schottky D2 B5819W, so a pod's 3.3 V on the bay header cannot feed back into it."]
# name: layers, inner copper oz (None for 2 layers), boards per keyboard, assembly, extra notes
BOARDS = {
    "left": (2, None, "1", PORT_ASM, PORT_NOTES),
    "right": (2, None, "1", PORT_ASM + " The dial encoder SW111 (Bourns PEC11R-4215F-S0024, through-hole) is on the TOP side, soldered by hand after assembly (2026-12-17, the dial board is merged into right); U23 (ESD, TPD4E1U06) is a DNP footprint, not fitted.", PORT_NOTES),
    "numpad": (2, None, "1", PORT_ASM, PORT_NOTES),
    "hub-core": (2, None, "1", "Mostly through-hole (Pico sockets, stack connector, spring pins), by hand; SMD parts on the TOP side. No buttons (cost session B): SW1 = a wire link between pads 1 and 2, SW2 and SW3 unfitted. Since the hub-radio merge (2026-12-17): the 2x6 bay header J3 for the radio pod (with its 10 uF C4) is always fitted; the 2x5 expansion header J2 is NOT fitted, holes only (DNP in the schematic).", []),
    "hub-conn": (4, 1.0, "1",
                 "All SMD parts on the TOP side: one-sided assembly. On the BOTTOM side only the 2x8 chain target pads, bare (no part, no paste).",
                 ["Surface finish ENIG (cost session B): the bare target pads on the bottom are spring-pin contacts.",
                  "Inner copper 1 oz (user, 2026-11-14): pack trunks 1.2 mm and the +5V trunk 3 mm on inner 2; inner 1 is an unbroken GND plane.",
                  "Receptacle Shou Han TYPE-C 24P QCHT (JLC C456013): 0.4 mm plated holes in 0.65 mm pads (0.125 mm annular ring): ask the board house.",
                  "TPS552892 (VQFN-HR): 0.25 mm strips at 0.5 mm pitch.",
                  "J1 (Samtec ESQ stack socket, through-hole): by hand from the top, after assembly.",
                  "U15 TPS3840PL36DBVR (SOT-23-5, not in JLC's list): bought in Europe, hand-soldered.",
                  "Host receptacle J2 GCT USB4085 (through-hole, JLC C7095263 extended): by hand; 0.4 mm plated holes in 0.7 mm pads (0.15 mm annular ring), 0.45 mm hole to hole between its pin rows (rule exception in the board file).",
                  "eFuse U TPS25942ARVCR (WQFN-20, 3 x 4 mm, JLC C181295): assembled by JLC; 1 uF 50 V X7R 0805 is CL21B105KBFNNNE (C28323, basic).",
                  "Hole to hole: 0.40 mm between each receptacle's own 0.4 mm holes (its drawing); no via pair under 0.50 mm (measured 2026-11-24)."]),
    "battery": (2, None, "1 per AA module (up to 5)", "Through-hole holder and riser by hand; fuse SMD on the TOP side.",
                ["Surface finish ENIG (cost session B): the bare target pads on the bottom are spring-pin contacts.",
                 "Pack lines 1.5 mm, their vias 1.5 / 0.9 mm."]),
    "chain-cap": (2, None, "1 per AA module (up to 5)", "No SMD parts: riser pins (Samtec DW-08-09-T-D-496) and the spring-pin strip (Preci-Dip 813-S1-016-10-017101), by hand.", []),
    "pod": (4, 0.5, "4 (one per key module, one for the hub)",
            "All SMD parts and the USB-C receptacle (SMD; its four shell legs go through plated slots and are reflowed) on the TOP side; the 2x6 socket J1 on the BOTTOM side, by hand.",
            ["Radio module Raytac MDBT50Q-P1MV2 (printed antenna; cost session D, was the -1MV2 with a chip antenna, same pads): no copper on any layer under its antenna end (rule area in the board file); keep it so in panelisation (no rails with copper along the rear edge).",
             "Receptacle GCT USB4105-GF-A: two 0.65 mm non-plated peg holes 0.175 mm from its outer GND lands, as its drawing asks (rule exception in the board file).",
             "Lead connector J2: genuine JST SM06B-GHS-TB; JLC lists it twice (C19626244, C133065): take the cheaper listing. Series resistors in D+ / D- are 27 R (Raytac's reference circuit; user, 2026-11-23), SCK / MOSI 33 R.",
             "Inner copper 0.5 oz (user, 2026-11-24): +5V is a 0.8 mm trunk on inner 2.",
             "No via pair with holes under 0.50 mm apart (measured 2026-11-24)."]),
    "pod-power": (4, 0.5, "3 (one per key module)",
                  "All parts on the TOP side; the through-hole JST XH and slide switch by hand (user, 2026-11-24).",
                  ["Inner copper 0.5 oz (user, 2026-11-24).",
                   "TPS630701 (VQFN-HR RNM): 0.25 mm lands at 0.5 mm pitch. TPS629210 (SOT-583): 0.5 mm pitch.",
                   "JP1 is left open (6 cells); it is bridged by hand on the numpad's and the left half's boards (4 cells).",
                   "Cost session D: inductors Sunlord MWSA0402S-2R2MT (JLC C408335) and MWSA0402S-1R5MT (C408334); dividers 1 M / 330 k and 1 M / 200 k + 1.5 M (basic / preferred values); 27.4 k stays (the converter's mode table has no basic value).",
                   "Lead connector J2: genuine JST BM06B-GHS-TBT; JLC lists it several times (C20089153, C189892, C495534, ...): take the cheaper listing."]),
    "plate-left": (0, None, "1", "No parts.", []),
    "plate-right": (0, None, "1", "No parts.", []),
    "plate-numpad": (0, None, "1", "No parts.", []),
}
# Cost review (user, 2026-11-15): the board house's fixed fees weigh as much as the parts on a one-off, so:
# BARE = ordered without assembly, the few easy parts soldered by hand; HAND = values left out of the assembler's
# placement file and BOM on an assembled board (bought in Europe and fitted by hand; the footprints stay).
BARE = {"hub-core", "battery", "chain-cap"}
HAND = {"left": ("MCP23S17-E/SO", "TPS22918"), "right": ("MCP23S17-E/SO", "TPS22918"), "numpad": ("MCP23S17-E/SO", "TPS22918"),
        "pod": ("SWD",), "hub-conn": ("STACK (ESQ, socket up)", "TPS3840PL36")}
# Through-hole parts soldered by hand on an assembled board, named by schematic footprint prefix (not by reference):
# left out of the placement file and BOM, listed in the notes as "by hand".
# right's encoder SW111 (footprint keyboard:RotaryEncoder_Bourns_PEC11R; hand soldering, 2026-12-17: dial board merged).
HAND_FP = {"left": ("Connector_PinHeader_2.54mm:",), "right": ("Connector_PinHeader_2.54mm:", "keyboard:RotaryEncoder_Bourns_PEC11R"),
           "numpad": ("Connector_PinHeader_2.54mm:",),
           "pod": ("Connector_PinSocket_2.54mm:PinSocket_2x06",),
           "pod-power": ("Connector_JST:JST_XH", "Button_Switch_THT:"),
           "hub-conn": ("Connector_USB:USB_C_Receptacle_GCT_USB4085",)}
# Copper only, no part at all (bare target pads, test pads): never in the placement file or BOM, on any board.
NO_PART_FP = ("keyboard:PogoTarget_", "TestPoint:TestPoint_Pad")
NO_PART_MPN = ("no part", "bare enig")
# Order options (user, options UI, 2026-11-24, D7): every board ENIG and green; name: (boards ordered, of them assembled).
# Assembled counts (user, options UI, 2026-11-25): 2 of 5 on every assembled design (not chosen: one full keyboard,
# pod 4 / pod-power 3; wired complete with 2 pods). Plates: fallback, not in the order.
# Solder mask white on every board, black silkscreen (user, options UI then "all white", 2026-11-25; was green).
# PCB order session 8 (user, options UI, 2026-12-17): white stays on every design but pod-power, which is green with white
# silkscreen and goes to JLCPCB's Economic assembly. Another colour saves nothing on the key boards (JLCPCB lists the key LED
# SK6812MINI-E, C5149201, as "Standard Only") nor on hub-conn (1 oz inner copper is a special stack-up, Standard only).
# Why pod and pod-power differ: Economic's oven is 255 +/- 5 C (not adjustable), Raytac allows 230 - 255 C peak for pod's radio
# module; Standard is 240 +/- 5 C. Not chosen: both green in Economic, one joint white panel drawn by us, both white in Standard.
# Rails, fiducials and tooling holes on right, hub-conn and pod: added by the board house (not chosen: drawn by us).
FINISH, MASK, SILK = "ENIG", "white", "black"
MASK_OF = {"pod-power": ("green", "white")}      # name: (solder mask, silkscreen), where it is not the default
# JLCPCB's assembly service of every assembled design (PCBWay has no such split)
SERVICE = {"left-numpad": "Standard", "right": "Standard", "hub-conn": "Standard", "pod": "Standard", "pod-power": "Economic"}
# Rails (the break-off frame the assembler's conveyor needs) per design, measured on the board files 2026-12-17
RAILS = {
    "right": "added by the board house, 5 mm, on the rear and the front edge (the two long ones). Milled gap of 2 mm and tabs with break-off holes, "
             "no V-cut (the edges are slanted). Opening of 14 mm in the rear rail in front of the USB-C receptacle J4, whose centre is 13 mm from the "
             "corner at the split side; it stands 0.53 mm past the edge. Tabs on the rear edge from 21 mm after that corner on, on the front edge "
             "between 13 and 221 mm from the split-side corner. No tab on the outer short edge (a signal track runs 0.58 mm inside it).",
    "hub-conn": "added by the board house, 5 mm, only on the two side edges without ports (west and east in the board file). Nothing in front of the "
                "module ports J4 - J6 (front edge) and the host port J2 (rear edge), which stand about 0.5 mm past their edges: no V-cut and no rail "
                "there. Tabs not across the two open slots in each side edge and not within 8 mm of the screw holes H1 - H4.",
    "pod": "added by the board house up to its least size (70 x 70 mm for JLCPCB's Standard assembly), on the west and the east edge (the two long "
           "ones). Milled gap of 2 mm, no V-cut: the USB-C receptacle J3 is on the west edge, its centre 9.3 mm from the antenna edge; opening of 14 mm in the rail in front of it. Tabs on the west edge 17 to 27 mm or 43 to 48 mm from "
           "the antenna edge, on the east edge 33 to 48 mm from it. At the antenna edge (rear, beside the radio module U1) no tab, no copper and no "
           "fiducial, on any layer.",
    "pod-power": "none (JLCPCB's Economic assembly does not need them). Parts stand up to 0.28 mm from the edge (R10); JLCPCB asks for 2.5 mm: in "
                 "docs/board-house-questions.md.",
}
# Cost study (user, options UI, 2026-11-25): lead-free HASL where no spring-pin target pad or fine-pitch part needs a
# flat finish (ENIG stays on battery, hub-conn and every 4-layer board); not chosen: per-key LEDs dropped.
# Wireless was deferred to a second order, then put back into the first order (user, 2026-11-25): SECOND is empty.
HASL = {"left", "right", "numpad", "hub-core", "chain-cap"}
SECOND = set()


def finish(name):
    return "HASL lead-free" if name in HASL else FINISH


def mask(name):
    """(solder mask, silkscreen) of a design."""
    return MASK_OF.get(name, (MASK, SILK))
# Panels: name: the boards on it, one of each (user, options UI, 2026-12-17: left and numpad as one panel, mouse bites,
# drawn by us with tools/pcb_panel.py, frame on all four sides, 5 panels, 2 assembled; board house JLCPCB or PCBWay).
# A board on a panel is ordered only through it; it is still exported alone (the fallback if a board house refuses the panel).
PANELS = {"left-numpad": ("left", "numpad")}
PANEL_OF = {b: p for p, bs in PANELS.items() for b in bs}
KICAD_PY = "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
HASL |= set(PANELS)
ORDER = {"left-numpad": (5, 2), "right": (5, 2),
         "hub-conn": (5, 2), "pod": (5, 2), "pod-power": (5, 2),
         "hub-core": (5, 0), "battery": (5, 0), "chain-cap": (5, 0)}
if {n for n, (_, a) in ORDER.items() if not a} != BARE:
    sys.exit("fab.py: ORDER and BARE disagree")
if set(SERVICE) != {n for n, (_, a) in ORDER.items() if a} or not set(SERVICE) >= set(RAILS) - {"left-numpad"} or not set(MASK_OF) <= set(ORDER):
    sys.exit("fab.py: SERVICE must name exactly the ordered designs with assembly; RAILS and MASK_OF only ordered designs")
if set(ORDER) & set(PANEL_OF) or not set(PANELS) <= set(ORDER) or not set(PANEL_OF) <= set(BOARDS) or set(PANELS) & set(BOARDS):
    sys.exit("fab.py: ORDER, PANELS and BOARDS disagree (a board on a panel is ordered only through the panel)")


def order_txt(name):
    if name in PANEL_OF:
        p = PANEL_OF[name]
        return f"ordered on the panel {p} ({order_txt(p)})"
    if name not in ORDER:
        return "not in the first order (fallback)"
    n, a = ORDER[name]
    what = "panels" if name in PANELS else "boards"
    if name in SECOND:
        return f"second order (wireless, deferred 2026-11-25): {n} {what}, " + (f"{a} assembled" if a else "bare (no assembly)")
    return f"{n} {what}, " + (f"{a} assembled" if a else "bare (no assembly)")
PLATE_NOTE = ["FALLBACK, not in the first order (user, 2026-11-15): the first plates are printed in ASA "
              "(mech/case/build_case.py, part plate-print); this FR4 plate is ordered only if the printed one fails.",
              "Switch plate: FR4, 1.6 mm (user, 2026-11-14), NO COPPER on either side; order as a plain 2-layer board. "
              "Thickness tolerance matters: MX switches clip into 1.5 +/- 0.1 mm.",
              "Cut-outs: 14.0 mm square with 0.5 mm corner radius (routed, not drilled); all holes non-plated."]


def sexp(text):
    """Minimal s-expression reader: nested lists of strings (quotes removed)."""
    stack, cur = [], []
    for m in re.finditer(r'\(|\)|"((?:\\.|[^"\\])*)"|[^\s()]+', text):
        t = m.group(0)
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(m.group(1) if m.group(1) is not None else t)
    return cur


def back_sockets(pcb):
    """Footprints whose SMD pads are all on the other copper side than the footprint's own layer (the kiswitch hot-swap
    sockets: footprint on F.Cu, pads on B.Cu). Returns {ref: (side, dx, dy)}: the side the part is really on, and the
    offset in the placement file's frame (X right, Y up) from the footprint origin to the centre of those SMD pads,
    which is the socket body centre (it matches the footprint's own B.Fab / B.CrtYd body outline to 0.03 mm)."""
    out = {}
    for fp in next(x for x in sexp(pcb.read_text()) if x[0] == "kicad_pcb"):
        if not (isinstance(fp, list) and fp[0] == "footprint"):
            continue
        sub = {k[0]: k for k in fp if isinstance(k, list)}
        ref = next(k[2] for k in fp if isinstance(k, list) and k[0] == "property" and k[1] == "Reference")
        own = "bottom" if sub["layer"][1] == "B.Cu" else "top"
        at = [float(v) for v in sub["at"][1:]]
        rot = at[2] if len(at) > 2 else 0.0
        pads = []
        for k in fp:
            if isinstance(k, list) and k[0] == "pad" and k[2] == "smd":
                lay = next(x for x in k if isinstance(x, list) and x[0] == "layers")[1:]
                pads.append((k, lay))
        sides = {("bottom" if "B.Cu" in lay else "top") for _, lay in pads if "F.Cu" in lay or "B.Cu" in lay}
        if len(sides) != 1 or sides == {own}:
            continue
        xs, ys = [], []
        for k, _ in pads:
            padat = [float(v) for v in next(x for x in k if isinstance(x, list) and x[0] == "at")[1:]]
            w, h = [float(v) for v in next(x for x in k if isinstance(x, list) and x[0] == "size")[1:3]]
            if round(((padat[2] if len(padat) > 2 else rot) - rot) / 90) % 2:
                w, h = h, w
            xs += [padat[0] - w / 2, padat[0] + w / 2]
            ys += [padat[1] - h / 2, padat[1] + h / 2]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        a = math.radians(rot)   # KiCad file angles turn counter-clockwise on screen, Y down
        bx, by = cx * math.cos(a) + cy * math.sin(a), -cx * math.sin(a) + cy * math.cos(a)
        out[ref] = (sides.pop(), bx, -by)
    return out


def part_class(name, value, footprint, mpn):
    """None = a placed part; 'nopart' = copper only; 'hand' = fitted by hand."""
    if footprint.startswith(NO_PART_FP) or mpn.lower().startswith(NO_PART_MPN):
        return "nopart"
    if value in HAND.get(name, ()) or footprint.startswith(HAND_FP.get(name, ("\0",))):
        return "hand"
    return None


def run(*args):
    r = subprocess.run([CLI, *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"kicad-cli {' '.join(map(str, args[:3]))} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def check(name, pcb, work):
    rep = work / "drc.json"
    has_sch = pcb.with_suffix(".kicad_sch").exists()
    subprocess.run([CLI, "pcb", "drc", "--severity-all", "--format", "json", "-o", str(rep)]
                   + (["--schematic-parity"] if has_sch else []) + [str(pcb)], capture_output=True)
    d = json.loads(rep.read_text())
    err = [v for v in d["violations"] if v["severity"] == "error"]
    bad = len(err), len(d.get("unconnected_items", [])), len(d.get("schematic_parity", []))
    rep.unlink()
    return bad, len(d["violations"]) - len(err)


def gerbers(name, pcb, out, layers):
    """<name>-gerbers.zip in out (Gerber X2 + Excellon); returns the bounding box size from the job file."""
    g = out / "gerbers"
    g.mkdir(parents=True)
    cu = {0: [], 2: ["F.Cu", "B.Cu"], 4: ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]}[layers]
    plot = cu + (["F.Paste", "B.Paste"] if layers else []) + ["F.SilkS", "B.SilkS", "F.Mask", "B.Mask", "Edge.Cuts"]
    run("pcb", "export", "gerbers", "--output", str(g) + "/", "--layers", ",".join(plot), "--subtract-soldermask", pcb)
    run("pcb", "export", "drill", "--output", str(g) + "/", "--format", "excellon", "--excellon-units", "mm",
        "--excellon-separate-th", "--drill-origin", "absolute", "--generate-map", "--map-format", "gerberx2", pcb)
    job = json.loads(next(g.glob("*.gbrjob")).read_text())
    size = job["GeneralSpecs"]["Size"]
    files = sorted(p for p in g.iterdir() if p.suffix != ".gbrjob")
    if len([p for p in files if p.suffix.lower() in (".gtl", ".gbl", ".g1", ".g2", ".g3")]) != len(cu):
        sys.exit(f"{name}: expected {len(cu)} copper Gerbers, got {[p.name for p in files]}")
    with zipfile.ZipFile(out / f"{name}-gerbers.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.name)
    shutil.rmtree(g)
    return size


def drawings(name, pcb, out):
    """Assembly drawings: the fab layer names every part inside its outline, also those with no silk reference
    (dense boards hide them; user, 2026-11-24)."""
    for side, more in (("top", ()), ("bottom", ("--mirror",))):
        run("pcb", "export", "pdf", "--output", out / f"{name}-assembly-{side}.pdf", "--layers",
            f"{'F' if side == 'top' else 'B'}.Fab,Edge.Cuts", "--black-and-white", "--mode-single", "--ev", "--scale", "0", *more, pcb)   # --ev: no values, the BOM has them;
        # --scale 0: fitted to the A4 page (at 1:1 the key boards, mirrored, ran off the page: left's bottom drawing was cut; 2026-11-24)


INFO = {}       # what a panel needs from its boards' export in the same run: {board: {"hand": BOM lines fitted by hand}}


def export(name):
    layers, inner, count, assembly, notes = BOARDS[name]
    pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
    out = OUT / name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    (errors, opens, parity), warnings = check(name, pcb, out)
    if errors or opens or parity:
        shutil.rmtree(out)
        return f"{name}: NOT exported: {errors} DRC errors, {opens} unconnected, {parity} parity"
    size = gerbers(name, pcb, out, layers)
    if layers:
        drawings(name, pcb, out)
    # placement, JLCPCB column names
    sides = {}
    if layers:
        pos = out / "pos.csv"
        run("pcb", "export", "pos", "--output", pos, "--format", "csv", "--units", "mm", "--side", "both", "--exclude-dnp", pcb)
        rows = list(csv.DictReader(pos.open()))
        pos.unlink()
        sch = pcb.with_suffix(".kicad_sch")
        # one schematic row per part: the class (placed / hand / no part) is decided from schematic data
        raw = out / "raw.csv"
        run("sch", "export", "bom", "--output", raw, "--fields", "Reference,Value,Footprint,MPN",
            "--labels", "Designator,Value,Footprint,MPN", "--exclude-dnp", sch)
        info = {l[0]: l[1:] for l in list(csv.reader(raw.open()))[1:]}
        raw.unlink()
        flipped = back_sockets(pcb)
        with (out / f"{name}-cpl.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Designator", "Val", "Package", "Mid X", "Mid Y", "Rotation", "Layer"])
            for r in rows:
                val, fpn, mpn = info.get(r["Ref"], (r["Val"], "", ""))
                if part_class(name, val, fpn, mpn):
                    continue
                x, y, side = float(r["PosX"]), float(r["PosY"]), r["Side"]
                if r["Ref"] in flipped:
                    side, dx, dy = flipped[r["Ref"]]
                    x, y = x + dx, y + dy
                w.writerow([r["Ref"], r["Val"], r["Package"], f"{x:.6f}", f"{y:.6f}", r["Rot"], side])
                sides[side] = sides.get(side, 0) + 1
        run("sch", "export", "bom", "--output", out / f"{name}-bom.csv", "--fields", "Reference,Value,Footprint,MPN,Voltage,Dielectric,${QUANTITY}",
            "--labels", "Designator,Comment,Footprint,MPN,Voltage,Dielectric,Qty", "--group-by", "Value,Footprint,MPN,Voltage,Dielectric",
            "--exclude-dnp", sch)
        bom = out / f"{name}-bom.csv"
        lines = list(csv.reader(bom.open()))
        cls = {i: part_class(name, l[1], l[2], l[3]) for i, l in enumerate(lines) if i}
        hand = [lines[i] for i, c in cls.items() if c == "hand"]
        if not {l[1] for l in hand} >= set(HAND.get(name, ())) or \
                any(not any(l[2].startswith(p) for l in hand) for p in HAND_FP.get(name, ())):
            sys.exit(f"{name}: HAND values / footprints not all in the BOM: {HAND.get(name)} {HAND_FP.get(name)}")
        with bom.open("w", newline="") as f:
            csv.writer(f, quoting=csv.QUOTE_ALL).writerows(l for i, l in enumerate(lines) if not cls.get(i))
        INFO[name] = {"hand": hand}
        notes = notes + [f"By hand, not in the placement file or the BOM: {l[0]} ({l[1]}, {l[3] or l[2]})" for l in hand]
        if name in PANEL_OF:
            p = PANEL_OF[name]
            notes = notes + [f"Assembled on the panel {p}: {ORDER[p][1]} of the {ORDER[p][0]} panels. This board's own files are the "
                             "fallback if the board house refuses the panel (then order it alone, as many as the panel)."]
        else:
            notes = notes + (["ORDER BARE (no assembly): all parts are soldered by hand; the placement file and BOM are the hand list."]
                             if name in BARE else [f"Assembly of {ORDER[name][1]} of the {ORDER[name][0]} boards; every assembled board carries a full set of parts."])
    kinds = sum(1 for _ in (out / f"{name}-bom.csv").open()) - 1 if layers else 0
    text = [f"{name}  (keyboard rev 9.1, generated by tools/fab.py)", "",
            f"Boards per keyboard: {count}",
            f"Size: {size['X']:.1f} x {size['Y']:.1f} mm (bounding box)",
            "Material: FR4, 1.6 mm finished thickness",
            f"Copper layers: {layers}" if layers else "Copper layers: none"]
    if layers:
        text += [f"Outer copper: {OZ[1.0]}"] + ([f"INNER COPPER: {OZ[inner]}  (not the board house's default)"] if inner == 1.0 else [f"Inner copper: {OZ[inner]}"] if inner else [])
        text += [f"Design rules: {RULES}",
                 f"Parts: {sum(sides.values())} placed ({', '.join(f'{n} {s}' for s, n in sorted(sides.items())) or 'none'}), {kinds} BOM lines",
                 f"Assembly: {assembly}",
                 "Placement file: KiCad origin and rotations; check every polarised part in the board house's viewer before paying."]
    mk, sk = mask(name)
    text += [f"Order (user, 2026-11-25" + ("; panel 2026-12-17" if name in PANEL_OF else "") + f"): {order_txt(name)}" +
             (f"; surface finish {finish(name)}, solder mask {mk}, {sk} silkscreen." if name in ORDER or name in PANEL_OF else
             f"; if ordered: no finish to choose (no copper), solder mask {mk}.")]
    if name in SERVICE:
        text += [f"Assembly service (user, 2026-12-17): JLCPCB {SERVICE[name]} assembly."]
    if name in RAILS:
        text += [f"Rails: {RAILS[name]}"]
    text += ["", "Notes:"] + [f"- {n}" for n in (PLATE_NOTE if not layers else notes or ["none"])]
    text += ["", f"Checks at export: DRC 0 errors, 0 unconnected" + (", schematic parity 0" if layers else "") + f"; {warnings} warnings."]
    (out / "fab-notes.txt").write_text("\n".join(text) + "\n")
    inner_txt = OZ[inner].split(" (")[0] if inner else "-"
    return (f"| {name} | {count} | {order_txt(name)} | {size['X']:.1f} x {size['Y']:.1f} | {layers or 'none'} | {inner_txt if layers else '-'} | "
            f"{sum(sides.values()) or '-'} | {kinds or '-'} | {warnings} |")

# ---- panels -------------------------------------------------------------------------------------------------------
def build_panel(name):
    """Runs tools/pcb_panel.py (KiCad's python) unless its last run passed and nothing it reads changed since. The mark
    `checks-passed` is written only after a run that passed (here or by tools/all.sh); it is removed before every run,
    and pcb_panel.py writes the panel file before it checks it, so a failed run always leaves the panel stale."""
    d = ROOT / "build" / "panel" / name
    pcb, ok, tool = d / f"{name}.kicad_pcb", d / "checks-passed", ROOT / "tools" / "pcb_panel.py"
    reads = [tool] + [f for b in PANELS[name] for f in (ROOT / "hardware" / b).glob(f"{b}.kicad_*")
                      if f.suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru")]
    made = [pcb, d / "panel.json", d / "drc.json"]
    if ok.exists() and all(f.exists() for f in made) and ok.stat().st_mtime >= max(f.stat().st_mtime for f in reads + made):
        return f"{name}: panel unchanged since its last passed run (tools/pcb_panel.py not run again)"
    ok.unlink(missing_ok=True)
    r = subprocess.run([KICAD_PY, str(tool)], capture_output=True, text=True, cwd=ROOT)
    d.mkdir(parents=True, exist_ok=True)
    (d / "pcb_panel.log").write_text(r.stdout + r.stderr)
    if r.returncode:
        sys.exit(f"{name}: tools/pcb_panel.py FAILED (exit {r.returncode}); nothing exported for the panel. Its output:\n{r.stdout}{r.stderr}")
    ok.touch()
    return f"{name}: tools/pcb_panel.py: {(r.stdout.strip().splitlines() or ['?'])[-1]}"


def refs(text):
    """'C5,C6,CL1-CL3' -> ['C5', 'C6', 'CL1', 'CL2', 'CL3']: kicad-cli writes a run of references as a range."""
    out = []
    for part in text.split(","):
        part = part.strip()
        m = re.fullmatch(r"([A-Za-z_]+)(\d+)-([A-Za-z_]+)(\d+)", part)
        if m and m.group(1) == m.group(3) and int(m.group(2)) < int(m.group(4)):
            out += [f"{m.group(1)}{i}" for i in range(int(m.group(2)), int(m.group(4)) + 1)]
        elif re.fullmatch(r"[A-Za-z_]+\d+", part):
            out.append(part)
        else:
            sys.exit(f"cannot read the reference {part!r} in {text!r}")
    return out


def footprints(pcb):
    """[(reference, x nm, y nm, rotation)] of every footprint in a board file (its own position: the first `at` in it)."""
    out = []
    for blk in pcb.read_text().split("\n\t(footprint ")[1:]:
        ref = re.search(r'\(property "Reference" "([^"]*)"', blk).group(1)
        x, y, r = re.search(r"\(at (-?[\d.]+) (-?[\d.]+)(?: (-?[\d.]+))?\)", blk).groups()
        out.append((ref, round(float(x) * 1e6), round(float(y) * 1e6), float(r or 0)))
    return out


def export_panel(name):
    """The panel's order files from its board file and its boards' own placement files and BOMs (exported just before)."""
    members = PANELS[name]
    bad = [b for b in members if b not in INFO]
    if bad:
        return f"{name}: NOT exported: {', '.join(bad)} not exported in this run"
    print(build_panel(name))
    d = ROOT / "build" / "panel" / name
    pcb, meta = d / f"{name}.kicad_pcb", json.loads((d / "panel.json").read_text())
    drc = json.loads((d / "drc.json").read_text())
    if set(meta["boards"]) != set(members):
        sys.exit(f"{name}: panel.json has {sorted(meta['boards'])}, fab.py's PANELS {members}")
    off = {b: (meta["boards"][b]["dx"], meta["boards"][b]["dy"]) for b in members}      # mm, the board file's frame (Y down)
    pre = {b: meta["boards"][b]["prefix"] for b in members}
    src = (ROOT / "tools" / "pcb_panel.py").read_text()
    rail, mouth = (float(re.search(k, src, re.M).group(1)) for k in (r"^GAP, RAIL = [\d.]+, ([\d.]+)", r"^MOUTH_W = ([\d.]+)"))
    out = OUT / name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    layers = {BOARDS[b][0] for b in members}
    if len(layers) != 1 or any(BOARDS[b][1] for b in members):
        sys.exit(f"{name}: the boards on a panel must have the same copper layers and no inner copper")
    layers = layers.pop()
    size = gerbers(name, pcb, out, layers)
    drawings(name, pcb, out)
    fail = []

    def need(ok, text):
        if not ok:
            fail.append(text)

    # the panel's box: its outer outline is the largest of its own Edge.Cuts polygons (top-level gr_poly; the boards'
    # windows and the milled slots lie inside it), so the box is the least and greatest x / y of all their points
    pts = [(float(x), float(y)) for ln in pcb.read_text().split("\n") if ln.startswith("\t(gr_poly") and '(layer "Edge.Cuts")' in ln
           for x, y in re.findall(r"\(xy (-?[\d.]+) (-?[\d.]+)\)", ln)]
    x0, y0, x1, y1 = min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts)
    # (the Gerber job's size is the box plus the outline's line width, 0.1 mm, as on every board)
    need(abs(x1 - x0 - meta["size"][0]) < 0.001 and abs(y1 - y0 - meta["size"][1]) < 0.001 and
         0 <= size["X"] - (x1 - x0) <= 0.2 and 0 <= size["Y"] - (y1 - y0) <= 0.2,
         f"panel box {x1 - x0:.3f} x {y1 - y0:.3f} mm, panel.json {meta['size']}, Gerber job {size['X']} x {size['Y']}")
    # every footprint of every board is in the panel file where panel.json's offset puts it, turned the same; the rest
    # are the panel's own break-off holes, tooling holes and fiducials
    have = Counter(footprints(pcb))
    for b in members:
        dx, dy = (round(v * 1e6) for v in off[b])
        for ref, x, y, r in footprints(ROOT / "hardware" / b / f"{b}.kicad_pcb"):
            k = (ref, x + dx, y + dy, r)
            need(have[k] > 0, f"{b} {ref}: not in the panel file at its position moved by panel.json's offset")
            have[k] -= 1
    own = Counter(re.match(r"[A-Z]+", k[0]).group(0) for k, n in have.items() for _ in range(n))
    need(set(own) <= {"MB", "TH", "FID"}, f"footprints in the panel file that are neither the boards' nor the panel's own: {own}")
    # placement: the boards' own rows, moved (Y up in the placement file: a part goes to x + dx, y - dy), prefixed
    cpl, placed = [], {}
    for b in members:
        rows = list(csv.reader((OUT / b / f"{b}-cpl.csv").open()))
        head, rows = rows[0], rows[1:]
        placed[b] = len(rows)
        for r in rows:
            cpl.append([pre[b] + r[0], *r[1:3], f"{float(r[3]) + off[b][0]:.6f}", f"{float(r[4]) - off[b][1]:.6f}", *r[5:]])
    with (out / f"{name}-cpl.csv").open("w", newline="") as f:
        csv.writer(f).writerows([head] + cpl)
    sides = Counter(r[6] for r in cpl)
    need(len(cpl) == sum(placed.values()), f"placed parts: panel {len(cpl)}, boards {placed}")
    outside = [r[0] for r in cpl if not (0 <= float(r[3]) - x0 <= x1 - x0 and 0 <= float(r[4]) + y1 <= y1 - y0)]
    need(not outside, f"placements outside the panel's box: {outside[:10]}")
    # BOM: the same part (Comment, Footprint, MPN, Voltage, Dielectric) of both boards on one line
    lines, order = {}, []
    for b in members:
        rows = list(csv.reader((OUT / b / f"{b}-bom.csv").open()))
        bhead, rows = rows[0], rows[1:]
        for r in rows:
            des = refs(r[0])
            need(len(des) == int(r[6]), f"{b} BOM: {r[0]} is {len(des)} parts, Qty {r[6]}")
            key = tuple(r[1:6])
            if key not in lines:
                lines[key] = []
                order.append(key)
            lines[key] += [pre[b] + x for x in des]
    bom = [[",".join(lines[k]), *k, str(len(lines[k]))] for k in order]
    with (out / f"{name}-bom.csv").open("w", newline="") as f:
        csv.writer(f, quoting=csv.QUOTE_ALL).writerows([bhead] + bom)
    in_bom = [x for r in csv.reader((out / f"{name}-bom.csv").open()) if r[0] != "Designator" for x in r[0].split(",")]
    in_cpl = [r[0] for r in cpl]
    need(all(len(r[0].split(",")) == int(r[6]) for r in bom), "panel BOM: Qty is not the number of designators on a line")
    need(len(in_bom) == len(set(in_bom)) and len(in_cpl) == len(set(in_cpl)), "a designator twice in the panel's BOM or placement file")
    need(set(in_bom) == set(in_cpl), f"BOM and placement file differ: only in the BOM {sorted(set(in_bom) - set(in_cpl))[:10]}, "
                                     f"only in the placement file {sorted(set(in_cpl) - set(in_bom))[:10]}")
    if fail:
        shutil.rmtree(out)
        sys.exit(f"{name}: self-checks FAILED, nothing exported for the panel:\n" + "\n".join("  " + t for t in fail))
    # fab notes
    hand = {}
    for b in members:
        for l in INFO[b]["hand"]:
            hand.setdefault((l[1], l[3] or l[2]), []).extend(pre[b] + x for x in refs(l[0]))
    notes = []
    for b in members:
        notes += [n for n in BOARDS[b][4] if n not in notes]
    notes += [f"By hand, not in the placement file or the BOM: {', '.join(v)} ({k[0]}, {k[1]})" for k, v in hand.items()]
    notes += [f"Assembly of {ORDER[name][1]} of the {ORDER[name][0]} panels; every assembled panel carries a full set of parts of " +
              " and ".join(members) + "."]
    asm = []
    for b in members:
        asm += [a for a in [BOARDS[b][3]] if a not in asm]
    one = " + ".join(f"1 {b}" for b in members)
    warnings = sum(1 for v in drc["violations"] if v["severity"] == "warning")
    text = [f"{name}  (keyboard rev 9.1, generated by tools/fab.py)", "",
            f"A PANEL OF {len(members)} DIFFERENT DESIGNS, {one}, made by us (tools/pcb_panel.py): {meta['tabs']} tabs with "
            f"{own['MB']} break-off holes, frame {rail:g} mm on four sides, {own['FID']} fiducials per side, {own['TH']} tooling holes.",
            f"Open {mouth:g} mm wide in front of each USB-C receptacle's mouth: keep it open; do not add another rail. "
            "Deliver in the frame, do not break it apart.",
            f"Panels per keyboard: 1 ({one})",
            f"Size: {size['X']:.1f} x {size['Y']:.1f} mm (bounding box, as on the boards; the panel's outline itself {x1 - x0:.2f} x {y1 - y0:.2f} mm, frame included)",
            "Material: FR4, 1.6 mm finished thickness",
            f"Copper layers: {layers}",
            f"Outer copper: {OZ[1.0]}",
            f"Design rules: {RULES}",
            f"Parts: {len(cpl)} placed ({', '.join(f'{n} {s}' for s, n in sorted(sides.items()))}; " +
            ", ".join(f"{b} {placed[b]}" for b in members) + f"), {len(bom)} BOM lines",
            "References: every designator in the placement file and the BOM carries its board's prefix, " +
            ", ".join(f"{pre[b]} = {b}" for b in members) + " (both boards have an R1, a C1, ...); "
            "the panel's Fab layers say the same beside the boards.",
            f"Assembly: {' '.join(asm)}",
            "Placement file: KiCad origin and rotations; check every polarised part in the board house's viewer before paying.",
            f"Order (user, 2026-11-25; panel 2026-12-17): {order_txt(name)}; surface finish {finish(name)}, solder mask {mask(name)[0]}, {mask(name)[1]} silkscreen.",
            f"Assembly service (user, 2026-12-17): JLCPCB {SERVICE[name]} assembly.",
            "", "Notes:"] + [f"- {n}" for n in notes]
    text += ["", f"Checks at export: tools/pcb_panel.py passed (every copper, mask, paste and silkscreen object and every hole of "
             f"{' and '.join(members)} in the panel, only moved; DRC {len(drc['violations'])} violations, {len(drc['unconnected_items'])} unconnected; "
             f"{warnings} warnings); placed parts = {' + '.join(str(placed[b]) for b in members)}; every designator once in the BOM "
             "and once in the placement file; every placement inside the panel; Qty = designators on each line."]
    (out / "fab-notes.txt").write_text("\n".join(text) + "\n")
    return (f"| {name} | 1 ({one}) | {order_txt(name)} | {size['X']:.1f} x {size['Y']:.1f} | {layers} | - | "
            f"{len(cpl)} | {len(bom)} | {warnings} |")


def main():
    every = list(BOARDS) + list(PANELS)
    names = [a for a in sys.argv[1:] if not a.startswith("-")] or every
    unknown = [n for n in names if n not in every]
    if unknown:
        sys.exit(f"unknown board: {unknown}")
    full = set(names) == set(every)
    for p in PANELS:            # a panel is made from its boards' files of the same run: they go first
        if p in names:
            names = [b for b in PANELS[p] if b not in names] + names
    names = list(dict.fromkeys(n for n in names if n not in PANELS)) + list(dict.fromkeys(n for n in names if n in PANELS))
    OUT.mkdir(parents=True, exist_ok=True)
    rows, failed = {}, []
    for n in names:
        row = export_panel(n) if n in PANELS else export(n)
        if row.startswith("|"):
            rows[n] = row
        else:
            failed.append(row)
        print(row)
    # README table: a panel's row just above its first board's
    table = [rows[n] for b in BOARDS for n in ([PANEL_OF[b]] if b in PANEL_OF and PANELS[PANEL_OF[b]][0] == b else []) + [b] if n in rows]
    uploads = [n for n in ORDER if n in rows]
    # All gerber zips of the ordered designs in one folder for the board house's upload (user, 2026-11-25); plates are a
    # fallback and stay out so they are not ordered by mistake; so are the boards on a panel (ordered through the panel).
    ALL = OUT / "_all"
    if full:
        shutil.rmtree(ALL, ignore_errors=True)
    ALL.mkdir(exist_ok=True)
    for n in names:
        z = OUT / n / f"{n}-gerbers.zip"
        if n in ORDER and z.exists():
            shutil.copy2(z, ALL / z.name)
    if full:
        pan = "; ".join(f"`{p}` = {' + '.join(f'`{b}`' for b in bs)}" for p, bs in PANELS.items())
        (OUT / "README.md").write_text("\n".join(
            ["# Fab outputs, keyboard rev 9.1", "",
             "Generated by `python3 tools/fab.py`; one folder per board with `<board>-gerbers.zip`, `<board>-cpl.csv`,",
             "`<board>-bom.csv`, `fab-notes.txt` and `<board>-assembly-top.pdf` / `-bottom.pdf` (every reference, also those hidden on the silkscreen). All boards: FR4, 1.6 mm, outer copper 1 oz.",
             f"Panels (user, options UI, 2026-12-17): {pan}, one design with the same files, built and checked by `tools/pcb_panel.py`; "
             "references in its placement file and BOM carry the board's prefix (`L_`, `N_`). The boards on a panel are ordered only through it; "
             "their own folders are the fallback if a board house refuses the panel.",
             f"`_all/` holds the gerber zip of every ordered design, one per quote-page upload ({len(uploads)} uploads: {', '.join(uploads)}; "
             f"{sum(1 for n in uploads if ORDER[n][1])} of them assembled), and `all-boards-for-quote.zip` (those designs' folders, this README and the board-house questions: "
             "one file for a quote by email; plates and the boards on a panel left out).",
             f"Order options (user, options UI, 2026-11-24 / 25): surface finish {FINISH}, lead-free HASL on {', '.join(sorted(HASL))}; solder mask {MASK}, {SILK} silkscreen, except " +
             ", ".join(f"`{n}` {m}, {k} silkscreen" for n, (m, k) in MASK_OF.items()) + "; "
             "assembly service (JLCPCB's names; PCBWay has no such split): " + ", ".join(f"`{n}` {v}" for n, v in SERVICE.items()) + "; "
             "rails, fiducials and tooling holes of `right`, `hub-conn` and `pod` added by the board house (fab-notes.txt, line `Rails`); "
             "quantities in the table.", "",
             "| Board | Per keyboard | Order | Size (mm) | Copper layers | Inner copper | Parts | BOM lines | DRC warnings |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"] + table +
            ["", "**Not the board house's defaults:** inner copper 1 oz on `hub-conn` (0.5 oz on `pod` and `pod-power`);",
             "the three plates carry no copper and their 1.6 mm thickness is what the switches clip into",
             "(**fallback only**: the first plates are printed in ASA, `build/case/<module>/<module>-plate-print.stl`).",
             "Key boards: hot-swap sockets are HanElectricity CPG151101S11-2 (JLC C49352235), matrix diodes B5819W (JLC C8598).",
             "Questions to the board house before the order: `docs/board-house-questions.md`."]
            + ["", "Not exported:"] * bool(failed) + failed) + "\n")
        # One file for a quote by email / support ticket (user, 2026-11-25: JLC's quote page takes one design per
        # upload and a zip of several designs is priced as one customer panel, which is not this order).
        with zipfile.ZipFile(ALL / "all-boards-for-quote.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.write(OUT / "README.md", "README.md")
            z.write(ROOT / "docs" / "board-house-questions.md", "board-house-questions.md")
            for n in names:
                if n in ORDER:
                    for f in sorted((OUT / n).iterdir()):
                        z.write(f, f"{n}/{f.name}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
