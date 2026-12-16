#!/usr/bin/env python3
"""Fab outputs for every board (roadmap M2 step 5): Gerbers, drill files, placement file, BOM and fab notes.

    python3 tools/fab.py [board ...]        # default: all; output in build/fab/<board>/ (generated, not committed)

Per board: <board>-gerbers.zip (Gerber X2 + Excellon, plated and non-plated holes apart), <board>-cpl.csv
(placement, JLCPCB column names; none for a board without parts), <board>-bom.csv (from the schematic, grouped;
MPN where the schematic has one, no distributor numbers: sourcing is done at the order), fab-notes.txt,
<board>-assembly-top.pdf / -bottom.pdf (fab layer: every reference inside its part; the bottom one mirrored, as seen).
build/fab/README.md sums them up. The table below is the source of what the board files do not say: copper
weights, thickness, how many per keyboard, what to ask the board house. A board with DRC errors, open
connections or a schematic-parity error is not exported.
"""
import csv
import json
import math
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
OUT = ROOT / "build" / "fab"

OZ = {1.0: "1 oz (35 um)", 0.5: "0.5 oz (17.5 um)"}
RULES = "least track / gap 0.15 mm, least via 0.6 / 0.3 mm, copper to board edge 0.3 mm (tools/pcb_keys.py RULES)"
KEY_ASM = ("All SMD parts are on the BOTTOM side (hot-swap sockets, diodes, reverse-mount LEDs through their board "
           "windows, expander, rail switch). The two pin headers go on the TOP side, by hand.")
# Key boards with their own USB-C port (port merge: left 2026-12-16, right 2026-12-16; numpad still plugs port-module onto the bay header)
PORT_ASM = (KEY_ASM.replace("rail switch). The two pin headers", "rail switch, and since the port merge of 2026-12-16 the USB-C receptacle J4, "
                            "the 3.3 V regulator U20, the ESD arrays U21 / U22, the VBUS TVS D1, the Schottky D2 and their passives). "
                            "The two pin headers (J1 bay, always fitted, and J2 spare)") + " J4 is assembled by JLC: its tails are reflowed.")
PORT_NOTES = ["Port merged into the key board (user, 2026-12-16): the module-side USB-C port of `port-module` sits on this 2-layer board, "
              "lead-free HASL (no ENIG, no inner copper).",
              "Receptacle J4 Shou Han TYPE-C 24P QCHT (JLC C456013, bottom side): 0.4 mm plated holes in 0.65 mm pads (0.125 mm annular ring), "
              "0.5 mm pitch SMD row on HASL: ask the board house (docs/board-house-questions.md).",
              "Hole to hole: 0.40 mm between the receptacle's own 0.4 mm holes (its drawing); no via pair under 0.50 mm.",
              "AP2112K-3.3 (U20, SOT-23-5) feeds +3V3 through the Schottky D2 B5819W, so a pod's 3.3 V on the bay header cannot feed back into it."]
# name: layers, inner copper oz (None for 2 layers), boards per keyboard, assembly, extra notes
BOARDS = {
    "left": (2, None, "1", PORT_ASM, PORT_NOTES),
    "right": (2, None, "1", PORT_ASM + " J3 (dial connector) is on the bottom.", PORT_NOTES),
    "numpad": (2, None, "1", KEY_ASM, []),
    "port-module": (4, 1.0, "1 (numpad only; left and right carry their own port since 2026-12-16)",
                    "SMD parts and the USB-C receptacle (SMD + through-hole pins) on the TOP side; the 2x6 socket J2 on the BOTTOM side, by hand.",
                    ["Inner copper 1 oz (user, 2026-11-14): +5V runs on inner 2.",
                     "Receptacle Shou Han TYPE-C 24P QCHT (JLC C456013): 0.4 mm plated holes in 0.65 mm pads (0.125 mm annular ring): ask the board house.",
                     "Hole to hole: 0.40 mm between the receptacle's own 0.4 mm holes (its drawing); no via pair under 0.50 mm (measured 2026-11-24)."]),
    "hub-core": (2, None, "1", "Mostly through-hole (Pico sockets, stack connector, spring pins), by hand; SMD parts on the TOP side. No buttons (cost session B): SW1 = a wire link between pads 1 and 2, SW2 and SW3 unfitted.", []),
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
    "dial": (2, None, "1", "20 x 35.4 mm (rev 9.1: 1.4 mm longer at the front than the rev 8 board; rev 8 boards do not fit the plate's holes).", []),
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
    "hub-radio": (2, None, "1", "Through-hole only (2x5 socket on the BOTTOM side, 2x6 header on top) and one 0805 capacitor.", []),
    "plate-left": (0, None, "1", "No parts.", []),
    "plate-right": (0, None, "1", "No parts.", []),
    "plate-numpad": (0, None, "1", "No parts.", []),
}
# Cost review (user, 2026-11-15): the board house's fixed fees weigh as much as the parts on a one-off, so:
# BARE = ordered without assembly, the few easy parts soldered by hand; HAND = values left out of the assembler's
# placement file and BOM on an assembled board (bought in Europe and fitted by hand; the footprints stay).
BARE = {"hub-core", "battery", "chain-cap", "dial", "hub-radio"}
HAND = {"left": ("MCP23S17-E/SO", "TPS22918"), "right": ("MCP23S17-E/SO", "TPS22918"), "numpad": ("MCP23S17-E/SO", "TPS22918"),
        "pod": ("SWD",), "hub-conn": ("STACK (ESQ, socket up)", "TPS3840PL36")}
# Through-hole parts soldered by hand on an assembled board, named by schematic footprint prefix (not by reference):
# left out of the placement file and BOM, listed in the notes as "by hand".
HAND_FP = {"left": ("Connector_PinHeader_2.54mm:",), "right": ("Connector_PinHeader_2.54mm:",),
           "numpad": ("Connector_PinHeader_2.54mm:",),
           "port-module": ("Connector_PinSocket_2.54mm:PinSocket_2x06",), "pod": ("Connector_PinSocket_2.54mm:PinSocket_2x06",),
           "pod-power": ("Connector_JST:JST_XH", "Button_Switch_THT:"),
           "hub-conn": ("Connector_USB:USB_C_Receptacle_GCT_USB4085",)}
# Copper only, no part at all (bare target pads, test pads): never in the placement file or BOM, on any board.
NO_PART_FP = ("keyboard:PogoTarget_", "TestPoint:TestPoint_Pad")
NO_PART_MPN = ("no part", "bare enig")
# Order options (user, options UI, 2026-11-24, D7): every board ENIG and green; name: (boards ordered, of them assembled).
# Assembled counts (user, options UI, 2026-11-25): 2 of 5 on every assembled design (not chosen: one full keyboard,
# port-module 3 / pod 4 / pod-power 3; wired complete with 2 pods). Plates: fallback, not in the order.
# Solder mask white on every board, black silkscreen (user, options UI then "all white", 2026-11-25; was green).
FINISH, MASK, SILK = "ENIG", "white", "black"
# Cost study (user, options UI, 2026-11-25): lead-free HASL where no spring-pin target pad or fine-pitch part needs a
# flat finish (ENIG stays on battery, hub-conn and every 4-layer board); not chosen: per-key LEDs dropped.
# Wireless was deferred to a second order, then put back into the first order (user, 2026-11-25): SECOND is empty.
HASL = {"left", "right", "numpad", "hub-core", "dial", "chain-cap"}
SECOND = set()


def finish(name):
    return "HASL lead-free" if name in HASL else FINISH
ORDER = {"left": (5, 2), "right": (5, 2), "numpad": (5, 2), "port-module": (5, 2),
         "hub-conn": (5, 2), "pod": (5, 2), "pod-power": (5, 2),
         "hub-core": (5, 0), "battery": (5, 0), "chain-cap": (5, 0), "dial": (5, 0), "hub-radio": (5, 0)}
if {n for n, (_, a) in ORDER.items() if not a} != BARE:
    sys.exit("fab.py: ORDER and BARE disagree")


def order_txt(name):
    if name not in ORDER:
        return "not in the first order (fallback)"
    n, a = ORDER[name]
    if name in SECOND:
        return f"second order (wireless, deferred 2026-11-25): {n} boards, " + (f"{a} assembled" if a else "bare (no assembly)")
    return f"{n} boards, " + (f"{a} assembled" if a else "bare (no assembly)")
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


def export(name):
    layers, inner, count, assembly, notes = BOARDS[name]
    pcb = ROOT / "hardware" / name / f"{name}.kicad_pcb"
    out = OUT / name
    shutil.rmtree(out, ignore_errors=True)
    g = out / "gerbers"
    g.mkdir(parents=True)
    (errors, opens, parity), warnings = check(name, pcb, out)
    if errors or opens or parity:
        shutil.rmtree(out)
        return f"{name}: NOT exported: {errors} DRC errors, {opens} unconnected, {parity} parity"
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
    if layers:      # assembly drawings: the fab layer names every part inside its outline, also those with no silk reference
        for side, more in (("top", ()), ("bottom", ("--mirror",))):     # (dense boards hide them; user, 2026-11-24)
            run("pcb", "export", "pdf", "--output", out / f"{name}-assembly-{side}.pdf", "--layers",
                f"{'F' if side == 'top' else 'B'}.Fab,Edge.Cuts", "--black-and-white", "--mode-single", "--ev", "--scale", "0", *more, pcb)   # --ev: no values, the BOM has them;
            # --scale 0: fitted to the A4 page (at 1:1 the key boards, mirrored, ran off the page: left's bottom drawing was cut; 2026-11-24)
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
        notes = notes + [f"By hand, not in the placement file or the BOM: {l[0]} ({l[1]}, {l[3] or l[2]})" for l in hand]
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
    text += [f"Order (user, 2026-11-25): {order_txt(name)}" + (f"; surface finish {finish(name)}, solder mask {MASK}, {SILK} silkscreen." if name in ORDER else
             f"; if ordered: no finish to choose (no copper), solder mask {MASK}.")]
    text += ["", "Notes:"] + [f"- {n}" for n in (PLATE_NOTE if not layers else notes or ["none"])]
    text += ["", f"Checks at export: DRC 0 errors, 0 unconnected" + (", schematic parity 0" if layers else "") + f"; {warnings} warnings."]
    (out / "fab-notes.txt").write_text("\n".join(text) + "\n")
    inner_txt = OZ[inner].split(" (")[0] if inner else "-"
    return (f"| {name} | {count} | {order_txt(name)} | {size['X']:.1f} x {size['Y']:.1f} | {layers or 'none'} | {inner_txt if layers else '-'} | "
            f"{sum(sides.values()) or '-'} | {kinds or '-'} | {warnings} |")


def main():
    names = [a for a in sys.argv[1:] if not a.startswith("-")] or list(BOARDS)
    unknown = [n for n in names if n not in BOARDS]
    if unknown:
        sys.exit(f"unknown board: {unknown}")
    OUT.mkdir(parents=True, exist_ok=True)
    rows, failed = [], []
    for n in names:
        row = export(n)
        (rows if row.startswith("|") else failed).append(row)
        print(row)
    # All gerber zips of the ordered boards in one folder for the board house's upload (user, 2026-11-25); plates are a
    # fallback and stay out so they are not ordered by mistake.
    ALL = OUT / "_all"
    if names == list(BOARDS):
        shutil.rmtree(ALL, ignore_errors=True)
    ALL.mkdir(exist_ok=True)
    for n in names:
        z = OUT / n / f"{n}-gerbers.zip"
        if n in ORDER and z.exists():
            shutil.copy2(z, ALL / z.name)
    if names == list(BOARDS):
        (OUT / "README.md").write_text("\n".join(
            ["# Fab outputs, keyboard rev 9.1", "",
             "Generated by `python3 tools/fab.py`; one folder per board with `<board>-gerbers.zip`, `<board>-cpl.csv`,",
             "`<board>-bom.csv`, `fab-notes.txt` and `<board>-assembly-top.pdf` / `-bottom.pdf` (every reference, also those hidden on the silkscreen). All boards: FR4, 1.6 mm, outer copper 1 oz.",
             "`_all/` holds every ordered board's gerber zip (one per quote-page upload) and `all-boards-for-quote.zip` (every ordered board's folder, this README and the board-house questions: one file for a quote by email; plates left out).",
             f"Order options (user, options UI, 2026-11-24 / 25): surface finish {FINISH}, lead-free HASL on {', '.join(sorted(HASL))}; solder mask {MASK}, {SILK} silkscreen; "
             "quantities in the table.", "",
             "| Board | Per keyboard | Order | Size (mm) | Copper layers | Inner copper | Parts | BOM lines | DRC warnings |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"] + rows +
            ["", "**Not the board house's defaults:** inner copper 1 oz on `hub-conn` and `port-module` (0.5 oz on `pod` and `pod-power`);",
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
