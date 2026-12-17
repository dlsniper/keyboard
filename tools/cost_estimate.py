#!/usr/bin/env python3
"""Cost estimate of the first order at JLCPCB (an estimate, not a quote). Run after tools/fab.py:

    python3 tools/cost_estimate.py

Where the numbers come from:
 - assembly fees: jlcpcb.com/help/article/pcb-assembly-price and jlcpcb.com/capabilities/pcb-assembly-capabilities, read again at the
   source 2026-12-17 (PCB order session 8), with the part pages; no fee is listed there for rails added by JLCPCB;
 - the service of each design (Standard or Economic) is tools/fab.py's SERVICE table; X-ray fee: only the Raytac MDBT50Q-P1MV2
   on pod says "X-ray Inspection Required" (part pages of every IC, module, connector and inductor, 2026-12-17), USD 1.64 a piece;
 - parts: the KiCad MCP's copy of JLCPCB's catalogue of 2026-11-24 (parts not in it: GUESS below);
 - bare boards, shipping, hand parts: my own assumptions, marked as such; JLCPCB publishes no price list for them.
Not in it: switches, keycaps, cells, cables, filament. PCBWay publishes no prices, so there is no figure for it.
"""
import csv
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fab import SERVICE        # tools/fab.py has a main guard; importing it only checks its own tables

ROOT = Path(__file__).resolve().parent.parent
FAB = ROOT / "build" / "fab"
DB = Path.home() / "Library/Application Support/kicad-mcp/jlcpcb_parts.db"
EUR = 1.15              # USD per EUR, assumed
VAT = 1.21              # Romania, on boards, parts and shipping
LOSS = 1.15             # parts JLCPCB buys on top (reels, rejects), assumed
ASSEMBLED = {"left-numpad": ("left", "numpad"), "right": ("right",), "hub-conn": ("hub-conn",), "pod": ("pod",), "pod-power": ("pod-power",)}
N = 2                   # sets assembled of each
XRAY = {"pod": 1.64 * N}  # USD, 1 - 10 pieces, in either service
# bare boards, 5 pieces, USD: (low, likely, high), my assumptions (size, layers, finish, white mask; green on pod-power)
BOARDS = {"left-numpad": (30, 45, 80), "right": (25, 35, 60), "hub-conn": (45, 75, 110), "pod": (15, 25, 40), "pod-power": (15, 25, 40),
          "hub-core": (4, 6, 15), "battery": (12, 20, 30), "chain-cap": (3, 5, 10)}
KEYBOARD = {"left-numpad": 0.0442, "right": 0.0410}     # m2 a piece; JLCPCB may charge USD 16.41 + 49.25 / m2 for keyboard boards
SHIPPING = (35, 50, 70)                                  # USD
HAND = (75, 100, 130)                                    # EUR with VAT: Pico 2 W, headers, holder, riser, spring pins (parts-by-supplier.md 3 - 5)
# by words in the MPN or value: LCSC number
LCSC = {"B5819W": "C8598", "Hotswap": "C49352235", "USB4105": "C3020560", "TYPE-C 24P": "C456013", "TPS3840PL40": "C20345975", "DMN63D8": "C211422",
        "TPS552892": "C22375748", "TPS629210": "C2887322", "MSMF150": "C78695", "TVS0500": "C609571", "TVS2200": "C523793", "SMF4L9": "C1849729",
        "BAT54C": "C37704", "AO3401A": "C15127", "BZT52C10": "C19077408", "CSD25402": "C111356", "TPS25810": "C473913", "74LVC125A": "C6057",
        "TPD4E1U06": "C124691", "TPS3700": "C33002", "TPS630701": "C2876599", "TPS2553": "C55266", "AHCT1G125": "C7484", "USBLC6": "C7519",
        "AP2112K": "C51118", "2R2MT": "C408335", "1R5MT": "C408334", "SM06B-GHS": "C133065", "TPS25942": "C181295", "PTS647": "C2689502"}
# not in the catalogue copy or generic: USD a piece, assumed; (price, is it an extended part)
GUESS = {"SK6812": (0.12, 1), "MDBT50Q": (9.0, 1), "XAL7070": (3.0, 1), "PMEG045": (0.5, 1), "BM06B": (0.4, 1), "SMF6.0A": (0.05, 0), "74AHCT125": (0.2, 1),
         "220 uF": (0.5, 1), "32.768": (0.2, 1), "polymer": (0.3, 1)}


def price(row, qty, con):
    text = f"{row['MPN']} {row['Comment']} {row['Footprint']}"
    for k, c in LCSC.items():
        if k in text:
            lib, pj = con.execute("select library_type, price_json from components where lcsc=?", (c,)).fetchone()
            p = [b["price"] for b in json.loads(pj) if b["qty"] <= qty] or [json.loads(pj)[0]["price"]]
            return p[-1], lib == "Extended"
    for k, v in GUESS.items():
        if k in text:
            return v
    if "Capacitor" in row["Footprint"]:
        return (0.25 if "1210" in row["Footprint"] or "1206" in row["Footprint"] else 0.03), False
    if "Resistor" in row["Footprint"] or "LED_0603" in row["Footprint"]:
        return 0.01, False
    raise SystemExit(f"no price for {text}")


def kind(row):
    """What the assembler loads once: the same part on several BOM lines counts once."""
    text = f"{row['MPN']} {row['Comment']} {row['Footprint']}"
    return next((k for k in LCSC if k in text), (row["MPN"], row["Comment"], row["Footprint"]))


def main():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    total = {"boards": [0, 0, 0], "fees": 0.0, "parts": 0.0}
    print("| Upload | Bare boards (assumed) | Assembly fees | Kinds | Parts | Parts placed |\n| --- | --- | --- | --- | --- | --- |")
    fees_of = {}
    other = {}      # name: fees in the other service
    for name, b in BOARDS.items():
        total["boards"] = [x + y for x, y in zip(total["boards"], b)]
        if name not in ASSEMBLED:
            print(f"| {name} | USD {b[1]} | - | - | - | - |")
            continue
        kinds, qty, rowof = set(), {}, {}
        for src in ASSEMBLED[name]:
            for r in csv.DictReader((FAB / src / f"{src}-bom.csv").open()):
                k = kind(r)
                kinds.add(k)
                qty[k] = qty.get(k, 0) + int(r["Qty"]) * N
                rowof[k] = r
        parts = sum(price(rowof[k], q, con)[0] * q for k, q in qty.items()) * LOSS
        placed = sum(qty.values())
        ext = sum(1 for k in kinds if price(rowof[k], 1, con)[1])
        d = len(ASSEMBLED[name])
        joints = 0.0016 * 4 * placed                            # about 4 joints a part
        std = 25.56 * d + 8.21 + 1.53 * len(kinds) + joints + 3.58 + 0.45 + 0.50 + XRAY.get(name, 0)
        eco = 8.18 * d + 1.53 + 3.07 * ext + joints + 3.58 + 0.45 + XRAY.get(name, 0)
        fees, other[name] = (std, eco) if SERVICE[name] == "Standard" else (eco, std)
        apart = sum(25.56 + 8.21 + 1.53 * len({kind(r) for r in csv.DictReader((FAB / s / f"{s}-bom.csv").open())}) + 4.53 for s in ASSEMBLED[name]) + joints
        fees_of[name] = fees
        total["fees"] += fees
        total["parts"] += parts
        print(f"| {name} | USD {b[1]} | USD {fees:.0f}{f' (two orders: {apart:.0f})' if d > 1 else ''} | {len(kinds)} ({ext} extended) | USD {parts:.0f} | {placed} |")
    f, p = total["fees"], total["parts"]
    print(f"\nfees USD {f:.0f}, parts USD {p:.0f}, boards USD {total['boards']}")
    for i, w in enumerate(("low", "likely", "high")):
        usd = total["boards"][i] + f * (1, 1, 1.1)[i] + p * (0.9, 1, 1.25)[i] + SHIPPING[i]
        print(f"{w}: USD {usd:.0f} = EUR {usd / EUR:.0f}, with VAT {usd / EUR * VAT:.0f}, with hand parts {usd / EUR * VAT + HAND[i]:.0f}")
    to_eur = VAT / EUR
    print(f"boards {total['boards'][1] * to_eur:.0f}, fees {f * to_eur:.0f}, parts {p * to_eur:.0f}, shipping {SHIPPING[1] * to_eur:.0f}, hand {HAND[1]} (EUR with VAT)")
    kb = sum(16.41 + 49.25 * a * 5 for a in KEYBOARD.values())
    ns = sum(1 for s in SERVICE.values() if s == "Standard")
    print(f"possible extra: keyboard boards USD {kb:.0f} = EUR {kb * to_eur:.0f}; fixtures (Standard only) USD 16.42 x {ns} = EUR {16.42 * ns * to_eur:.0f}")
    # pod-power is Economic (green mask), the rest Standard (user, 2026-12-17); Economic's oven (255 +/- 5 C) is why pod stays in Standard
    print(f"pod-power in Economic USD {fees_of['pod-power']:.0f} (chosen), in Standard {other['pod-power']:.0f}: saves USD {other['pod-power'] - fees_of['pod-power']:.0f} = EUR {(other['pod-power'] - fees_of['pod-power']) * to_eur:.0f}; "
          f"pod in Economic would be USD {other['pod']:.0f} against {fees_of['pod']:.0f} in Standard (not chosen: oven temperature), saving USD {fees_of['pod'] - other['pod']:.0f}")


if __name__ == "__main__":
    main()
