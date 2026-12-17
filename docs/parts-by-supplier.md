# Parts by supplier (sourcing session, 2026-11-24)

Rules (user, options UI, 2026-11-24): parts JLC places come from wherever JLC gets them cheapest (LCSC stock, LCSC
pre-order, global sourcing); the user fits the Pico 2 W, socketed and easy parts at home, bought from LCSC in the same
parcel where LCSC lists them; the rest from Mouser Europe and Farnell Romania (ro.farnell.com), whichever has the part
or is cheaper (user, 2026-11-25: use both); the Pico 2 W from Farnell or a Raspberry Pi reseller in Romania.

Stock: JLC's in-stock catalogue of 2026-11-24 (KiCad MCP `download_jlcpcb_database`, cdfer source; file
`~/Library/Application Support/kicad-mcp/jlcpcb_parts.db`). Prices: none quoted here; check in the cart.
Order quantities from `tools/fab.py` `ORDER`: every assembled design 2 of 5 (key boards, pod,
pod-power, hub-conn; user, 2026-11-25; port-module was one of them until 2026-12-17); hub-core, battery, chain-cap bare (hub-radio and dial were bare too until 2026-12-17). **Cost study (user,
2026-11-25): hand parts for ONE hub set** (the second assembled hub-conn is a spare); pod and pod-power are in
this first order too (deferred, then put back by the user the same day); Samtec ESQ and DW asked for as free
samples first. In this first order JLC places about 1,542 parts (right 510, was 502 until 2026-12-17; left 354, numpad 236, hub-conn 322, pod-power 64,
pod 56). **Port merge, 2026-12-16 / 17:** `left`, `right` (2026-12-16) and `numpad` (2026-12-17) carry their own USB-C port (17 more placed
parts per board, 2 assembled each); `port-module` (5 boards, 2 assembled, 15 placed parts and a hand-fitted 2x6 socket each) is no longer ordered:
11 designs, 6 of them assembled (were 12 and 7). **Hub-radio merge, 2026-12-17:** `hub-radio` (5 bare boards) is merged into `hub-core` and no longer ordered: **10 designs, 6 of them assembled** (were 11 and 6). `hub-core` gains the pod's 2x6 bay header J3 and 10 uF C4; its 2x5 expansion header J2 is not fitted. **Dial merge, 2026-12-17:** `dial` (5 bare boards) is merged into `right` and no longer ordered: **9 designs, 6 of them assembled** (were 10 and 6). `right` gains the dial's B5819W, 2 x 1k, 2 x 10n (JLC places them, 2 of 5) and a hand-fitted encoder; the JST GH connector is not needed any more. **Panel, 2026-12-17 (PCB session 7):** `left` and `numpad` are ordered as one panel, `left-numpad` (5 panels, 2 assembled; 295 parts placed by machine, the same parts as on the two boards before, so the counts here do not change): **8 uploads, 5 of them assembled**. The board house is open again: JLCPCB or PCBWay (D6, user, 2026-12-17). This file is written for JLC; for PCBWay the LCSC numbers are to be confirmed (whether they buy parts by LCSC number: `docs/board-house-questions.md`, point 7).

## 1. JLC assembly, in JLC stock today
Everything in `build/fab/<board>/<board>-bom.csv` not named in 2. JLC matches the BOM by value and footprint; in the
cart, pick the listed part. Numbers found:

| Part | LCSC | Type | Stock 2026-11-24 |
|---|---|---|---|
| B5819W (JSCJ) | C8598 | **Basic** | 384,842 |
| HanElectricity CPG151101S11-2 | C49352235 | Extended | 12,208 (need 220) |
| GCT USB4105-GF-A | **C3020560** | Extended | 12,768 |
| Shou Han TYPE-C 24P QCHT (hub-conn J4-J6, left J4, right J4, numpad J4 (port-module J1 until 2026-12-17); replaces the obsolete Amphenol 12401548E4-2A, 2026-11-24) | **C456013** | Extended | 49,971 (need 12: 6 + 2 + 2 + 2) |
| TI TPS3840PL40DBVR | C20345975 | Extended | 250 |
| Diodes DMN63D8LDW-7 | C211422 | Extended | **38** (need 4) |
| TI TPS552892QWRYQRQ1 (for RYQR) | C22375748 | Extended | **19** (need 2) |
| TI TPS629210QDRLRQ1 (for DRLR) | C2887322 | Extended | 1,356 |
| Bourns MF-MSMF150/24X-2 (for /16X) | C78695 | Extended | 5,887 |
| TI TVS0500DRVR / TVS2200DRVR | C609571 / C523793 | Extended | 4,074 / 1,319 |
| Littelfuse SMF4L9.0CA / SMF6.0A | C1849729 / (any SMF6.0A) | Extended / Preferred | 2,435 / 746k |
| Nexperia BAT54C,215 | C37704 | Preferred | 274k |
| AO3401A (AOS) | C15127 | Basic | 587k |
| BZT52C10 | C19077408 | Preferred | 625k |
| TI CSD25402Q3A | C111356 | Extended | 16,179 |
| TI TPS25810RVCR | C473913 | Extended | 719 |
| 74LVC125AD (Nexperia) / SN74AHCT125DR | C6057 / C155176 | Extended | 932 / 2,513 |
| TI TPD4E1U06DBVR | C124691 | Extended | 22,964 |
| TI TPS3700DDCR | C33002 | Extended | 13,527 |
| TI TPS630701RNMR | C2876599 | Extended | 4,772 |
| TI TPS2553DBVR | C55266 | Extended | 54,233 |
| TI SN74AHCT1G125DBVR | C7484 | Extended | 49,011 |
| ST USBLC6-2SC6 | C7519 | Extended | 32,269 |
| Diodes AP2112K-3.3TRG1 | C51118 | Extended | 12,535 |
| Sunlord MWSA0402S-2R2MT / -1R5MT | C408335 / C408334 | Extended | 12,375 / 618 |
| JST SM06B-GHS-TB (SM05B-GHS-TB, C189896, was the dial's; not needed since 2026-12-17) | C133065 | Extended | 16,902 |
| TI TPS25942ARVCR (host port eFuse, hub-conn) | C181295 | Extended | 2,885 |
| 1 uF 50 V 0805 CL21B105KBFNNNE (hub-conn, host port input) | C28323 | Basic | not checked |
| C&K PTS647SM38SMTR2LFS | C2689502 | Extended | 6,799 |

Generic 0603 / 0805 resistors and MLCCs: JLC Basic parts exist for the common values (100n, 10u, 10k, 1k, 4.7k, ...).

**Counted for `left` (2 assembled boards; 2026-12-16, from `build/fab/left/left-bom.csv`, 177 parts a board):** per board Shou Han receptacle 1 (J4), AP2112K-3.3 1 (U20), TPD4E1U06 2 (U21, U22), TVS0500 1 (D1),
B5819W 1 more (D2, beside the matrix diodes), 0805 resistors 1k x2, 100k, 10k, 150, 5.1k x2 (7), capacitors 1u x3, 100p (4);
x 2 boards = receptacle 2, AP2112K 2, TPD4E1U06 4, TVS0500 2, B5819W +2, resistors 14, capacitors 8.

**Counted for `right` (2 assembled boards; 2026-12-16, mine, from the schematic `hardware/right/right.kicad_sch`: `kicad-cli sch export bom
--exclude-dnp`, then the rule of `tools/fab.py` `part_class`: no test pads or pogo targets, no MCP23S17, TPS22918 or pin headers; the same rule gives 177 for `left`):
251 parts a board (was 234 before the merge, so 17 more, as on `left`), 502 for 2.** Per board Shou Han receptacle 1 (J4), AP2112K-3.3 1 (U20),
TPD4E1U06 2 (U21, U22), TVS0500 1 (D1), B5819W 1 more (D2, beside the 52 matrix diodes), 0805 resistors 1k x2 (R18, R20), 100k (R19), 10k (R21),
150 (R22), 5.1k x2 (R23, R24) (7), capacitors 1u x3 (C9-C11), 100p (C12) (4); x 2 boards = receptacle 2, AP2112K 2, TPD4E1U06 4, TVS0500 2,
B5819W +2, resistors 14, capacitors 8. Together with `left`: receptacle 4, AP2112K 4, TPD4E1U06 8, TVS0500 4, B5819W +4, resistors 28, capacitors 16
for the two merged key boards. Total JLC placed parts then: 502 + 354 + 202 + 322 + 64 + 56 + 30 (port-module) = 1,530 (before this merge
the text said 1,494, but its own numbers added to 1,496).

**Dial merge, 2026-12-17 (`right`, 2 assembled boards; from `hardware/right/right.kicad_sch` against `git show HEAD:...`, same export and `part_class` rule):**
per board J3 (JST SM05B-GHS-TB) is gone (-1); new and placed by JLC: D111 B5819W (+1), R25 / R26 1k 0805 (+2), C13 / C14 10n 0805 (+2);
U23 (TPD4E1U06 footprint) is not fitted and the encoder SW111 is fitted by hand. **+4 a board: 255 (was 251), 510 for 2 (was 502).** Total JLC
placed parts in the first order: 510 + 354 + 236 + 322 + 64 + 56 = **1,542** (was 1,534). The dial board's own parts (B5819W, 2 x 10n, 2 x 1k, the
connector, 2 sets) are no longer bought for hand soldering. Confirmed by `tools/fab.py`'s placement file (255 rows).

**Counted for `numpad` (2 assembled boards; 2026-12-17, mine, from the schematic `hardware/numpad/numpad.kicad_sch` against
`git show HEAD:hardware/numpad/numpad.kicad_sch`, the same `kicad-cli sch export bom --exclude-dnp` and `part_class` rule): 118 parts a board
(was 101, so 17 more, as on `left` and `right`), 236 for 2 (was 202).** Per board Shou Han receptacle 1 (J4), AP2112K-3.3 1 (U20),
TPD4E1U06 2 (U21, U22), TVS0500 1 (D1), B5819W 1 more (D2, beside the 22 matrix diodes, 23 a board), 0805 resistors 1k x2 (R8, R10), 100k (R9),
10k (R11), 150 (R12), 5.1k x2 (R13, R14) (7), capacitors 1u x3 (C7-C9), 100p (C10) (4); x 2 boards = receptacle 2, AP2112K 2, TPD4E1U06 4,
TVS0500 2, B5819W +2, resistors 14, capacitors 8. These replace port-module's 2 assembled boards (per board 15 placed: receptacle J1, AP2112K U1,
TPD4E1U06 x2, TVS0500, 0805 1k x2, 100k, 10k, 150, 5.1k x2, 1u x2, 100p; the 2x6 socket J2 by hand), so per keyboard the port parts move and
D2 and a third 1u are added. **All three key boards together**: receptacle 6, AP2112K 6, TPD4E1U06 12, TVS0500 6, B5819W +6, 0805 resistors 42,
capacitors 24. Totals in the order are unchanged for the receptacle (12: hub-conn 6, key boards 6; port-module's 2 went, numpad's 2 came),
AP2112K (6, key boards only; hub-conn has none), TPD4E1U06 (24: hub-conn 12, key boards 12) and TVS0500 (12: hub-conn 6, key boards 6); B5819W
+2 for numpad's D2. Total JLC placed parts in the first order: 502 + 354 + 236 + 322 + 64 + 56 = **1,534** (was 1,530: numpad +34, port-module
-30); hub-conn 161, pod-power 32 and pod 28 a board recounted from `build/fab/<board>/<board>-cpl.csv` of 2026-12-17 (session 3's run).
The stock figures above (B5819W Basic 384,842; receptacle 49,971) still cover the needs.

## 2. JLC assembly, not in JLC stock today: JLC sources them (pre-order from LCSC or global sourcing, whichever is cheaper in the cart)

| Part | Where JLC can get it | Need |
|---|---|---|
| Opsco SK6812MINI-E | LCSC C5149201 (listed, 0 in stock today) | 220 |
| Raytac MDBT50Q-P1MV2 | LCSC C5119772 (listed, 0 today) | 2 |
| Coilcraft XAL7070-472ME | as XAL7070-472MEC, LCSC C3911513 (0 today; MEC = same part, reel code) | 2 |
| Nexperia PMEG045T050EPDZ | LCSC C179422 (0 today) | 10 |
| JST BM06B-GHS-TBT | LCSC C189892 / C20089153 (0 today) | 2 |

## 3. Fitted at home, from LCSC in the JLC parcel

| Board (boards) | Part | LCSC | Qty |
|---|---|---|---|
| left (2), right (4: two on each board), numpad (2) | Microchip MCP23S17-E/SO | C145413 | 8 (said 6 until 2026-12-16) |
| left, right, numpad (6) | TI TPS22918DBVR | C131941 | 6 |
| left, right, numpad (6) | 2x6 2.54 mm pin header (J1) + 1xN 2.54 mm header (J2) | generic | 6 + 6 |
| pod (2) | 2x6 2.54 mm socket | generic | 2 (4 until 2026-12-17: port-module's J2 went with the board) |
| pod (2) | 2x5 1.27 mm SWD header, Samtec FTSH-105-01 class (only if wanted) | C19191729 (FTSH-105-01-F-DV-K-P: check the -K / -P pegs against the footprint) | 0-2 |
| pod-power (2) | JST S2B-XH-A | C157931 | 2 |
| pod-power (2) | C&K OS102011MA1QN1 | C226259 (205 in stock) | 2 |
| right (2) | Bourns PEC11R-4215F-S0024 (SW111, encoder, through-hole, top side, by hand; one per `right` board; exact code since 2026-12-17: 15 mm shaft, 24 detents, push switch) | C143790 | 2 |
| hub-conn (1) | GCT USB4085-GF-A (host receptacle J2, soldered by hand; JLC does not place it) | C7095263 (extended, 4,359 in stock 2026-11-24) | 1 |
| hub-core (1) | onsemi MBR120VLSFT1G, 10u 0805 x3 (one is C4 of the pod's bay header), 100n 0805, 4.7k 0805 x2, 2x6 header (J3, pod bay), 2 x 1x20 2.54 mm sockets | C223608, Basic passives, generic | 1 set |

## 4. Fitted at home, from Mouser Europe and Farnell (not at LCSC)

Farnell column: web search of 2026-11-25 (ro.farnell.com refuses scripted lookups, so no live stock or price here).
"Not found" means the search did not show it; look it up on ro.farnell.com by MPN before falling back to Mouser.
No part is swapped for a Farnell-listed variant without asking (MPN change).

| Board (boards) | Part | Qty | Farnell |
|---|---|---|---|
| hub-conn (1) | TI TPS3840PL36DBVR | 1 | not found (other PLxx voltages listed); Mouser |
| hub-conn + hub-core (1 hub) | Samtec ESQ-125-24-T-D (free sample request at samtec.com first) | 2 | not found; Farnell lists the gold variant ESQ-125-24-G-D (1934140), an MPN change; Mouser |
| hub-core (1) | Mill-Max 0929-7-15-20-75-14-11-0 | 3 | **2908983** |
| battery (1) | MPD BC4AAPC | 1 | not found; Mouser |
| battery (1) | Bourns MF-LSMF500/16X-2 | 1 | probably **3949624** (element14 code, same catalogue; check) |
| battery (1) | Samtec DW-08-09-T-D-496 (made to order; free sample request at samtec.com first) | 1 | samtec.com |
| chain-cap (1) | Preci-Dip 813-S1-016-10-017101 (RS lists it as being withdrawn: check early) | 1 | not found (Farnell carries other Preci-Dip series); Mouser |

## 5. Pico 2 W
- Pico 2 W with header (SC1634), 1 per hub: 1. Farnell **4667138** (about 1,600 in stock on the UK / FR sites,
  2026-11-25), or a Raspberry Pi reseller in Romania.

## Placement rotations
No offsets are written into the CPL files. JLC's order preview shows each part on the board; check every polarised
part there (diodes, ICs, LEDs, the Raytac module, the receptacles) and turn the wrong ones in the preview before paying.
