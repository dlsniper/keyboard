# next.md as it stood on 2026-11-17 (history; not read at session start)

# Next

State 2026-11-16 (after cost session D), branch `rev9-go`. **Spec rev 9.1**: `plans/keyboard.md`. The user restored the **hub tower and
AA battery modules** (product differentiator; never drop them): one socketed Pico 2 W in the hub scans dumb key
modules through SPI port expanders (1 kHz+, n-key rollover), core layer swappable, up to 5 AA modules, cable-free
pods as a later upgrade through the module connector. Rev 8 material is under `archive/rev8/` (reference for hub,
battery and power-path rework only). Nothing of the electronics is drawn yet.
**D10 decided 2026-11-13: key LEDs are an SK6812MINI-E chain** (spec §2: rail off when LEDs are off, level
shifter at the hub, `ws2812` driver). **Sourcing is parked (user, 2026-11-13)**: no stock, price or distributor
lookups for now; the user reports parts that cannot be found when building starts and the design adapts then.

**Cost review session done (2026-11-15), spec section 3c.** Estimate for a wired keyboard with one battery module
(no switches, keycaps, cells, shipping, VAT): about EUR 880 before, about EUR 600 after; pod set about 52 -> 32. The
board house's fixed fees weigh as much as the parts. **Applied (only `tools/fab.py`; no board, schematic or shell
changed)**: `BARE` (hub-core, battery, chain-cap, dial, hub-radio ordered without assembly), `HAND` (MCP23S17 and
TPS22918 on the key boards and the pod's debug header J4 left out of the placement file and BOM, named in
fab-notes.txt), assembly of 2. Tested on left, pod, dial. **Decided by the user, not applied (four sessions, prompts in
`plans/prompt-cost-sessions.md`)**: Schottky pack inputs in place of LM74610 + SQ4184EY and basic values on hub-conn
(A, **done**, block below); generic 2x8 spring-pin strip (1.25 A per pin today, so a pin of 2 A or more needs no more doubling), ENIG target
pads, generic hub buttons (B, **done**, block below); printed ASA plates first with FR4 as the fallback, B5819W matrix diodes, hot-swap
socket clone check (C, **done**); pod radio module P1MV2, Sunlord inductors, basic values, SMD USB-C (D, **done**, block below). **All four have run.** Owed by the user: a JLC instant quote
(`right`, a plate, `hub-conn`), prices of generic buttons. Prices came from subagents and were not re-checked.

**Cost session A done (2026-11-15): hub-conn has Schottky pack inputs, the packs drain together, basic values.**
User decisions (options UI): **PMEG045T050EPD** (Nexperia trench Schottky, CFP15) per pack input in place of
LM74610 + SQ4184EY; then, on the user's own question, **the lowest-module-first priority stage is dropped** (plain
diode-OR: 4 priority FETs, 4 TPS3840PL43, the bleeders and their switches gone; hub-conn 213 -> 154 parts); seven
moves to JLC basic / preferred parts (FB 150 k / 47 k = 5.03 V, enable 100 k / 27 k + 27 k, overvoltage 200 k / 15 k,
COMP 22 n, the 4.7 M in 0603, BAT54 -> BAT54C; the 910 k went with the priority stage). Price accepted: battery life
about 6 % shorter at idle and 9-10 % at 2.5 A, a nearly empty pack alone gives about 5.5 W (was 8 W), about 1 W of
heat per diode at 2.5 A, no full reserve module to rotate. O12 is smaller at the unplug (5.5 W, was 3 W) and now
equals the steady limit. `tools/sch_hub.py`, `tools/pcb_hub.py` (`stage`, `ST_DIODE`, `ST_HEAT`), `tools/route_hub.py`
(`stages`, VBAT heat areas on top and inner 2 in `power_areas`): placed and routed again, clean on the first try,
**DRC 0, parity 0, 0 open, ERC 0, cross checks 0 failed, `tools/esd_stub.py` longest stub 0.2 mm**; outline, holes
and connectors unchanged, so no shell was rebuilt; fab outputs in `build/fab/hub-conn/`. `tools/sim_switchover.py`
now models the Schottky by default (`input=lm74610` gives the old stage); **`tools/sim_priority.py` is a record
only** (no longer mirrors the board). Spec §3, §3a ("Pack inputs"), §3b, §3c, O12. **Everything below this block
that speaks of pack priority, bleeders, the LM74610 or the SQ4184EY on hub-conn is history.**
Not done / to know: the diode's copper is an estimate (50-60 K/W), to measure at M4; the COMP change is calculated,
not simulated; "preferred" JLC parts carrying no fee is from memory; TPS3840PL36 is not listed at JLC; the firmware's
per-pack LED cap must fall to about 5.5 W below 4.6 V (O3); KiCad was open on hub-conn while the board was
rewritten: reload it, do not save the old view. Unused symbols `LM74610QDGK` and `SQ4184EY` stay in the library.
Sessions B, C and D: done (blocks below).

**Cost session B done (2026-11-15): Preci-Dip seam strip on a longer riser, bare ENIG targets, no buttons.**
User decisions (options UI), spec §3a "Chain seam parts" and "Buttons":
- **No generic part fitted the brief**: no stock 2x8 through-hole spring-pin strip with a datasheet from the Chinese
  makers; no latching changeover button that is under 18 mm deep and good for microamps. Chosen strip:
  **Preci-Dip 813-S1-016-10-017101** (3.5 A, 7.5 mm, stroke 1.4, 0.85 N a pin), riser **Samtec DW-08-15-T-D-358**
  (9.09 mm; number built from the catalogue, confirm with Samtec), **bare ENIG pads** (no paste) on hub-conn and
  battery. **Buttons: none** (user: "If it's powered, it's on ... To reset, remove power"): `SW1` on hub-core is a
  wire link between pads 1 and 2, `SW2` / `SW3` unfitted, footprints and stack pins kept.
- Changed: `mech/hub/hub_geom.py` (seam block, `PIN_FORCE` 0.85, `UB_*` gone), `build_hub.py`, `build_core.py`
  (plain front wall), `build_tower.py` (strip body and pistons drawn); `tools/sch_hub.py` (values, MPN),
  `PogoTarget_2x08_P2.54mm` (no paste), `tools/fab.py` notes (ENIG; hub-conn one-sided). The four boards were
  edited as text (values, MPN, paste layer): **no copper, outline or hole moved**. ERC 0, DRC 0, parity 0,
  0 open on hub-core, hub-conn, battery, chain-cap; cross checks 0 failed; fab outputs in `build/fab/`.
- Checks: pins pressed 0.69 of 1.4 mm; stack tails pass 4.96 mm behind the cap board (they now end 1.24 mm below
  its top face); 0 clashes in tower and core. Magnets: ratio 1.76 -> 1.22 with the two-pair pattern;
  **user: keep two pairs, the seam test pair decides, it must now carry more than 1.4 kg**.
- Not done / to know: Preci-Dip price is a listing for another height code; shop pages (TME, Farnell, RS) blocked
  the lookups; the riser number is unconfirmed; the idle drain without a power switch (2-3 days a pack) is an
  estimate, measure at M4 (O6); firmware must offer a key combination into the loader (M4); the core board's
  front strip (y -50 .. -30) is free now, nothing was moved into it; the seam test pair STL did not change;
  `esd_stub.py` not run (no copper changed); hub-conn's BOM still lists J3 as a row saying "no part";
  KiCad was open during the edits: reload the four hub boards, do not save an old view.
  Datasheets: `build/ds/pogo/` (pd813_s1, wppro_3234, samesky_cpg02thb, harwin, hecon, mm827_016),
  `build/ds/buttons/onpow_gq16.pdf`.
- **Everything below this block that speaks of the Mill-Max 827 / 1578, the DW-08-17-T-D-254 or the NKK buttons
  is history.**

**Cost session C done (2026-11-15): B5819W matrix diodes, socket clone, printed ribbed plates.**
User decisions (options UI), spec §2:
- **B5819W (JSCJ, JLC C8598) in place of BAT43W**, value-only on `left`, `right`, `numpad`, `dial` (schematic
  scripts, schematics and boards as text; no copper moved): ERC 0, DRC 0, parity 0, 0 open. **Firmware rules (M4):
  idle rows driven high, never floating; 20 us or more from a row write to the column read** (leakage 6 uA typ at
  25 C and up to 20 times that; 183 pF a diode). Forward drop at 0.3 mA is extrapolated (0.12-0.15 V): measure one.
- **Socket: HanElectricity CPG151101S11-2 (JLC C49352235), fitted by JLC**: same drawing as Kailh's, footprint and
  shells unchanged; tin contacts. Only the MPN text changed.
- **Printed plate `plate-print`: ASA, 5 mm ribbed (1.5 mm skin, 14.1 mm cut-outs, 15.6 mm latch pockets, ribs to
  0.2 mm above the board, bosses at the screws; no loose spacers); `right` in one piece on the H2S, scale checked
  by the hole distance in `report.txt`.** No tray, cover or dial part changed; the FR4 plates are the fallback
  (`tools/fab.py` notes say so). `tools/pcb_plate.py` (`PRINT_*`, `printed` block), `tools/case_dump.py` re-run,
  `mech/case/build_case.py` (`plate-print`, `fit-plate`, stiffness and scale lines in the report): 0 clashes in all
  six shells. STL: `build/case/<module>/<module>-plate-print.stl` (top face down) and `<module>-fit-plate.stl`.
- Not done / to know: nothing printed yet: **print `fit-plate` first** (latch pocket 15.6 mm, stabiliser pockets
  from memory, switch bodies and stabilisers are not modelled); stiffness figures are estimates (E = 2 GPa); the
  `spacers` part is still exported (FR4 only); the dial frame keeps its place (ribs cut away round it); whether
  C8598 is a JLC basic part was not re-checked; no socket or diode was measured; KiCad may be open on the key
  boards: reload, do not save an old view; `hardware/plate-left/plate-left.kicad_pro` had a change before this
  session and was left alone.

**Cost session D done (2026-11-16): pods with the P1MV2 module, Sunlord inductors, an SMD USB-C port, basic values.**
User decisions (options UI; the cover opening shown in FreeCAD), spec §2b "Cost session D":
- **MDBT50Q-P1MV2**: same pads, pin table and keep-out as the -1MV2 (Raytac's sheet); value / MPN only.
- **USB-C: GCT USB4105-GF-A** (user chose it over the cheaper HRO TYPE-C-31-M-12). SMD receptacles end at the board
  edge; the board keeps its length, so **the mouth is 2.51 mm inside the cover and the cover opening is 13 x 7 mm
  for the plug's boot**; tray wall top notched 0.13 mm under it. `pod` routed again; rule exception for the part's
  own peg holes (`tools/pcb_hub.py` `DRU_PEGS`).
- **Inductors Sunlord MWSA0402S-2R2MT / -1R5MT** (both above the converters' current limits), new footprint
  `L_Sunlord_MWSA0402S`; `pod-power` placed and routed again (pack divider moved beside the cut-off divider).
- **Values**: pack divider 1 M / 330 k (**firmware constant 4.0303**), cut-off 1 M / 200 k + 1.5 M on JP1, USB
  series 33 R; **27.4 k stays** (user).
- Changed: `tools/sch_pod.py`, `tools/pcb_pod.py`, `tools/pcb_hub.py`, `tools/gen_kicad.py` (footprint; courtyard
  covers lands wider than the body), `tools/fab.py` notes, `mech/case/build_case.py` (`USB_SHELL`, `USB_DEPTH`,
  `USB_MID`, `USB_BOOT`), `mech/case/pod_case.py`, `mech/hub/hub_geom.py` (`POD_TOP` 3.31), `mech/hub/build_core.py`.
  ERC 0, DRC 0, parity 0, 0 open on both boards, both clean on the first routing try; antenna keep-out free;
  shells 0 clashes (three pod variants, hub core, tower); fab outputs in `build/fab/pod`, `build/fab/pod-power`.
- Not done / to know: nothing printed or measured; the plug-in-opening fit is a fit print; light-load loss of the
  Sunlord parts is unknown (idle life to measure); "preferred" parts carrying no fee is still from memory; the
  USB4105's JLC number was not looked up; `mech/case/pod_preview.py` still draws the old port; the radio lid of the hub is 0.1 mm taller;
  KiCad was open during the routing: reload `pod` and `pod-power`, do not save an old view; freecadcmd hides
  `build_core.py` errors (run it through `-c "exec(...)"` with a traceback to see them).
  Datasheets: `build/ds/sunlord/`, `build/ds/usbc-smd/`.
- **Loose ends closed (2026-11-17)**: (1) `tools/gen_kicad.py` can be run whole again: the chain target is
  generated as it is in the library (bare pads, no paste), and `write_footprints` converts in a scratch library and
  writes only footprints whose content differs without uuids; a whole run prints "footprints: none changed" and
  leaves git clean. (2) **Riser Samtec DW-08-15-T-D-358: valid by the catalogue's ordering rules** (F-226,
  `build/ds/pogo/samtec_dw_catalog.pdf`: stacker height is a free field in inches, 0.200" minimum; lead -15 is
  16.00 mm overall, so tail 2.79 + stacker 9.09 + post 4.12; -T matte tin; -D double row on 2.54 mm, the 5.08 mm
  row space is -Q). Made to order ("non-standard, non-returnable"), no distributor listing found for -358 (-391 and
  -290 are listed); Samtec's product pages refused the lookup, so the last step is entering the number at
  samtec.com when ordering. (3) `pod-power` after session D's routing: the only 0.2 mm copper on supply nets is two
  sense lines without load current: the TPS630701's FB (pin 5, 1.2 mm, scripted, to the 0603 output capacitor) and
  the TPS629210's VOS (pin 3, 8.5 mm, autorouted round the inductor to its output pad; it cannot reach the 22 uF
  directly without crossing SW). VOS so reads 5.5 mm of 0.5 mm track before the capacitor: a few mV of extra
  ripple in phase with the inductor current, no load error at the pod's current. Left as routed; moving the 22 uF
  to the inductor's output pad is the tidy fix if `pod-power` is ever placed again. Load paths are 0.5 mm or wider
  (0.25 mm only at the converters' own pins, scripted). (4) **Hub `usb-port` keeps the through-hole USB4085**
  (user, options UI: the daily cable's port, one board, nothing moves). (5) `plate-left.kicad_pro`: KiCad's
  rewrite discarded (user; same rule values). Close plate-left in KiCad or it writes the file again.
- **Everything below this block that speaks of the MDBT50Q-1MV2, the pod's USB4085, the Coilcraft inductors or the
  old divider values is history.** All four cost sessions are done.

**Roadmap: `plans/roadmap.md`** (M0 layout, M1 schematics, M2 PCBs, M3 case, M4 firmware bring-up, M5 firmware,
M6 wireless; hardware first by the user's choice). **M0 tasks 1 and 2 are done (2026-11-13)**: D1 decided (key set
in the spec §2: left 36, right 52 + dial, numpad 22), `layout/keys.json` generated by `python3 tools/gen_layout.py`
(parameters at the top; never edit the JSON), drawn by `.venv/bin/python3.15 tools/render_layout.py` into
`layout/keys-a4.pdf` (2 A4 landscape tiles, 1:1, 100 mm rulers) and `layout/keys-preview.png`.
**M0 task 3 done (2026-11-13)**: the user printed the PDF, the scale bars and the K860 comparison match, no
generator parameters changed (arc model, 456 mm field width and F-row offset stand).
**M0 is done (2026-11-13)**: the user printed and assembled the test cell (`mech/testcell/`, built with
`/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd mech/testcell/build_testcell.py`) and reported all
four checks good (14.1 mm cutout, cap gap, socket seating, LED window), no parameter changed. **D2 signed off; key
counts and matrix sizes in the spec §2 are final.**
**M1 started; D3 decided (user, 2026-11-13), spec §1**: module cable is a **full-featured USB-C cable used as plain
wiring**; the receptacle sits on a **swappable port board** in a rear bay, on a frozen through-hole **2x6 header**
on each key board (a future pod takes the port board's place). Spec §1 holds the flip-proof wire plan (hub and
module pin-outs differ; from memory of the Type-C cable wiring, **buzz out a real cable before M4**), CC used as
real USB-C (hub port = source that powers only on Rd, module = sink; any module in any port, told apart by expander
address) and the 2x6 pin order; spec §2 holds the key-board circuit and expander pin maps (rows driven, columns
read, external 10 k column pull-ups, LED rail load switch on an expander pin, off by default).
**M1 task 1 done (2026-11-13)**: `python3 tools/sch_keys.py` generates `hardware/{left,right,numpad}` and
`hardware/port-module` (module-side port board) from `layout/keys.json`, then self-checks the netlists against
keys.json and the spec tables (`--verify` checks only); `tools/kicad-check.sh` runs it too. ERC 0 on all four;
netlists also checked independently by the main session (expander pins, addresses, diode direction, bay header,
receptacle nets). New project symbols: `MCP23S17-E_SO` (SO tri-state so two chips can share MISO),
`TPS22918DBV`, `USB_C_Receptacle_24P` (in `gen_kicad.py`). The dial push (row 0, col 10) is on the dial board, so
`right` has 52 switches; `J3` matches the dial board's 5-pin `J901`.
**M1 task 2 done (2026-11-13)**: `python3 tools/sch_hub.py` generates `hardware/hub-core` (Pico 2 W on sockets,
pogo pins to TP2/TP3/TP6, buttons, frozen 2x25 stack connector, expansion header), `hardware/hub-conn` (three
module ports: TPS25810 + 74LVC125A SPI buffer gated by the port's CS + ESD; 74AHCT125 for LED data; host-port
cable header; the whole power path) and `hardware/battery` (passive 4xAA, PTC, 2x8 chain with the line shift).
ERC 0 on all nine boards; netlists match the script's tables; cross-board checks (stack pins, Pico nets, chain
shift, wire plan against the module side) pass; `tools/kicad-check.sh` runs them (`--verify`). Spec **§3a** holds
the stack pin-out, the hub pin map and the circuits. **User decisions 2026-11-13**: pogo pins for Pico USB and
BOOTSEL; power path on the connector layer; 2x8 chain with doubled pack lines; **TPS25810 (3 A)** per port;
buffer per port; **lowest-module-first pack priority in hardware** (supervisor + P-FET per pack, body diode as
the gap-free fallback). New symbols in `gen_kicad.py`: `Pico2W`, `LM74610QDGK`, `TPS630701RNM`,
`TPS3840PLxxDBV`, `74x125_SO14`, `DMN63D8LDW`, `CSD17313Q2`, `CSD25483F4`. Datasheets are in `build/ds/`
(git-ignored; `tps25810.pdf` added this session).
**M1 tasks 3 and 4 done (2026-11-13), except one finding that became task 5.**
Task 3: `tools/sch_hub.py` writes and checks `firmware/hub-pinmap.json` (GPIO, ports, SPI, expander addresses,
active levels); sizing is spec **§3b**. Task 4: independent Opus review against the datasheets (17 findings) and
the pack-priority simulation `python3 tools/sim_priority.py` (ngspice, decks in `build/sim/`, results in spec §3a).
**Fixed in the generators, ERC 0 on all boards** (`tools/kicad-check.sh`; it exits 1 only for the known usb-port
"no board outline" DRC item): matrix diodes are Schottky (BAT43W class; values from memory, read its datasheet at
the parts list); port-module has ESD arrays + VBUS TVS, CS 1 k + 100 k pull-up, INT 10 k pull-up, 33 R in MISO
(receptacle net `MISO_CONN`); hub has no INT pull-up (firmware: Pico pull-up while DET is low), LED data 330 R at
the hub + 220 R before LED1 (`LED_D0`), pack divider fed from `SENSE_K` + 100 n, `USB_PRESENT` 10 k / 12 k,
TPS630701 EN through 100 k; pack priority: 910 k re-arm (about 5.0 V), **22 k bleeders on pack inputs 2-5 switched
by +3V3** (the simulation found that an empty slot floats up through the LM74610 leakage and reads as healthy),
Schottky clamps for a reversed pack; LED_CT 1 n confirmed.
**User decisions 2026-11-13**: ports stay at 3 A and the **5 V rail goes to 3 A or more with a TPS552892**
(accepted: about 15 % less idle battery life, to measure at M4); **pack fuse MF-LSMF500/16X** (drawn).
**M1 task 5 done (2026-11-13): 5 V rail at 3.5 A.** `hub-conn`: **TPS552892** in place of the TPS630701 (datasheet
circuit, 400 kHz, 4.7 uH XAL7070 class, PFM, EN/UVLO 100 k / 54.9 k, values in spec §3a; symbol `TPS552892RYQ`),
ideal-diode FET **SQ4184EY** (SO-8, from the LM74610 datasheet's list; symbol `SQ4184EY`; the `TPS630701RNM` and
`CSD17313Q2` symbols are gone), 220 uF polymer on `+5V` and on `SYS`. `usb-port`: ISET 2.87 k (3.5 A), OC_MODE open
(auto-restart), OVLO divider 100 k / 26.4 k (5.56-5.93 V), rev 8 notes rewritten. **Switchover re-checked with a new
simulation, `python3 tools/sim_switchover.py`** (results in spec §3a); it found and fixed: both switches on together
at unplug (USB switch gate 10 k -> 1 k), detect threshold too high for a loaded host (TPS3840PL43 -> PL36,
`USB_PRESENT` divider 10 k / 15 k; pin-map note updated, `firmware/hub-pinmap.json` regenerated).
`tools/sim_priority.py` re-run with the new parts: unchanged behaviour, three packs share cleanly to 18 W.
Opus review of the changed path: 9 findings, all closed (EN/UVLO divider, VCC capacitor 22 uF, OVLO margin,
`USB_PRESENT` level, comments; the rest are limits written into the spec). ERC 0 on all boards.
**Limits found, in the spec, for the user to know**: one AA pack gives about 8-10 W, not 3 A at 5 V (§3b; the
battery LED cap follows the pack voltage, firmware); pulling USB while a nearly empty pack is the only other source
restarts the hub above about 3 W (the LM74610 needs 25-140 ms to wake; O12, to measure at M4, matters from M6).
An LM74700-Q1 was looked at as the way out and not drawn: its minimum input is 4 V, the packs go to 4.0 V.
**M1 signed off by the user (2026-11-13). M2 started, session 1 done (2026-11-13):**
**Decisions (user, options UI): D6 = JLCPCB makes and assembles** (rules in `tools/pcb_keys.py` `RULES`: 0.15 mm
minimum track/gap, default class 0.25 / 0.2 mm, via 0.6 / 0.3, 0.3 mm to the edge; all SMD parts on the back);
key-board outline with **straight edges**; a **full-width rear strip** (25 mm behind the F-row caps) for expander,
LED rail switch, headers; **port bay at the inner (split) end**, `right` mirrors; port board plugs on the **top
side, pins up**; **provisional M2 holes now** (three in the strip, two in the front margin, which is 6 mm; M3 may
move them before routing is final); **pogo pins, 2x8 chain seam parts and the three hub buttons are chosen at the
hub-board session, with a first hub tower section in FreeCAD** (no footprints yet; hub-core, hub-conn and battery
cannot be placed before that).
**Footprints added** (`tools/gen_kicad.py`, drawn from the datasheets by the main session): `TI_VQFN-HR-21_5x3mm_RYQ0021A`
(TPS552892), `TI_PicoStar-3_1.0x0.6mm_YJC0003A` (CSD25483F4; 1 G, 2 S, 3 D confirmed on the datasheet),
`BatteryHolder_MPD_BC4AAPC_4xAA`; the inductor uses the stock `L_Coilcraft_XAL7070-XXX`, the 220 uF can the stock
`CP_Elec_8x10` (part still assumed), stabilisers the vendored `Stabilizer_Cherry_MX_2.00u` (same spacing 2u-2.75u,
placed by the script, board-only). `sch_hub.py` assigns them; ERC 0, hub checks pass. **BC4AAPC: the drawing does
not say which pins are + and - nor where the body sits across the pins**; the footprint takes pad 1 = +, pad 2 = -
(read off the cell symbols), pads 3 and 4 unconnected: **check on a real holder before the battery board is laid out**.
**Placement**: `tools/pcb_keys.py left` (run with KiCad's Python, command in its
header; `--force` to overwrite a routed board) builds `hardware/left/left.kicad_pcb` from `layout/keys.json` and the
schematic netlist on a fresh board: outline (four straight edges, 3 mm fillets, about 149 x 165 mm bounding box),
36 switches, on the back LED (window as the test cell, DIN on the west side), diode east and
100 n west of it, stabiliser holes, rear strip, 5 + 2 holes, nets, symbol fields; it writes the JLCPCB rules into
`left.kicad_pro` and `left.kicad_dru` (two footprint-inherent exceptions: LED pads 0.25 mm from their own window,
MX socket hole 0.44 mm from the peg hole). `tools/kicad-check.sh` exits 1 for boards that are not routed yet.
**Mirror rule for mated headers (checked on the stock footprints)**: lower board = `PinHeader` on its top side,
upper board = `PinSocket` on its BOTTOM side; KiCad's 2-row PinSocket has the columns swapped, so flipped it puts
pin 1 on pin 1. Any other arrangement needs one side mirrored by hand. Bay geometry is frozen in `pcb_keys.py`
`BAY` (30 mm wide, header 7 mm behind the cap line, screws at -11.5 and +9 mm, 20 mm back): the port board must
use the same numbers.
**Script notes**: KiCad's Python crashes at exit after pcbnew work (macOS crash dialog); the script leaves with
`os._exit`. Emptying a loaded board from Python breaks `FootprintLoad`; always build on `CreateEmptyBoard()`.
**M2 session 2 done (2026-11-13): `right` and `numpad` placed, `left` routed. DRC with parity (`tools/pcb_check.sh left right numpad`,
new): `left` 0 errors, 0 parity, 0 unconnected; `right` 0 / 0 / 499 open (not routed); `numpad` 0 / 0 / 226 open.** Warnings left
for the silkscreen pass: silk overlaps in the strips, one dangling track stub on `left`.
**User decision 2026-11-13 (options UI): the split edge of `right` mirrors left's angle (3.3 deg)** instead of following its own keys
(13.3 deg). Result: `right` is 240.8 x 170.5 mm, the bay sits behind F7/F8, and there is a wedge of empty board in front of
N / Space at the inner front corner, about 35 mm wide at the front edge (more than the "about 13 mm" the option text said).
**Placement fixes in `pcb_keys.py`**: the bay itself is never mirrored (one port board for all modules: screws at -11.5 / +9 mm in
board x on every module; only the bay's place in the strip mirrors); dial connector J3 on the back of the strip behind the dial
(the key board continues under the dial, no cut-out: to settle with the dial board's mounting at M3); spare header placed from its
near pin (15 pins on `right`), along the rear edge on `numpad` where the strip is too short (then two strip holes, not three);
front holes step aside from stabiliser holes (`numpad` 0 key); 220 R beside the bay header when the first LED is behind the bay;
LED_DOUT test pad at (10.0, 4.6) in the last key's frame; `frame(name)` gives keys and outline to other scripts.
**LED chain order changed: every row runs west to east** (`gen_layout.py` `assign_leds`, `keys.json` and the three schematics
regenerated, 0 failed assertions; LED index to key is still read from `keys.json`). Reason: the LED's supply pins are diagonal, so
a serpentine needs a second, mirrored cell pattern that cannot be routed on one side; with one direction every cell is the same
and the data line returns west under the row.
**Routing = `tools/route_keys.py <name> --strip`** (KiCad's Python, KiCad closed, on a board fresh from `pcb_keys.py --force`;
about 10 minutes). The key field is scripted, one pattern per cell (documented in the script header): row trunk and LED return
line south of the LED, columns on the front along the cell borders, LED data and 0.8 mm +5V_LED through the gap between the
diode's pads and under the 100 n, GND by a via per cell to the pours on both sides, a 1 mm +5V_LED bus along the outer edge fed
from the rail switch along the rear edge of the strip, the bottom row's line to the expander along the inner edge. Stabilised
keys: trunk and return dip south of the wire holes. Net classes are written by `pcb_keys.py` (Default 0.25, Power 0.8 for +5V
and +5V_LED, Ground 0.4), `min_resolved_spokes` 1. **Only the rear strip is autorouted** (Freerouting 2.5.0 headless, field
locked, GND limited to the strip's pads, rule areas over the LED windows), then GND stitching vias beside the strip's GND pads
and the pours. **Freerouting 2.5.0 alone does not route these boards** (stalls at 35-45 open, later passes get worse, it reports
"unrouted" and "violations" that KiCad's DRC does not confirm): trust only `pcb_check.sh`. The strip result differs from run to
run (seen: 0, 1, 4 and 8 open); scripted risers for all six rows fenced the expander in and are not used.
**M2 session 3 done (2026-11-13): all three key boards routed. `tools/pcb_check.sh left right numpad`: 0 errors, 0 parity,
0 unconnected, no warnings on each.** One command per board: `[PASSES=20] tools/route_board.sh <name> [tries]` (new) runs
`pcb_keys.py --force`, `route_keys.py --strip` and `pcb_check.sh` again and again until the check is clean, and keeps the failed
tries in `build/route/<name>/`. `numpad` was clean on try 1 (10 passes), `right` on try 3 (20 passes, about 15 minutes a try).
`left` was not routed again: its field is still what the script draws (checked track by track); only 75 redundant stubs the
strip router had added on switch-to-diode nets were removed and 12 references moved.
**`route_keys.py` is now general** (script header has the details): rows and the LED chain run west to east on every board, so
the +5V_LED bus is on the west edge (`right`: the split edge) and the bottom row's riser on the east edge; the feed lane is at
t = 16.9 on `right` and `numpad` (left keeps the rear-edge lane); columns try the plain border path first, then lanes inside the
lower key's frame, then a path through a middle key (`right` COL5 and COL7 print the option they took); trunks dip twice where
a stabilised key sits below (Enter over RShift); vertical stabilisers (`numpad` +, Enter) and tall keys are handled; every
scripted front track is tested against holes, LED windows, vias and tracks (`front_ok`) and warns.
**`right`'s strip needed three things the others do not** (`pcb_keys.py` `at_bay`, `route_keys.py` `pullups()`): the LED rail
switch sits between the bay and U1, not mid-strip (the bus is at the split edge: about 200 mm less 5 V path, about 0.2 V at
1.87 A); the 13 pull-ups are turned (+3V3 pads at the rear) and the first eight centred on U1's rear pin row; the script draws
the +3V3 link along the pull-ups and the fan from R5-R12 to COL0-COL7. Without the last two the strip router left 11 to 31
connections open in every one of five runs. "no room for a GND via" warnings in the strip are harmless (those pads reach GND by
track; DRC shows 0 unconnected).
**Silkscreen pass = `tools/silk_keys.py`** (new; `route_keys.py` runs it at its end, or alone on a routed board): references
1.0 / 0.15 mm, every visible non-switch reference that touches a pad, a hole, other silk or another reference moves to the
nearest free spot. No `silk_overlap` or `silk_over_copper` warning is left on any of the three boards.
**Not looked at by eye**: none of the three boards has been opened in KiCad since routing. The strips are autorouted and look
untidy (many vias on `right` between U1 and U2); they pass DRC, tidy by hand only if wanted.
**M2 session 4 done (2026-11-13): hub tower section in FreeCAD, hub parts chosen, hub-core / hub-conn / battery placed.
`tools/pcb_check.sh hub-core hub-conn battery`: 0 errors, 0 parity on each (79 / 499 / 26 connections open: not routed).**
**The user has not looked at the three key boards yet** (asked how; the answer was given at the end of session 4: open
`hardware/<name>/<name>.kicad_pro` in KiCad, PCB editor, Inspect > Design Rules Checker, View > 3D Viewer). Their remarks are still owed.
**User decisions (options UI)**: buttons = **NKK UB on leads** (rev 8's UB16 latching / UB15, JST XH plugs on the core board, core
board 94 x 77 mm); Pico spring pins = **long discrete pins, Pico on standard sockets**: Mill-Max 0929-7-15-20-75-14-11-0
(catalogue page in `build/ds/pogo/`); stack = **rev 8's Samtec ESQ stack-through, 17.5 mm between the boards** (the same socket on
both boards, both on top, the core's tails go down into the connector layer's socket); **module-port receptacle = Amphenol
12401548E4-2A** (horizontal, hybrid). **Found: the JAE DX07S024WJ1R350 drawn at M1 is an upright receptacle** (A and B rows on
opposite sides of the body); replaced on hub-conn and port-module (`sch_hub.py`, `sch_keys.py`, same pad names, ERC 0, checks pass).
Carried over from rev 8 without a new question: tower 100 mm outside, boards 94 mm, screw holes, BC4AAPC place, chain seam parts
in 2x8 (Samtec DW-08-17-T-D-254 riser, cap board, Mill-Max 827-22-016-10-004101 strip, 1578 target discs).
**Geometry = `mech/hub/hub_geom.py`** (plain data; read by the CAD section and the placement script; change positions only there).
**CAD section = `mech/hub/build_hub.py`** (`freecadcmd mech/hub/build_hub.py`; boards, connectors, tall parts, standoff places, a
plain tube for the shell; report in `build/mech/hub/hub-section.txt`, model `hub-section.FCStd` / `.step`; freecadcmd swallows
`print`, the script uses `App.Console`). Shells, lips, magnets, lid are M3. Its checks: chain pins compressed 1.14 of 2.29 mm; holder
2.0 mm under the board above; 7.3 mm over the 220 uF cans; core tails 4.14 mm inside the lower socket; no clashes.
**Tight spots to check on real parts**: the Pico spring pins are compressed 1.15 mm of a 1.40 mm stroke with the Pico underside at
11.04 mm (8.5 mm socket + 2.54 mm spacer): 0.25 mm before bottoming, so measure the real socket stack (a 0.3 mm taller socket is
better than a shorter one); TP2 / TP3 are 2.0 mm apart and the pin body is 1.83 mm: 0.17 mm between the D+ and D- pins; TP
positions are taken from KiCad's `RaspberryPi_Pico_W_SMD` footprint (check on the Pico 2 W drawing); receptacle origin 4.7 mm
from the board edge is a guess (`pcb_hub.py` `RECEPTACLE_EDGE`, Amphenol drawing); its 0.4 mm holes in 0.65 mm pads need a rule
exception (0.1 mm annular ring: ask JLCPCB at the order); the BC4AAPC footprint is 60.2 x 62.4 mm, deeper than rev 8's 57.2 mm
body, so the chain moved to y = 20 / 29; the lookup could not find the Mill-Max 827 drawing again (2x8 strip and its
insulator length unconfirmed).
**Placement = `tools/pcb_hub.py [--force] [board ...]`** (KiCad's Python, header has the command): fixed parts from `hub_geom.py`,
the rest packed group by group into zones (the symbol field `Group`, written by `sch_hub.py`: port A-C, pack 1-5, sense, switch,
conv, misc); all SMD on top, only the chain target pads underneath. It checks and stops on: stack pin n above pin n, chain target
pad n over strip pin n (connector layer and battery), spring pins on TP2 / TP3 / TP6. New footprints (`gen_kicad.py`):
`SpringPin_MillMax_0929_THT`, `PogoTarget_2x08_P2.54mm`. Rule exceptions are in each board's `.kicad_dru` (pads inside one footprint
0.13 mm; spring pins under the Pico's courtyard; receptacle pins). **The packing is a first, DRC-clean placement, not a layout**:
about half of hub-conn is free; the converter (input and output capacitors at the pins, AGND / PGND at the VCC capacitor), the
port clusters and the pack inputs are to be arranged for routing in the routing session, and 2 layers may not be enough for hub-conn.
**pcbnew notes**: `Flip()` on a footprint that is not on a board crashes KiCad's Python (macOS crash dialog; the user saw three);
for a flipped footprint a local point (x, y) lands at (x, -y) turned by the orientation.
**M2 session 5 done (2026-11-14): hub-conn arranged, hub boards routed, cap board added.**
**`tools/pcb_check.sh hub-core battery chain-cap hub-conn`: 0 errors, 0 parity, 0 unconnected on each.** hub-conn came out clean
on the second try of `tools/route_hub.sh hub-conn 3`; no track is on its GND plane layer. Warnings left on hub-conn: 4 dangling
vias and 10 dangling track ends (autorouter leftovers, harmless, to tidy), 11 `hole_to_hole` (vias under 0.5 mm hole to hole:
tidy or check against JLCPCB's own limit), silkscreen.
**The user has still not looked at the three key boards** (asked through the options UI: "not looked at yet"); remarks stay owed.
**User decision (options UI): `hub-conn` has 4 copper layers** (top parts and signals, inner 1 an unbroken GND plane, inner 2 power
trunks and signals, bottom signals; all SMD still on top). `hub-core`, `battery`, `chain-cap` stay 2-layer.
**Arrangement of hub-conn = `tools/pcb_hub.py` `hub_conn()`** (numbers at `CONV`, `COL_*`, `TRUNK_Y`, `PLUG_ZONE`; described in spec
§3a): fixed parts by name (`put`, `sel` picks a part by its nets), the small rest packed into zones (`pack_k`, wider gaps for SOT
parts, a part that does not fit is tried turned). Converter as the TPS552892 datasheet layout; five pack columns (west to east
packs 3, 2, 1, 4, 5: the order the chain comb gives); port clusters behind the receptacles; the pack bleeder resistors sit at
the rear beside their FETs; a strip in front of the host-port header is kept free for its plug.
**Routing = `tools/route_hub.sh <board> [tries]`** (or `route_hub.py <board>` on a board fresh from `pcb_hub.py --force`; KiCad
closed; hub-conn about 10 minutes a try). hub-core and battery: Freerouting alone, then GND pours. chain-cap: 64 scripted
segments, no autorouter. hub-conn, in this order: (1) the heavy copper, scripted and locked (chain comb, pack columns, VBAT bus,
SYS node, VBUS_IN, converter, +5V trunk, port VBUS, receptacle escape; the script header explains each); (2) a GND via beside every
SMD GND pad; (3) Freerouting for the thin nets on F, In2 and B; (4) GND plane on In1, GND pours on F, In2, B; (5) the finishing
pass, repeated until nothing changes: `drop_violators()` removes autorouted segments KiCad's DRC reports for clearance, then
`finish()`, a small maze router (0.1 mm grid, 0.05 mm for short gaps, 0.2 mm tracks, 0.6 / 0.3 vias), closes what DRC lists as
open (Freerouting leaves 3 to 12 connections open on every run, different ones each time). `route_hub.py hub-conn --finish`
runs only step 5 on a routed board.
**What cost time, so it is not found again**: a track keep-out over In1 makes Freerouting place no via at all; In1 as `type power`
is ignored (it routed 623 segments there); **taking In1 out of the DSN** (layer entry and every pad / via shape on it) works and
KiCad still imports the vias as through vias. Imported vias get the net class drill (0.4 mm in a 0.6 mm via): reset after import.
Freerouting's 0.15 mm lands a hair under KiCad's: 0.16 in the DSN. It knows neither KiCad's edge clearance nor the receptacle
pegs' hole clearance: `RT_` rule areas for the run, removed afterwards. A second Freerouting run on its own result starts over.
`id()` of a pcbnew pad is not stable between loops (use reference + pad number). **Tried and switched off, both still in the
script**: `fanout()` (a stub out of every fine-pitch pin: Freerouting then leaves about 30 open) and rip-up in `finish()`
(`RIPUP`: it tore up the tracks round the stack connector, 9 open became 18). Wider gaps between SOT parts at the rear helped;
in the pack columns a wider gap shuts a supervisor's GND pin in (`STAGE_GAP_IC`). **At the receptacles two things decided it**: the port's VBUS bar on In2 has to run close in front of the A
row (under a bar no via fits, and the A row's signals need their vias between the row and the ESD arrays, which now sit 1 mm
further back), and a lone pad may end on any other pad of its net in `finish()`. The east-end pad A11 (MOSI) is still the one
that fails most often; a failed try shows it as 1 or 2 open. The receptacle's B pins stand 0.15 mm apart:
of the rear row only the pins beside the two wide gaps get out north, LED data and CC2 go south round the shell pin and the peg.
**Limits and open points on hub-conn (also in the spec)**: AGND is not a separate island (own vias to the plane; to judge at the
PCB review); inner copper is 0.5 oz by default, the 1.2 mm pack trunks on In2 want 1 oz (order option, D7); the +5V trunk crosses
the whole board on In2, so signals to the ports cross it on F or B; hub boards have no silkscreen pass yet (`silk_overlap` and
`silk_over_copper` warnings on hub-conn; `silk_keys.py` is written for the key boards); **none of the four boards has been
opened in KiCad**, only two rendered images were looked at; the autorouted parts will look untidy.
**Cap board = `hardware/chain-cap`** (new project; `.venv/bin/python tools/sch_hub.py --only chain-cap` writes one schematic and
verifies the rest; nets `LINE1`-`LINE16`; `pcb_hub.py` checks its holes against the battery board's riser pins and its spring
pins against the target pads). Still to confirm: the Mill-Max 827 strip's drawing (the footprint is a plain 2x8 header pattern).
**M2 session 6 done (2026-11-14): `port-module` placed and routed, hub boards tidied and given their silkscreen pass.**
**`tools/pcb_check.sh left right numpad hub-core hub-conn battery chain-cap port-module`: 0 errors, 0 parity, 0 unconnected on
all eight.** Warnings left: hub-conn 1 `via_dangling` + 2 `hole_to_hole`, port-module 1 `hole_to_hole` (below); no silkscreen warning anywhere.
**User decisions (options UI, 2026-11-14)**: **hub-conn inner copper 1 oz** (order option, goes into D7); **`port-module` has 4
copper layers** (as hub-conn: every signal sits twice on the receptacle, on opposite sides, and must be joined across it; on 2
layers the joins do not fit in the 5.5 mm between receptacle and bay header). **The user has still not looked at the key
boards or the hub boards in KiCad** ("not looked at yet"); remarks stay owed.
**`port-module` = `tools/pcb_port.py`** (placement; KiCad's Python, header has the command) **+ `tools/route_hub.sh port-module`**
(place, route, tidy, silkscreen, check; clean on the first try, about a minute). Board 30 x 23.5 mm in the bay frame of
`pcb_keys.py` `BAY` (a -15..15, t 1.5..25, 1 mm fillets), M2 holes at the bay screws, 2x6 socket J2 on the UNDERSIDE (flipped,
270 degrees: pin n over header pin n), receptacle mouth to the rear, origin `RECEPTACLE_EDGE` (4.7 mm, still a guess) inside the rear
edge, midway between the screws; ESD arrays left and right of it, regulator and TVS at the header's +5V end, pull-ups and
the CS capacitor in the strip in front of the header; all SMD on top. **The script checks the socket pins and holes against
the bay header and bay screws of the three routed key boards** (worst offset 0.005 mm, not mirrored). Copper
(`route_hub.py` `port_module_copper`): the hub's receptacle escape turned by 180 degrees with the module's nets; differences:
MISO and MOSI leave side by side on the bottom at 0.15 mm (inner 2 carries the +5V bar on that side), +5V from the two VBUS
through-pins on an inner-2 bar (1 mm for 2 mm, then 2.2 mm) and a 2 mm trunk to header pins 2 and 1. Inner copper there is
0.5 oz unless the order says otherwise (not asked; `right` draws up to 1.87 A).
**Tidy pass = `route_hub.py <board> --tidy`** (new; also runs at the end of every 4-layer routing): removes signal stubs and
unlocked vias that end in nothing (escape stubs the autorouter did not use), pushes apart via pairs with holes under 0.5 mm
where the push stays clear of other copper. hub-conn: 19 stubs and vias removed, 9 pairs pushed, the port VBUS vias now both
join the inner-2 bar (ports A and C; **at port B a DET_B track is in the way on the routed board, so one of its two VBUS vias
still carries nothing**: the `via_dangling` warning; `rail_5v` is fixed for the next routing). The remaining `hole_to_hole`
pairs (0.49 mm against our own 0.5 mm margin, a locked GND via each) have no room to move: check against JLCPCB's real limit
at the order.
**Silkscreen pass on hub and port boards = `tools/silk_keys.py <board>`** (generalised; `route_hub.sh` runs it): references
moved to the nearest free spot (hub-conn 128, up to 4.6 mm from the part), **hidden where there is none** (hub-conn: Q21 R4 R6
R64 R75 R79 R81 R82 U15 U19; port-module: R3; the fab layer and the assembly files still name them).
(After session 6 `usb-port` was still empty and had no place in the tower; done in session 7, below.)
(Session 7 settled this: see the next block.)
**M2 session 7 done (2026-11-14): tower grown to 114 mm, `usb-port` placed and routed, KiCad file formats fixed.**
**`tools/pcb_check.sh left right numpad hub-core hub-conn battery chain-cap port-module usb-port`: 0 errors, 0 parity,
0 unconnected on all nine.** Warnings: hub-conn and port-module as before; usb-port 2 `silk_edge_clearance` (the receptacle's
own outline at the board edge).
**User decisions (options UI and chat, 2026-11-14)**:
- **Tower 114 x 114 mm outside** (was 100): the stack connector left no free rear wall for the host port. It grew to the
  rear (14 mm) and the sides (7 mm each); **the front wall and the module ports did not move**, so the origin of
  `hub_geom.py` stays on the axis of the 94 mm boards and the tower's own axis is at y = 7 (`AXIS_Y`).
- **`hub-conn` is 108 x 108 mm** (outline only; no part and no track moved). **`hub-core`, `battery`, `chain-cap` keep
  their 94 mm outlines** and sit forward in the shell with 15 mm of air behind them: my reading of "tower bigger", shown to
  the user in FreeCAD and accepted with "all looks good"; whether they grow is open for M3.
- **`usb-port`**: rear wall, in the new rear strip behind the stack connector, receptacle facing the rear, on **two M2 x 3 mm
  threaded standoffs standing on hub-conn** (two new holes in hub-conn), board **38 x 15 mm, all parts on top, 4 copper
  layers**; cable to hub-conn's header kept (both plugs in the open).
- **Core board screws moved onto the screws of the boards below** (`CORE_XY = MOUNT_XY`, +-43.5 / +-20; were y -26.5 / 26):
  hub-core placed and routed again (`tools/route_hub.sh hub-core`, clean on try 1).
- **port-module inner copper 1 oz** (as hub-conn; D7). `usb-port` inner copper is taken as 1 oz too (**not asked**).
- **KiCad files must be in the installed KiCad's format** (below).
- **The user's look at the boards**: after first opening the rev 8 projects under `archive/rev8/hardware/` by mistake
  (the "expansion" board with no outline is rev 8's), the user looked at the rev 9 renders and the FreeCAD section and said
  "all looks good". The per-board list of what to look at was given in session 7's chat; no change was asked for except
  the core screws. KiCad has rewritten five `archive/rev8/.../*.kicad_pro` files on opening them: left uncommitted, not ours.
**Geometry**: `mech/hub/hub_geom.py` (`OUTSIDE`, `FRONT_Y`, `AXIS_Y`, `REAR_Y`, `CONN_*`, `UP_*`), section
`mech/hub/build_hub.py` (exit 0; new checks: usb-port 3.0 mm behind the stack socket, 0.5 mm to the rear wall, mouth flush
with the wall face, cable plug 6.1 mm under the expansion header's pins, standoff 0.9 mm from the receptacle's shell lug).
**hub-conn's new outline without routing again = `route_hub.py hub-conn --reoutline`**: moves the four edge lines, adds the
standoff holes, grows the four GND zone rectangles in the file text, refills. `pcb_hub.py` draws the same outline and holes on
a fresh placement. **pcbnew notes**: removing drawings from a loaded board made the next `GetFootprints()` crash; remaking
zones with `gnd_pours()` on a loaded board that already had zones failed (`Outline()` came back untyped): hence the in-place edits.
**`usb-port` = `tools/pcb_port.py` `usb_port()` + `tools/route_hub.sh usb-port`** (place, route, tidy, silkscreen, check;
clean on the first try, about a minute). In hub coordinates (KiCad x = 100 + x, y = 100 - y): outline x -47..-9, y 46.49..61.49;
receptacle J501 (GCT USB4085, through-hole) on x = -20, mouth flush with the wall's outer face (2.51 mm beyond the board
edge, from KiCad's footprint: **check on the GCT drawing**); standoff holes at x = -28 and -12, y = 57.5; cable header J502 at
the front edge, mating face to the front; KTS1693 behind it; protection parts in a row in front of the receptacle.
**Scripted copper (`route_hub.py` `usb_port_copper`, header explains it)**: the KTS1693's six OUT and six IN balls each form
one connected patch, so each is a mesh of 0.22 mm tracks from land to land leaving on its own side (OUT to four 0.8 mm vias,
IN to six 0.6 mm vias), no via under the chip; VBUS_CONN 2 mm on inner 2 from the receptacle's pin pairs to the IN patch;
VBUS_LOCAL 1.2 mm on inner 2 behind the header's pads with a via and stub at pins 1, 6, 11; D+ / D- pairs crossed between
the receptacle's rows (top / bottom); CC2 out through the lane between the rows; rule areas (top and bottom) under the
standoffs. The rest is autorouted. **Open on usb-port**: the 0.22 mm lands and 0.18 mm gaps of the KTS1693 against JLCPCB's
stated limits (not looked up: ask at the order or pick their finer process); references are far from their parts in places
and three are hidden (D501 D503 U502); the USB4085's 0.45 mm hole-to-hole has a rule exception as the Amphenol part has.
**KiCad file format (user, 2026-11-14: "make sure it doesn't happen again")**: the generated schematics carried a KiCad 9
format stamp (written by `kicad_sch_api`), and KiCad 10 said so on opening. Now: `schlib.to_current_format()` re-saves every
generated schematic with `kicad-cli sch upgrade` (called by `sch_keys.py` and `sch_hub.py`); `gen_kicad.py` runs
**`tools/kicad_format.sh`** (upgrades everything under `hardware/` except the vendored kiswitch) after writing stubs;
**`tools/kicad_format.sh --check` is the first step of `tools/kicad-check.sh`** and fails on any old-format file. All ten
schematics and the usb-port board were upgraded; ERC, netlist checks and parity are unchanged (0 everywhere).
**MCPs (user asked why they were not used)**: scripts stay the source of every board and of the section; **the FreeCAD MCP
is used to show the user the model before a mechanical decision** (done for the tower: preview document "hub", objects
`NEW_*`) and the KiCad MCPs for views and checks. Say so at once when a bridge does not answer (it was down at the start).
**M2 session 8 done (2026-11-14): plates made, independent PCB review done, its copper findings fixed; its placement
findings are open.** `tools/pcb_check.sh` on all nine boards: 0 errors, 0 parity, 0 unconnected (warnings as before; hub-conn's
`via_dangling` is gone); `tools/kicad-check.sh` exit 0; plates DRC 0 errors, 0 warnings.
**User decisions (options UI, 2026-11-14)**: plates keep the **key board's outline with the bay cut away** (not key field
only); **plate FR4 1.6 mm** (spec said 1.5); **usb-port inner copper 1 oz**; **hub-core and battery stay 94 mm**: the user
first chose "grow to 108 now", saw it in FreeCAD (outline only, no part moved) and answered "Back to 94 mm": decide at M3.
**Plates = `tools/pcb_plate.py [left right numpad]`** (KiCad's Python; `--check`, `--dump` for a FreeCAD preview, `--field-only`
for the rejected variant) writes `hardware/plate-<name>/`. From `layout/keys.json` and `pcb_keys.py` `frame` /
`strip_frame` (new: the strip frame and bay centre, factored out of `place_strip`); holes, the spare header and the
checks are read from the routed key board, so **re-run it after a key board is placed again**. 14.0 mm cut-outs, 0.5 mm
corners (my choice: Cherry's figure for a machined plate; the M0 test cell's 14.1 mm was FDM), Cherry stabiliser cut-outs
(7 x 12.7 mm with a 3.5 x 1.2 mm wire notch, from memory of the Cherry drawing: **check one stabiliser on the first plate**),
17 mm dial opening (provisional). Plates have no schematic: `kicad-check.sh` skips ERC for them, `pcb_check.sh` (parity)
is not for them; the script runs its own DRC.
**PCB review (Opus, read-only, files only; 14 findings).** Found correct: all 40 Pico pins against the Pico 2 W pinout,
the RP2350 functions and `hub-pinmap.json`; stack, bay, chain and cable-header mating pin for pin from pad coordinates;
the USB-C wire plan in both plug orientations; hand-drawn footprints against their datasheets (TPS552892, CSD25483F4,
CSD25402Q3A, SQ4184EY, LM74610, TPS3840, TPS22918, TPS25810, KTS1693, USB4085, SK6812MINI-E reverse mount); matrix,
diodes and LED chain against `keys.json`; LED bus drop 0.10 V on `right`.
**Fixed (`route_hub.py` `power_areas` / `add_areas`; on a routed board `route_hub.py <board> --power-areas`; also part of
every new routing)**: (1, must-fix) TPS552892 power pins left through 0.25-0.4 mm necks: copper areas for SYS, +5V, SW1,
SW2 and two PGND vias; (2) port VBUS areas on top and inner 2 on hub-conn, +5V area on inner 2 on port-module; (3)
TPS25810 exposed-pad vias where there was room (three each from the next routing: `rail_5v`); (7) battery pack-line vias
1.5 / 0.9 mm. Zones made with `pcbnew.ZONE` on a loaded, routed board worked here (session 7's failure was with remaking
existing zones). Copies of the boards before the change: `build/route/`.
(The review's placement findings 4-6 and item 8 were closed in session 9, below.)
**To check on real parts or drawings (review 9-14)**: Amphenol 12401548E4-2A: drawing now in
`build/ds/amphenol_12401548e4-2a.pdf` (pin order A1..A12 with B12..B1 on the same ends, as the footprint; it does not
mark the mouth side or the tail length, so **handedness and the 2.0 mm between the battery holder and hub-conn's
underside under ports A and B are still to check on a part**); Pico 2 W: datasheet names TP2 = USB DM, TP3 = USB DP, TP6 =
BOOTSEL, the positions match its figure, which pad is which comes from KiCad's footprint: buzz TP2 / TP3 against the
micro-USB shell pins before first power; BC4AAPC polarity (as before); TVS2200 pinout confirmed (`build/ds/tvs2200.pdf`:
1-3 GND, 4-6 IN, as drawn); **USBLC6-2 datasheet could not be downloaded** (st.com errors): put it at
`build/ds/usblc6-2.pdf` from https://www.st.com/resource/en/datasheet/usblc6-2.pdf and check pins 1 / 6 = I/O1, 3 / 4 =
I/O2, 2 = GND, 5 = VBUS; fab questions: KTS1693 0.22 mm lands, CSD25483F4 0.15 mm lands, 0.49 mm via pairs, target discs
on the underside (two-sided assembly). Firmware notes from the review: Pico VBUS pin is not wired (do not gate USB on
its VBUS sense); never plug the Pico's own micro-USB while the hub's host port is in use; JST GH cable wired 1:1.
**M2 session 9 done (2026-11-14): the review's placement findings closed, five boards placed and routed again, plates
re-run, fab outputs written.** `tools/pcb_check.sh left right numpad hub-core hub-conn battery chain-cap port-module usb-port dial`:
**0 errors, 0 parity, 0 unconnected on all ten**; plates DRC 0 errors, 0 warnings; `tools/kicad-check.sh` exit 0 (ERC 0, netlist
and cross-board checks 0 failed). Warnings left, all in the fab notes: hub-conn 3 `hole_to_hole` (via pairs 0.47-0.48 mm, no
room to push), port-module 1 `hole_to_hole`, usb-port 2 `silk_edge_clearance` (the receptacle's own outline).
**User decisions (options UI, 2026-11-14)**: **move each key LED's 100 nF to the LED** (new cell pattern); **AGND as a quiet
corner on the plane**, no separate island; **add a 1 uF 0603 at the TPS552892's VCC pin, now** (the 22 uF 1210 cannot come
nearer than 2.4 mm). Measured results (pin to capacitor pad, centre to centre) are in spec §2 and §3a.
**Key boards** (`tools/pcb_keys.py`, `tools/route_keys.py`): `CAP_AT = (4.7, 3.7)`: the 100 nF stands between LED and diode,
LED data passes between its pads; +5V_LED still enters each cell at `IN_5V` (where the capacitor's pad used to be) and wraps
south of the window; the capacitor's GND via (`CAP_VIA`, in line with the switch's east peg hole) is **added after the strip
router by `stitch()`** (36 / 52 / 22 at the wanted spot, except `left` CL32: no room, grounded by the pours only). The
expander's 100 nF is placed from pins 9 / 10 (`DECOUPLE_T`), `decouple()` draws the two links. **The strip router is followed
by the hub boards' finishing pass** (`route_hub.py` `finish()` / `drop_violators()`, made to work on 2 layers, rule areas such as
the LED windows are obstacles, clearance 0.2 mm): `left` and `right` were clean on try 1, `numpad` on try 2 (before the pass was
added). `tools/route_board.sh <name> [tries]` as before.
**What cost time, so it is not found again**: (1) a GND via and track drawn at the LED capacitor BEFORE the strip router made it
leave 2-5 row links open on every run: Freerouting counts fixed GND copper on a pad that `freeroute()` strips from the GND net
as a violation (111 against 23 per board) and gives up on connections nearby; the old cell had the same on two pads per key and
got away with it. Anything that grounds a field pad goes in after the router. (2) The rows come down from the expander on the
front side through the lanes beside the switches' peg holes and land on a via between the LED and the diode: keep (5.4-5.9,
5.9-7.5) of the cell free on the back and no via in those lanes. (3) Measured in scratch copies: the session 8 design routed
clean on try 1, the new cell with the old expander capacitor on try 2, with the capacitor in front of the expander 1 try in 4:
hence the finishing pass, not more tries. (4) Moving the expander 1.3 mm rearwards did not help. (5) pcbnew: a board loaded
from a file that then has tracks removed gives no track list any more (`GetTracks()` fails): `route_keys.py` saves and loads
the board again after each finishing step. (6) The strip router leaves short pieces thinner than 0.15 mm: set to 0.15 mm, not
wider (wider makes clearance errors).
**hub-conn** (`tools/pcb_hub.py` `hub_conn()` / `port()`, `tools/route_hub.py` `converter()`, `decoupling()`, `rail_5v()`,
`power_areas()`): converter corner west of the chip (1 uF at pin 18, 22 uF below it, 470 pF, 12 k + 15 nF column, FB divider;
all GND vias east of x = 57.8, clear of the +5V trunk on inner 2); 74AHCT125 placed by name with its 100 nF at pins 12-14;
each buffer's 100 nF beside pin 14; each TVS0500 at the port's VBUS vias (top VBUS area drawn down over its pads). New helper
`Cu.nearest()` (pin to the capacitor placed beside it). `sch_hub.py`: the 1 uF (`FP_C0603`), so capacitor numbers above C38
moved up by one (C39 = the 1 uF, C40 = 15 nF, C41 = 470 pF). **Tidy bug found and worked round**: `tidy()` removes a via that
lands in the middle of a wide trunk as "loose" (PACK3 at D18: three tries of five ended with that one link open); `main` now
runs `finish()` once more after the tidy pass; hub-conn was then clean on try 1. On an already routed board:
`route_hub.py hub-conn --finish`, never `--tidy` alone.
**usb-port**: the KTS1693's 100 nF beside its west ball column (`pcb_port.py` `USB_PARTS`, `usb_port_copper`), clean on try 1.
**dial**: its routed board still carried the 1N4148W value and part number on D901; fields set to the schematic's BAT43W
(parity 0). **`tools/kicad-check.sh` now fails on DRC errors only** (kicad-cli counts warnings as violations: with the known
warnings it had exit 1 on the committed boards too, the "exit 0" noted after session 8 was wrong).
**Fab outputs = `python3 tools/fab.py [board ...]`** (new): for all thirteen boards `build/fab/<board>/` with
`<board>-gerbers.zip` (Gerber X2, Excellon with plated and non-plated holes apart, drill maps), `<board>-cpl.csv` (placement,
JLCPCB column names), `<board>-bom.csv` (from the schematic, grouped, part numbers as drawn, **no distributor numbers**),
`fab-notes.txt`; `build/fab/README.md` sums them up. `build/` is not committed: the script and its `BOARDS` table are the
source (**inner copper 1 oz on hub-conn, port-module, usb-port; plates 1.6 mm FR4 without copper; boards per keyboard; the
questions for the board house**). A board with a DRC error, an open connection or a parity error is not exported. Not in the
outputs: surface finish, mask colour, quantities (the order, D7); rotation offsets for JLCPCB's placer are not applied (check
in their viewer).
**Open after session 9**: BOM with European sources and the costed quote (roadmap M2 step 5; sourcing is parked by the user,
so the M2 exit check "the user approves the quote" is open); FB on hub-conn is about 8 mm long (not a review finding); nobody
has looked at the five re-routed boards in KiCad (the finishing pass's tracks are 0.2 mm and take odd paths; they pass DRC).
**No mechanical change this session** (no outline, hole or part-height change), so nothing was shown in FreeCAD.
**M3 session 1 done (2026-11-14): numpad shell as a FreeCAD script, D8 and fastening decided, hub boards stay 94 mm.**
**No hole or outline moved: no board has to be placed or routed again.** The six M2 holes of `numpad` are final as routed
(each has room for a 6.4 mm boss: nearest pad 3.95 mm from a hole centre).
**User decisions (options UI, model shown in FreeCAD first)**: **top screws into inserts**; **negative tilt = screwed-on
front feet, swappable 4 / 7 degrees, flat bottom** (the user's own wording); **tenting = separate tent base** per alpha half;
**palm rest separate, attachable**; **hub-core and battery stay 94 mm** (final). Spec §2a.
**New requirement (user, 2026-11-14, said during the session): the modules must also talk to the base wirelessly, and the
wired and wireless parts must both be in the final hardware design before the user tests anything; software stack open
until the hardware exists.** Recorded as roadmap **M3b** and spec §1 / O10; **nothing of it is designed**, and it was not
asked where it goes in the order of sessions. It can change the bay cover and the tray (pod + cells), so **no full tray
print before M3b's shell step**; the fit pieces below stay valid (seats, bosses, bay heights with the wired port board).
**Scripts**: `tools/case_dump.py [names]` (KiCad's Python, command in its header) writes `build/case/<name>.json` from the
routed key board, `pcb_keys.py` and `pcb_plate.py` (re-run after a key board is placed again; checks the bay screws sit on
board holes); **`mech/case/build_case.py`** (`CASE_MODULE=numpad /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd
mech/case/build_case.py 2>&1 | grep -a "numpad:\|CLASH\|clash\|valid\|xception"`: the STEP writer floods the terminal otherwise)
writes `build/case/numpad/`: `report.txt`, `numpad-case.FCStd` / `.step`, STL of `tray`, `cover`, `spacers`, `sleeves`,
`tilt4`, `tilt7` and the fit pieces `fit-bay` (rear inner corner of the tray with both bay bosses) and `fit-front` (front
outer corner: boss, wall, foot recess). In the GUI: `os.chdir(repo); exec(open("mech/case/build_case.py").read(),
{"__name__": "case"})` fills document `case_numpad`. Parameters at the top; 14 clash pairs checked, 0 clashes.
**Numbers**: tray 88.6 x 154.4 x 14.0 mm; board 6.4-8.0, plate 11.4-13.0, port board 19.04-20.64, cover top 27.62 (cap tops
about 30.5); 36 support posts; plate screws M2 x 10, bay screws M2 x 22 (3.0 mm in the insert), tilt bars M2 x 6 into two
inserts set from below (found by a grid search for free spots near the front edge); tilt bars 9.3 / 16.4 mm high at the screws.
**Fit print first (not printed yet)**: `numpad-fit-bay.stl`, `numpad-fit-front.stl`, `numpad-cover.stl` (upside down, the
cable opening bridges 13.5 mm), `numpad-spacers.stl`, `numpad-sleeves.stl`. To check on them: insert holes 3.2 mm, 0.3 mm
board / plate clearance, the cover's 0.8 mm front skirt (0.45 mm behind the F-row caps, 0.25 mm from the port board: the
tightest spot; widening it means moving the port board's front edge = port-module placed and routed again, not done).
**Assumed, to check on parts**: 11.04 mm key board to port board (8.5 mm socket + 2.54 mm header body); receptacle 3.26 mm
high on the port board with its mouth at the board edge (Amphenol drawing does not show it); Bumpon SJ5302; Ruthex M2 x 4.
**Not done in session 1**: `left` and `right` shells (the script is general but only run for numpad; `right` needs the dial
board's mounting, `left` / `right` the tent base and palm rest joints); the tent angle (measure the K860); tilt bar with
tenting combined; hub tower shell and the seam test print (roadmap M3 step 2).
**M3b session 1 done (2026-11-14): the wireless decisions; block diagram and place in the shell in spec §2b. Nothing
is drawn (no schematic this session). No hole, outline or bay moved: no board has to be placed or routed again.**
**User decisions (options UI; the numpad shell with each cell placement shown in FreeCAD)**:
- **Pod = the bay board, radio only**: soldered nRF52840 module (MDBT50Q class), 2x6 socket and two M2 holes as the
  port board, LED data level shifter, **USB-C (USB 2.0) for flashing + SWD pads**. The user asked for the radio on an
  add-in board so that a dead radio is swapped alone; a card stacked in the bay was shown as 6-8 mm too tall, so the
  bay board itself became that board and the power parts moved out.
- **Power board at the cells**, 6-wire lead to the pod (+5V_LED, +3V3, 2 x GND, EN_5V, VBAT_SENSE); input 4.0 to
  about 10 V so one board takes 4 or 6 cells; 3.3 V always on, **5 V for LEDs capped at about 0.5 A, off by default**.
- **6 AA on `left` and `right`, 4 AA on `numpad`** (user's own wording).
- **Cells in a rail along the rear edge and the outer side** (user's own choice; offered and rejected: rear pack,
  base under the module, side only, front + side; the user's first wish, cells under the module, was withdrawn
  after the 19 mm height cost was shown). Rail 19 x 19 mm, single file; numpad 107.6 x 173.4 mm with it.
- **Hub listens with the same pod on a passive carrier** on the core's expansion header (GP0 / GP1 = UART0; SP1-SP4
  reach no Pico pin); hub-core and hub-conn unchanged.
**Preview = `mech/case/pod_preview.py`** (envelopes only; in the FreeCAD GUI: open `build/case/numpad/numpad-case.FCStd`,
then `exec(open("mech/case/pod_preview.py").read())`; objects `RAIL_*`, `POD_*`). The numpad document in the GUI was
left open with the preview, not saved.
**Found, open**: `left` holds only 5 cells in single file (side 3, rear 2 beside the power board); converter parts
are candidates from memory (TPS629210, TPS63070 family, MDBT50Q-1MV2: read the datasheets before drawing); the power
board's 48 x 14 mm is a guess. **Not asked yet (ask at the schematic session)**: pack on / off switch, cell holders
or printed pockets with springs, lead connector family, 32 kHz crystal, rail joint to the tray (with tilt bars and
tent base), the sixth cell on `left`.
**Not mine, left uncommitted**: `hardware/hub-conn/hub-conn.kicad_pro` changed during the session (KiCad rewrote it,
as it did the five rev 8 project files).
**M3b session 2 done (2026-11-14): schematics of `pod`, `pod-power`, `hub-radio` by `tools/sch_pod.py`; ERC 0 on
all three; netlist checks 123 / 59 / 43 assertions, 0 failed; pin map `firmware/pod-pinmap.json`; independent review
(Opus) closed. No key board, hub-core or hub-conn file changed; nothing is placed or routed again.** Circuits,
values and the review's outcome: spec §2b.
**User decisions (options UI)**: slide switch on the converters' enables; printed cell pockets with bought
contacts; JST GH lead; crystal fitted **and a roomier pod board** (user's wording; not yet said how: to the rear
over the rail is the only direction that leaves the key boards alone; show it in FreeCAD first); **sixth cell on
`left`: user proposes a wider left shell with the spare strip kept for later LEDs / buttons** (not modelled, my
estimate is about 20 mm; show in FreeCAD at left's shell).
**Added by me, not asked, each reversible in the generator (told to the user in the session's summary)**:
TPS2553 hardware cap on the LED rail (475-565 mA); pack cut-off divider on the 3.3 V converter's enable **with a
top resistor per cell count** (`UVLO_TOP`, 6 cells drawn; costs about 3.6 uA while on); status LED on the pod;
2x5 1.27 mm Cortex debug header instead of bare pads; JST XH for the pack; test pads; CS / SCK / INT of the
carrier on SP1-SP3; 10 V gate Zener and 47 uF can on the pack rail (review).
**For the board session**: draw footprints for TPS630701 RNM (VQFN-15 2.5 x 3, `build/ds/tps63070.pdf`),
XGL3530-222 and XFL4020-152 (download the Coilcraft drawings); `sch_pod.py`'s footprint check lists exactly these
three as missing and fails on any other. The pod's 2x6 socket and the carrier's 2x5 socket go on the underside
(mirror rule above). MDBT50Q: antenna end at a board edge, no copper on any layer under it (3.8 mm), pad pitch is
only in Raytac's separate footprint guide (KiCad's `RF_Module:Raytac_MDBT50Q` is assigned: check it against that
guide). The 47 uF can is 6.3 mm in diameter and 5.8 mm high: check it against the rail's inside.
**For the firmware (M4 / M6)**: UICR PSELRESET must select P0.18 or the reset button does nothing; hub firmware
must not start I2C0 on GP0 / GP1 with the carrier fitted (`hub-pinmap.json` still says I2C0); LED data low while
a key board's LED rail is off; LED budget under 450 mA on battery; EN_5V off at about 1.1 V per cell.
**To check on parts**: USBLC6-2 pinning (datasheet still not on disk); the 32.768 kHz crystal's 12 pF (Raytac's
figure, read from an image by the lookup agent; Nordic's formula gives 9-10 pF for a 9 pF crystal); 27 R in
D+ / D- (same source).
**Library note**: `tools/gen_kicad.py` now also regenerates three symbols (TPS629210DRL, TPS630701RNM, TPS2553DBV)
and the three project stubs. Running it rewrites every footprint's identifiers (reverted with `git checkout --
hardware/lib/keyboard.pretty`) and sets the `USB_C_Receptacle_24P` symbol's default footprint to the Amphenol part,
which makes ERC warn on hub-conn and port-module (their embedded copies say JAE): that one line of
`keyboard.kicad_sym` was put back by hand. Settle it when those two schematics are next regenerated.
`tools/kicad-check.sh` skips DRC for boards without footprints (the three new ones) and runs `sch_pod.py --verify`.
**M3b session 3 done (2026-11-14): `pod`, `pod-power`, `hub-radio` placed and routed. `tools/pcb_check.sh pod pod-power
hub-radio`: 0 errors, 0 parity, 0 unconnected on each; `tools/kicad-check.sh` exit 0 (ERC 0 on all, netlist checks
123 / 59 / 43, 0 failed). No key board, hub-core or hub-conn file changed; nothing else is placed or routed again.**
Details and numbers: spec §2b ("Boards").
**User decisions (options UI; numpad shell and rail in FreeCAD, document `numpad_case`)**: pod **straight to the rear
over the rail, 30 x 50.7 mm**; **rear leg of the rail 27 mm deep, power board 48 x 22 mm** (numpad 107.6 x 181.4 mm);
**cell count by a solder jumper** (JP1 bridged = 4 cells; I drew a 2-pad jumper, the option text said 3-pad); **all
four added groups stay** (LED rail cap, can + Zener, debug header, XH pack plug). Both size questions were forced:
measured, the pod's parts need 735 mm2 against 705 mm2 of the port-board outline, the power board's 627 mm2 against
672 mm2 of the 48 x 14 guess.
**Chosen by me, not asked (say so if they come up)**: `pod` and `pod-power` have 4 copper layers (inner copper
0.5 oz, not asked), `hub-radio` 2; the power board's lead connector is the vertical JST BM06B-GHS-TBT (the pod's
stays horizontal); the power board's **front-east corner is cut away** (15.5 x 6.6 mm: the numpad's side cells and
their contact end there; found in FreeCAD after the decision, the lead connector moved to the rear-east corner);
in the hub the pod points to the front of the tower, above the Pico.
**Scripts**: `tools/pcb_pod.py [--force] [board]` (placement; KiCad's Python, header has the command; `--check` =
antenna keep-out on the routed pod: 0 tracks / vias, 0 zone fills, 0 foreign pads on 4 layers), `tools/route_hub.sh
pod | pod-power | hub-radio` (place, route, silkscreen, check; each clean on try 1, about 30 s; the pod needed a fix
first: `gnd_vias()` put two GND vias into the antenna area, it now respects footprint and board rule areas),
`route_hub.py` `pod_power_copper` (converter pins, locked), `EDGE_notch` rule area on pod-power (stays on the board:
the router, the via pass and the finishing pass know the outline only as a rectangle). `pcb_hub.py`: classes for
`pod` / `pod-power`, supply nets of the power board in the Power class (0.5 mm). `gen_kicad.py`: three footprints
(only those three files were written; a full run still rewrites the library, see the library note above).
`sch_pod.py`: jumper, footprints assigned, `footprints()` now fails on any part without one. `tools/fab.py`: the
three boards added (`build/fab/{pod,pod-power,hub-radio}`). `mech/case/pod_preview.py` redrawn to the decided
geometry (numpad document: `RAIL_*`, `POD_*`; hub section document: `RADIO_*`).
**Found, open (spec §2b "Open")**: Raytac's footprint package could not be downloaded: KiCad's MDBT50Q footprint
agrees with the spec in outline, pad count, antenna end and keep-out; the review then matched every pad coordinate against the spec's drawing, so the package is only a second source now
(Raytac's "Footprint & Design Guide" package for the MDBT50Q is on the Download page of https://www.raytac.com ; I found no direct link: `index.php?index_id=43` there is only the spec we already have. Put it into `build/ds/raytac/`); the XGL3530
drawing is a distributor's copy from 2020 (`build/ds/xgl3530.pdf`); **the tower's core section must be at least 9 mm
taller with the radio fitted** (pod module top 27.3 mm above the core board, the section's tube ends at 19.5 mm);
pod antenna and Pico antenna are about 18 mm apart; the pod's underside is 0.04 mm above the rail top (lid lowered
under the pod at the shell step); the power board's east end rests on posts (both screws are in the west half);
warnings left: pod-power 1 `hole_to_hole` (a via pair under 0.5 mm) and silkscreen at the edge connectors.
USBLC6-2 datasheet is now on disk (`build/ds/usblc6-2.pdf`, a distributor's copy): pins 1 / 6 = I/O1, 3 / 4 = I/O2,
2 = GND, 5 = VBUS, as drawn on `pod` and `usb-port`.
**Independent PCB review (Opus, files and datasheets only; 16 items: 1 must-fix, 9 should-fix, 6 notes).** Found
correct: the three new footprints pad by pad, every TPS630701 pin against its pin table, KiCad's MDBT50Q footprint
against the spec's drawings (61 pads, each coordinate, 0.6 x 0.4 mm pads: **this settles the pad pitch**), the antenna
area empty on all four layers, the bay mating on all three key boards (0.005 mm) and on the carrier, the carrier on
hub-core, the lead pin for pin, UART direction, USBLC6-2, the debug header.
**Fixed, pod-power and pod placed and routed again (clean on try 1)**: (1, must-fix) the 5 V converter's PGND pin had
one via on a 3.4 mm neck: inductor moved to 1.15 mm from the strips, two PGND vias between its pads, two vias at
each capacitor's GND pad, switch tracks 0.25 mm only where the three run side by side, then 0.6 mm; (3) the 3.3 V
converter's output capacitor now sits at the GND / SW end of the chip; (4) pack current on top at 1.0 mm from plug
to fuse; (6) crystal moved under its two pins, no crossing; (7) the level shifter's 100 nF at its supply pin; (11)
the USB regulator's 2.2 R moved to the port's side; (12) vias were written as "buried" (F to B): set to through on
`pod` and `pod-power`; (13) module 0.3 mm inside the rear edge (its length tolerance is +0.2 mm).
**Review items left open**:
- (5) GND copper stands beside the antenna area on the rear edge, and the USB-C shell is 5.5 mm from it on the same
  edge; Raytac asks for the no-ground band "as wide as possible". Clearing it means moving the USB-C port off the
  rear edge: **a user decision, not taken**.
- (12) **`hub-conn` (262), `port-module` (12) and `usb-port` (8) carry the same "buried" via mark.** Their drill
  files are right (through holes); an ODB / IPC output could read them wrongly. Fixing it is a one-line pass that
  rewrites those three board files without placing or routing anything; not done (those boards were not to change).
- (1) an 0603 capacitor directly across the 5 V converter's VIN and VOUT pins (two new parts); (10) D+ reaches the
  ESD array on a 3.6 mm stub while D- passes through it; (15) no 100 nF at the TPS2553's input, 85 % split paste on
  the converter's long lands, start-lead mark on the inductors; VPACK is 0.5 mm (0.85 A worst case, on top);
  the 3.3 V line to the lead and the pack-sense line were closed by the finishing pass at 0.2 mm.
- (8, 9) hub: the carrier hangs on the expansion header alone with the pod as a 30 mm lever (give it a post or a
  screw at the hub shell); the pod's USB-C faces the tower's inside there; (14) the fuse holds 0.85 A at 50 C,
  which is the worst-case pack current (known from session 2).
**The user had KiCad open during the session** (lock files in the three project folders): the boards on disk are
newer than anything open there; reload, do not save an old view over them.
**M3b session 4 = M3 session 2 done (2026-11-14): wireless numpad shell; `pod` routed again, `pod-power` placed and
routed again, via mark fixed on three boards. No key board, hub-core changed; hub-conn only in its via type.**
`tools/pcb_check.sh pod pod-power hub-conn port-module usb-port`: 0 errors, 0 parity, 0 unconnected on each;
`tools/kicad-check.sh` exit 0; fab outputs of the five regenerated. Details and numbers: spec §2b "Shell".
**User decisions (options UI, FreeCAD document `numpad_case`, groups `Q1_`..`Q4_`, left open and unsaved)**:
service port **stays at the rear, copper cut back** (`ANT_band` rule area, `route_hub.py` `ANT_BAND_*`; 0 mm2 of
copper in it); **one-piece wireless tray**; **two cell lids with a snap**; **Keystone 5201 spring at both ends of the
column**; **power board notched** (west-front, 4 x 13 mm: the rear cell's lane was 3.9 mm short for a coil spring,
my miss from session 3); **via mark fixed on all three** (`route_hub.py <board> --through-vias`: 262 / 12 / 8,
drill files identical, copies in `build/route/<board>/*-before-*.kicad_pcb`; every 4-layer routing now sets through
vias).
**Shell = `mech/case/pod_case.py`**, loaded by `build_case.py` when `CASE_VARIANT=pod` (`CASE_VARIANT=pod
CASE_MODULE=numpad /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd mech/case/build_case.py 2>&1 | grep -a
"numpad:\|pod variant\|column\|rear cell\|lids:\|cover:\|CLASH\|clash\|valid\|xception"`), output
`build/case/numpad-pod/` (wired stays in `build/case/numpad/`, unchanged: 48.1 cm3, 14 pairs, 0 clashes). GUI
document `case_numpad_pod`. Parameters in `build_case.py` (block "wireless variant"); the power board's outline,
holes and tall parts are repeated there (`PB_*`): **change them with `tools/pcb_pod.py`**. 31 clash pairs, 0 clashes.
`mech/case/pod_preview.py` is now only the hub's carrier preview and the old numpad envelopes.
**Changed from what the options said, by me (tell the user if it comes up)**: lids slide in grooves (snap = a
ridge behind the lowered end wall) instead of hook-and-latch; the side lid also covers the lead corner (no small
screwed lid); no deck plate under the pod (walls end at 16.5 mm, the cover closes it).
**Fit print first (nothing printed yet)**: `build/case/numpad-pod/numpad-fit-rail-front.stl` + `numpad-fit-lid-side.stl`
(slot, spring window, groove, snap), `numpad-fit-rail-rear.stl` + `numpad-fit-lid-rear.stl` (5223 slot, lane, west
entry), `numpad-fit-power.stl` (bosses, posts, switch slot, both notches, rear spring wall), `numpad-cover.stl`
(upside down). To check: plate slots 0.6 mm, a 5201's solid height and force (not in Keystone's drawings), groove
play 0.1 mm, whether the rear cell tips out under the hood's arch, the switch actuator in its slot.
**Open**: the pod's rear end overhangs its screws by 32 mm, unsupported (no free spot on the rear wall); wires are
described, not modelled; `pod-power`: the finishing pass closed a +5V_RAW link and the +3V3 line at 0.2 mm
(looked at again after session D's routing, 2026-11-17: sense lines only, see "Loose ends closed" above), 10
references hidden; review items 1, 10, 15 of session 3 still open.
**Not done this session (budget)**: `left` / `right` with the rail (the script asserts an unrotated rear edge),
left's width for the sixth cell, the hub's core section with the carrier (9 mm taller, carrier support), tent
base, palm rest.
**The user had KiCad open during the session**: reload `pod`, `pod-power`, `hub-conn`, `port-module`, `usb-port`
there; do not save an old view over them.
**M3 session 3 done (2026-11-14): `left` and `right` shells, wired and wireless, 0 clashes; `plate-right` re-run
(two dial holes). No key board, pod, power board or hub board changed; nothing is placed or routed again.**
Details and numbers: spec §2a (dial, tent base, palm rest), §2b "left and right".
**User decisions (options UI; FreeCAD documents `case_left` with groups `Q1A` / `Q1B` / `Q1C` / `POSE_*`,
`case_right` with `DIAL_*`, `case_left_pod`, `case_right_pod`; all left open, unsaved)**:
- **`left`: 4 cells, not widened** (3 side + 1 rear as the numpad, `JP1` bridged). The user's wider-shell idea was
  measured first: the rear lane beside the power board is 91 mm, two cells need 109 mm, so `left` never held 5;
  +18 mm gives 5, +68 mm gives 6. `right` keeps 6 (3 side + 3 rear).
- **Dial board on top of the plate, two M2 holes in `plate-right`** (key board untouched), nuts in a printed frame
  under the plate, printed hood, wires down a notch in the rear wall to J3.
- **Tent base: screwed, four M2 from below; its underside repeats the tray's inserts and feet** (same tilt bars
  fit under it). Two more inserts near the rear edge are in the `left` / `right` trays.
- **Palm rest: screwed tongue under the tray's front (the tilt-bar inserts); with it fitted the tilt bar goes under
  the palm rest's front edge and the tent base is the long form.**
- **Split-side end of the rail square to the rear edge** (asked when found: the pod's rear corner meets the leaning
  split line); two wireless halves pushed together stay about 7 mm apart.
- **Fit prints: none yet.** The user asked whether I meant 3D or inkjet prints: **3D prints (FDM, ASA) of the STL
  fit pieces**; say so explicitly next time.
**Scripts**: `mech/case/build_case.py` (`CASE_MODULE=left|right|numpad`, `CASE_VARIANT=pod` for the wireless one;
grep pattern as above plus `dial:\|power board:`) writes `build/case/<name>/` and `build/case/<name>-pod/`:
`tray`, `cover`, `spacers`, `sleeves`, `tilt4`, `tilt7`, on `right` also `dial-hood` and `dial-frame`, in the pod
variant `lid-side` and `lid-rear`. New in it: `offs()` (outline with the rail as a quad of moved edges), tent-base
inserts (`rear_boss`), the dial block, the bay cover's side by `inner_sign`. `mech/case/pod_case.py` rewritten on a
rear frame and a side frame (header explains the three layouts); the numpad's parts come out with the same volumes
as before. `tools/pcb_plate.py`: `DIAL` (opening 17.0 x 16.75 mm), `DIAL_HOLES`, `dial_holes` in the dump (the case
gives them no spacer). `tools/case_dump.py right` was re-run; `build/case/left.json` and `right.json` exist now.
**Sizes**: wired `left` 154.4 x 169.6, `right` 246.0 x 175.6; wireless `left` 173.4 x 198.2, `right` 265.0 x 203.9
(**H2S only: wider than the CORE One's bed**), 19 mm rail. Tilt bars at the screws: 4 / 7 degrees.
**Found and fixed on the way**: the bay cover of `right` ran along the whole rear strip (mirrored now); a tilt-bar
insert could land in a foot recess (kept clear now; the numpad's bar moved, its tray volume is the same).
**Not done (budget), in this order for the next session**: tent base, palm rest and the long tilt bars as parts
(only the joints are decided and the tray inserts exist); the hub's core section with the carrier (at least 9 mm
taller, a support for the carrier: `mech/hub/` was not opened this session); a support under the pod's rear end
(looked at: `left`'s power board has its front-east notch free under the pod, 10 to 17 mm behind the screws; a
ledge on the rear wall meets the lead connector's envelope on `left`; nothing drawn).
**To check on parts**: lead plug on `right` (5.8 mm between the pod connector's mouth and the cover); GH plug of
the dial board beside the hood's screw pillar (0.3 mm); M2 nuts in the frame's pockets (4.1 mm across flats); the
7.0 x 1.4 mm wire notch with five wires; the rear lid of `right` is 223 mm long (stiffness, groove play).
**Fit print first (3D, ASA; nothing printed yet)**: the numpad pieces listed above stay the ones to print; they
cover every feature of `left` and `right` except the dial parts (`build/case/right/right-dial-hood.stl`,
`right-dial-frame.stl`).
**The user had KiCad open during the session**: reload `plate-right` there; do not save an old view over it.
**M3 session 4 done (2026-11-14): pose parts of `left` and `right`, wired and wireless, 0 clashes. No board
changed; nothing is placed or routed again. The numpad's parts are unchanged.** Details and numbers: spec §2a
"Pose parts".
**User decisions (options UI; FreeCAD document `pose_options` with groups `TENT_*`, `PALM_*`, made by
`mech/case/pose_preview.py`)**: **tent 5 and 7 degrees, a base for each**; **`left`'s base lifted (8.0 / 11.3 mm) so
both split edges are level**; **palm rest 100 mm deep, 26 mm high, pillow top** (I recommended 85 x 22; 26 mm is
4.5 mm under the cap tops, to judge on the print). The K860 was not measured (how: phone level zeroed on the desk,
laid along A-S-D-F-G; ruler from the space bar's front edge to the palm rest's front edge; desk to the palm rest's
highest point and to the left Alt cap). **Fit prints: still none (asked again, "not printed yet").**
**Script**: `mech/case/pose_case.py` (header explains the parts), called by `build_case.py` when the module is not
the numpad; new outputs per shell folder: `palm`, `tiltp4`, `tiltp7`, `tent5`, `tent7`, `tent5-long`, `tent7-long`.
`build_case.py`: `BAR_ALT` (second hole pair in `tilt4` / `tilt7` of `left` / `right`), `FLAT` (STL lies as it is
printed: bases desk face down, palm rest on its outer end), `SHOWN` (the GUI shows `tent7-long` and hides the other
bases and `tiltp*`). Run one shell per call (`CASE_MODULE=left CASE_VARIANT=pod freecadcmd ...`; freecadcmd exits 0
even when the script raises: read `report.txt`'s time or grep the output for `Exception`).
**Found**: the base cannot have inserts where the tray has them (its own screws' access bores come out there), so
its inserts lie 20 mm inward and the tilt bars carry both hole pairs. Solid wedges were up to 1.7 litres: the bases
are frames now (18 mm rim).
**Limits**: long bases are 270 to 304 mm deep (H2S only); palm rest of `right` prints 246 / 265 mm tall; with the
palm rest and no base or bar the tray's front stands 3 mm higher (1.3 degrees); `tiltp*` under a long base tilts
0.7 degrees more than under the bare palm rest.
**To judge on prints**: palm rest height and joint (about 50 N per front insert with a 20 N hand at mid span,
estimate), driver reach in the bases' access bores (to 35 mm), tongue under the screw heads (1.6 mm).
**Not done (budget), in this order**: the hub's core section with the carrier (at least 9 mm taller, a support for
the carrier; `mech/hub/` not opened); a support under the pod's rear end (notes in the session 3 block above).
**FreeCAD was left with** `pose_options`, `case_left`, `case_right` (new parts) open and unsaved; `case_left_pod`
and `case_right_pod` there are still session 3's (no pose parts; the files in `build/case/*-pod/` are current).
(Session 5 did the hub's core section and the pod's rear support: next block.)
**M3 session 5 done (2026-11-14): the hub's core section as a shell with lid and carrier support; a tooth under the
pod's rear edge in the three wireless shells. 0 clashes everywhere. No board changed; nothing is placed or routed
again.** Details and numbers: spec §3a "Core section shell", §2b "Pod rear support".
**User decisions (options UI; FreeCAD documents `hub_core_options` with `H1_` deep lid, `H2_` tall section, `H3_`
ring, `S2_` tab, `W_` wired; `hub_core` = the chosen one; `case_left_pod` re-run with the tooth)**: **deep lid**
(core section the same with and without the radio; `lid` 6 mm, `lid-radio` 14 mm), **wall shelf + nut sleeve**
for the carrier, **tooth on the rear wall** under the pod, **fit prints: still none** ("nothing printed yet", third
time asked).
**Critique given first (and recorded in the spec)**: not 9 mm on the core section: the USB-C shell is the tallest
part on the pod (28.5 mm above the core board), the room is 29.5 mm and the radio costs 8 mm against a wired
hub's lid; standoffs under the carrier need board changes (one screw is outside `hub-core`, no hole under the other).
**Script**: `mech/hub/build_core.py` (header explains the options; `HUB_HEIGHT=lid|section|ring`,
`HUB_SUPPORT=shelf|tab`, `HUB_OPTIONS=1`; defaults are the decided ones), writes `build/mech/hub/core/`
(`core-section.stl`, `lid.stl`, `lid-radio.stl`, `carrier-sleeve.stl`, lids roof down; `report.txt` ends with the
clash count: read it, freecadcmd exits 0 on an exception). Numbers in `mech/hub/hub_geom.py` (new block at the end).
`mech/hub/build_hub.py` (the stack section) is unchanged and still passes. In the FreeCAD GUI an old `hub_geom`
may be cached: `sys.modules.pop("hub_geom", None)` before `exec`.
`mech/case/pod_case.py`: the tooth (`POD_TOOTH` in `build_case.py`), placed by a search along the rear wall; clash
pairs tray / pod and cover / tray added. The three `build/case/*-pod/` folders are rebuilt (the numpad's `tray`
and `fit-power` now carry the tooth: print these, not older files).
**Changed from rev 8, by me, to judge on the print**: lid magnets on the rear wall behind the core board (side-wall
shelves would overhang the board, which must drop straight onto the stack socket, and one would lie under the
pod's antenna), so the lid's front is held by the lip only; the lip stands on a band of the wall.
**Open, for the connector section's session**: the core board's screws stand above `hub-conn`'s own screws (user,
M2 session 7) and the core section's bosses end 8 mm above `hub-conn`: one long screw through both boards with a
sleeve, or inserts brought up beside the board, is not decided (options UI there).
**To check on parts**: M2 nut in the shelf's half-open pocket (4.1 mm across flats) and in the sleeve; pod 0.5 mm
from the west wall; horn under the pod's west edge (3 mm); `right`'s tooth under the module's end (range at
bring-up); magnets loose in side-entry pockets.
**FreeCAD was left with** `hub_core`, `hub_core_options`, `case_left_pod` (new) open and unsaved; the other
`case_*_pod` documents there are older than the files in `build/case/*-pod/`.
**M3 session 6 done (2026-11-14): the tower under the core: connector section, battery module, base, seam test
pair. 0 clashes (28 solids). No board changed; nothing is placed or routed again.** Details: spec §3a "Tower under
the core".
**User decisions (options UI; FreeCAD documents `hub_tower_options` with `S1_` standoff, `S2_` long screw, `M1_`
diag, `M2_` sides, `M3_` three; `hub_tower` = the chosen tower with the test pair 150 mm to its right)**: **hex
standoffs** (M2 x 8 + 6 hold hub-conn, the core's M2 x 14 end in them), **magnets on the east wall and in the
rear-west corner**, **test pair of two rings with pull holes**. Fit prints: none reported this session either.
**Critique given first**: a long screw leaves hub-conn loose when the core is pulled off the stack connector;
inserts beside the board need a board change (no room); the lid's rear-wall magnets do not hold a pin seam (ratio
0.8: the pins push in front of them).
**Script**: `mech/hub/build_tower.py` (`HUB_SCREWS=standoff|long`, `HUB_MAGNETS=diag|sides|three`, `HUB_OPTIONS=1`;
defaults are the decided ones), writes `build/mech/hub/tower/` (`report.txt` ends with the clash count; `hold`
lines = holding / lifting moment per wall edge). It imports `build_core.py`, whose `main()` then does not run.
**Changed in `build_core.py`, by me**: the core section's bottom seam is a rabbet in the wall (the connector
section's lip is the wall's inner 0.9 mm: the band and lip of the magnet seams would block hub-conn), plus a
0.4 mm notch over the host receptacle. `build/mech/hub/core/` is rebuilt: print these, not older files.
**Estimates the test pair replaces**: 10 N a magnet pair through 2 x 0.6 mm, 60 g a spring pin (827 drawing not
found), 2 N of weight above the seam.
**To check on parts**: standoff thread depth for M2 x 14 and its 6 mm stud; plug overmould in the 13 x 7 mm
openings; battery board entry (3.3 mm west, down, back); no grips on the walls yet.
**FreeCAD was left with** `hub_tower` and `hub_tower_options` (new, unsaved); `hub_core` there is older than
`build/mech/hub/core/`.
**Next**: fit prints (3D, ASA: the numpad pieces; a `tent5` and the palm rest of `left`; the hub's seam test pair,
then core section and lid) and the changes they ask for. With that M3's CAD is drawn; nothing else is open in it.
The order (D7) still waits for M4 step 2 (SPI over the real cable).
**M3 session 7 opened 2026-11-14 without results: nothing printed yet, nothing changed.** The prompt with a results
form to fill in is `plans/prompt-m3-session-7.md`; run it once the pieces are printed.
**M3b session 5 done (2026-11-14): `pod-power` placed and routed again (twice: the second time for the review's test
pad). DRC 0 errors, 0 unconnected, parity 0; ERC 0; 59 netlist assertions; fab outputs rewritten. No other board
changed (`pod.kicad_sch` and `hub-radio.kicad_sch` were regenerated byte-identical).**
**User decisions (options UI)**: the 0603 at the 5 V converter and the 100 nF at the TPS2553 (review 1, 15), wider
VPACK and a larger fuse (review 14): **MF-MSMF150/16X** (1.5 A at 23 C, 1.08 A at 50 C, trips at 3.0 A); `pod`'s D+
stub (review 10) stays, `pod` untouched. Split paste and the inductors' start-lead mark: not asked, unchanged.
**What changed on the board** (`tools/sch_pod.py`, `tools/pcb_pod.py` POWER_PARTS, `tools/route_hub.py`
`pod_power_copper`, all scripted copper locked): new C10 (10 uF / 25 V 0603) across U2's pins 12 / 13 and 15, EN
(14) leaves between its pads, over a GND via, west and down to the pull-down; bulk C4 moved up and east, JP1
0.75 mm to the rear, R8 / R9 0.3 mm west; **C8 (the 10 uF 0603 output capacitor that already existed) moved under
pins 5 / 7 / 8 instead of adding a second new part (my change to "two new parts": same effect, it is the
datasheet's C4)**, C6 / C7 0.53 mm east; new C11 (100 nF) above U3's IN pin; fuse to FET 0.8 mm, VPACK 1 mm on top
from the FET's source to the 47 uF can and behind R8 / R9 into C4; TP2 (+3V3) 0.6 mm west (it stood 0.15 mm from
D1's VPACK pad; smallest gap between pads of different parts is now 0.45 mm). **Outline, holes, J1, J2, SW1
unchanged, so the wireless shells were not rebuilt** (they take only the outline `PB_OUT`, holes and connectors).
**The user had KiCad open** (lock file in `hardware/pod-power`): reload `pod-power` there; do not save an old view.
**FreeCAD**: new document `overview_top` (left, right, numpad wired with caps, hub tower behind the split; unsaved),
image sent to the user.

**Independent robustness review of all boards (Opus subagent, read-only, 2026-11-14; user asked: crowding, ESD /
noise, power, single faults). NOTHING below is applied or decided; "inferred" items must be checked against the
datasheet before a board changes. Its scripts: scratchpad `review/` (gone after the session).**
1. **hub-conn, must fix (inferred)**: TPS552892 feedback divider R87 (100 k top) / R88 (31.6 k): R87 open or R88
   bridged = FB at 0 V = +5V climbs to the chip's own OVP (22.5-24.5 V), ISP / ISN tied to VOUT so no current
   limit: kills the three TPS25810 (7 V), the Pico, the key modules. Fix idea: overvoltage detector on +5V (about
   5.8 V) pulling CONV_EN low, or a clamp sized to trip the pack fuse.
2. pod-power TP2: fixed (above).
3. **port-module J1, should fix (gaps measured)**: INT (B7) 0.15 mm from +5V (B9) with no series resistor to the
   MCP23S17; MISO_CONN (A3 / B3) 0.16-0.20 mm from +5V (A4 / B4) behind R4 = 33 ohm. Fix idea: 1 k in INT, R4 150
   ohm or more (check the SPI edge at 4 MHz with it; M4 step 2 measures exactly that line).
4. **ESD arrays on stubs, should fix (measured)**: port-module TPD4E1U06: INT 14.6 mm, CS 8.9, SCK 7, MISO 6.8 mm
   off the line (bay pin J2.7 is nearer to the receptacle than the array); hub-conn CC1_A / CC1_C reach TPS25810
   pin 11 before their array (5.6 / 5.8 mm), LEDO_A 8 mm behind its 330 ohm. Fine: hub-conn SPI / INT, usb-port,
   pod (USBLC6-2 in the path).
5. **hub-conn U25 necks, should fix (measured)**: SYS pin 7 fed by 0.25 x 1.5 mm, PGND pin 9 by 0.3 mm necks with
   the nearest GND via 1.4 mm beyond the pin, SW1 / SW2 exits 0.25 x 1.1 mm, at 6 A input (7-9 A at the limit).
6. **Too few vias on hub-conn power paths, should fix (measured; rule 0.4 mm drill about 1.3 A)**: Q8 source
   (PACK4 priority FET, VBAT) 1 via for 4.2-5 A (first); PACK3 / PACK5 entry at J3 one per contact; port VBUS_A / B
   / C 2 vias for 3.4-3.6 A; +5V converter island 3 for 4.4 A; VBUS_IN from J2 2 for 3 A. Fix: 4-6 per path.
7. **Chain seam, should fix (inferred)**: AUX_5V (VBUS_IN through R83 0R) on chain pins 8 / 9, 0.44 mm from PACK4 /
   PACK5 pins: a bridge charges a pack from the host (bad for alkalines) or back-feeds VBUS through the KTS1693.
   Fix idea: fit R83 only when AUX_5V is used, or a fuse and diode in its place.
8. **Shorted converter switch, should fix for 6-cell pods (inferred)**: pod-power: TPS629210 high side shorted =
   +3V3 at pack voltage (up to 10 V; nRF52840 3.9 V max), TPS630701 shorted = +5V_RAW up to 10 V (TPS2553 7 V); R6
   (S-CONF) open changes the 3.3 V converter's mode. Hub: +5V = SYS, 6.4 V at most (Pico VSYS 5.5 V). Fix idea: a
   clamp on +3V3 sized to trip F1 (now 3.0 A: check the clamp against it).
9. Notes: battery-side shorts (SYS capacitor, SMF4L9.0CA) are limited only by the module PTC (10 A trip, may not
   trip on alkalines); a shorted SQ4184EY on pack 5 lets VBAT feed pack 5. hub-conn is crowded for rework, not for
   voltage (853 places under 0.20 mm, minimum 0.162; pod 168, usb-port 60, port-module 53, pod-power 48 before
   today; key boards, hub-core, battery, dial, chain-cap, hub-radio none). Inner copper weight is in no board file
   (+5V trunk 3 x 85 mm on In2: 14 mohm at 1 oz, 28 at 0.5 oz; fab notes say what to ask). usb-port: VBUS_CONN
   over two 0.5 x 3.5 mm In2 stubs. hub-core buttons have no ESD part. Key boards, dial: all four questions ok.
   Not checked: plates (no nets), right / numpad beyond clearances, thermal, EMI, RF, KTS1693 with ISET open.
**Boards these would touch if taken: `hub-conn` (1, 4, 5, 6, 7: placed and routed again), `port-module` (3, 4),
`pod-power` again (8), `chain-cap` / `battery` not.** Take them as one session before the order (D7), decisions
through the options UI, critique first: 1 and 6 are cheap and worth it; 3 interacts with the M4 SPI test.
**M2 robustness review session done (2026-11-15): `hub-conn` and `port-module` placed and routed again; no other
board changed (`pod-power` untouched).** Both: DRC 0 errors, 0 warnings, 0 unconnected, parity 0; ERC 0 and
`tools/kicad-check.sh` / `tools/pcb_check.sh` exit 0 on all boards; fab outputs regenerated (`python3 tools/fab.py`).
Outline, holes and connectors of both boards are identical to before (compared with the boards from before the
session), so **no shell was rebuilt**.
Datasheet check of the "inferred" findings (`build/ds`): **1 holds** (TPS552892 output overvoltage only at
22.5-24.5 V, ISP = ISN = VOUT means no current limit; TPS25810 7 V absolute, Pico VSYS 5.5 V). **7 holds only in
part**: R83 was already unfitted and absent from BOM / CPL; fitted, the KTS1693 does conduct OUT to IN. **8 holds**
(nRF52840 VDD 3.9 V absolute, TPS2553 7 V, pack up to 10 V; TPS629210 with MODE/S-CONF open is undefined).
User decisions (options UI):
1. **Overvoltage detector on +5V (hub-conn)**: TPS3700 (U26, `keyboard:TPS3700DDC`, new symbol in `gen_kicad.py`)
   supplied from SYS, INB- from +5V through 133k / 10k (trips at 5.72 V, 5.55-5.89 V over tolerance), OUTB pulls
   CONV_EN low, 100 nF on SYS. It does not latch: with a broken feedback divider the rail saw-tooths below about
   6.7 V. Datasheet `build/ds/tps3700.pdf`.
3. **port-module: 1 k in INT (new R7) and R4 150 R in MISO**, both on the module side; INT pull-up is behind the
   series resistor; three new assertions in `sch_keys.py` (48, 0 failed). The 150 R still has to pass the M4 SPI test.
4. **ESD arrays in the path on port-module and hub-conn**: the router gets every array-pad net cut at the array
   (`split_at_arrays` / `merge_at_arrays` in `tools/route_hub.py`: receptacle side on a temporary net `<net>~J`
   ending in a virtual pad 0.45 mm from the array pad, joined after `finish()` with a locked track). Checked by the
   new **`tools/esd_stub.py [--max 2.0] board ...`** (KiCad's Python; exit 1 over the limit): longest stub now
   0.2 mm on both (before: 27.7 mm port-module, 21.4 mm hub-conn). Limit: the way from the receptacle to the array is
   still long on port-module (up to about 33 mm), it is only no longer a branch.
5. **Converter pins**: the necks were already at the package limit (0.25 mm strips), so nothing to shorten; gained
   are PGND vias nearer the pins and 1.0 / 0.6 mm vias on the +5V island.
6. **Power vias**: the review's counts were partly wrong (Q8 had 3 VBAT vias, VBUS_IN 4 + 3). Now: chain contacts and
   transfers 2 vias each, 4 entry vias, 5 VBAT vias per stage column, a third via per port VBUS. Counts on the
   board: +5V 22, PACK1-5 9 / 13 / 12 / 11 / 12, VBAT 34, VBUS_IN 8, VBUS_A/B/C 3 each.
7. **AUX_5V**: R83 replaced by footprints for a 1206 fuse and a SOD-123F Schottky (AUX_5V to VBUS_IN), both
   unfitted ("DNP (Qi)", not in BOM / CPL). Limit: the AUX_5V copper is still a thin autorouted line; widen it when
   the Qi module is designed.
8. **Pod 3.3 V: "fast crowbar, own session"**. A supervisor (20-30 us) is too slow: with the high side shorted +3V3
   passes 3.9 V after about 3 us. Nothing changed on pod-power; prompt in `plans/prompt-m3b-session-6.md`.
Findings 2 and 9 were not part of the session.
Routing notes: hub-conn takes about 15 minutes per try and about one try in four comes out clean; the accepted
board had one hole_to_hole warning (a GND via 0.48 mm from an LEDO_A via) that was moved 0.06 mm by hand, so **a
new routing run will not reproduce this exact board**. `Cu.find` strips the `~J` suffix. Running `gen_kicad.py`
rewrites the UUIDs in `hardware/lib/keyboard.pretty` (reverted; only `keyboard.kicad_sym` changed).
**KiCad was open on both boards during the session: reload `hardware/hub-conn/hub-conn.kicad_pcb` and
`hardware/port-module/port-module.kicad_pcb` (File, Revert) and do not save the old view.**
**M3b session 6 done (2026-11-15): pod +3V3 overvoltage protection designed and simulated, NOT built (user, options
UI). No board, schematic or shell changed.** Finding 8 stays open as an accepted risk.
- Simulation `tools/sim_crowbar.py` (ngspice, first 300 us; decks in `build/sim/cb_*`): high side shorted, 10 V pack:
  unprotected the pod's rail passes 3.9 V after 2.5-3.8 us and ends at pack voltage (coil 11-22 A, far over its 5.4 A).
- **A, SCR directly on +3V3** (comparator + DPAK SCR, S6008DS2 class, turn-on 2-4 us typ): holds 3.9 V only with
  under 1.5 us in total; at 3 us the rail reaches 4.4-5.1 V for 2-3 us; then a 75-100 A capacitor dump (model: ideal
  switch), 20-43 A in the coil and 8-17 A from the pack until F1 trips (MF-MSMF150/16X: 0.5 s max at 8 A, typ about
  0.15 s at 8 A, 0.8 s at 5 A). Not chosen.
- **B, chosen as the design, then stopped at placement**: 4.7 ohm (1206, pulse-proof: 4-14 W until the PTC trips, to
  check) + PTC MF-FSMF010X (0603, 0.9-6 ohm, hold 0.1 A, 15 V) between the converter and the lead, 22 uF behind them,
  TLV4041R1 (push-pull, 1.2 V reference 1 %, 2-5 uA, 0.36 us at 100 mV overdrive, 6 V absolute) fed from the
  converter side through 1 k / 100 nF / 5.1 V Zener, divider 1 M / 1 M with 1 M from OUT to the input (trip 3.6 V;
  latches only while the converter side is over 3.6 V, so a false trip heals itself) and 10 pF across the top
  resistor, SOT-23 FET (AO3400A class) to GND. Sim: peak 3.64-3.68 V at 1.5 us delay, about 3 us allowed at 4.7 ohm,
  6 us at 10 ohm; fault current 1-2 A, F1 and the coil unstressed. Cost: 0.1-0.2 V drop at 20 mA, +5-10 uA idle
  (Zener leakage unmeasured), an undetected dead comparator is a latent fault.
- **Why not built**: 13 parts, about 80 mm2; the top of `pod-power` has about 70 mm2 free in scraps and one gap for a
  SOT-23. Offered: underside block under the 3.3 V converter (x 34-45, y 6-15, clear of `PB_POSTS`), existing
  passives to the underside, board 4 mm deeper (rail and trays change). User: do not build.
- **+5V_RAW: TPS2553 stays** (user). Looked at: TPS25200 (20 V input, 5.25-5.55 V clamp, off above 7.6 V in 0.6 us,
  WSON-6); the TPS630701 has two switches in series and its own output overvoltage stop (1 us deglitch).
- Ruled out on the way: TPS259472 (clamp 3.65-4.1 V, 428 uA), a TPS709 post-regulator (line step response unknown,
  no model), MAX9040 (47-67 uA), TLV3011/3012 (2-12 us), TPS3700 (18-29 us).
- Datasheets added (`build/ds`): tlv4021 / 4041 / 4051 (one sheet), tlv3011 / 3012, max9040 (third-party copy),
  bt148, bt148w, s6008ds2 (2004 Teccor catalog section). ST (TS820, TN815, X04) and Littelfuse sites refused the
  download. If this is taken up again: the pod (30 x 50.7 mm) may be the better place, at the lead's entry.
**Next**: fit prints when printed (`plans/prompt-m3-session-7.md`).
**Still carried to M2**: SK6812MINI-E footprint is right only on B.Cu (placed there); PEC11R lug span 13.2 mm in
the footprint against 13.4 mm in the drawing; SMF4L9.0CA datasheet could not be
downloaded (403), check it by hand; Amphenol 12401548E4-2A drawing not read yet; sheets were never opened in KiCad (hub-conn is A0 and full); TPS552892: AGND and PGND join
only at the VCC capacitor, no thermal pad (heat leaves through the strips); stack 2x25 and chain 2x8 pairs follow
the mirror rule above (unmirrored, the chain shorts PACK1 to GND through the fuse).
**Carried to M4 (firmware)**: rules in spec §4 (HAEN first, ODR before interrupts, one CS at a time, ADC pins
without digital input); RP2350-E9 only matters on A2 silicon; cable: passive full-featured only.
`build/ds/samtec_{ssq,tsw,tlw}.pdf` are error pages, not PDFs. M3 may also start (D2 is done).
Matrices follow physical rows and columns (right is 6x11: 8 alpha + 3 nav columns).
`.venv` note: it already existed (Python 3.14, KiCad helper tools); the render run added a
Python 3.15 interpreter and matplotlib beside it and rewrote `pyvenv.cfg`; the 3.14 side still imports its
packages (checked), tidy up only if the user asks.
Decided 2026-11-13: Pico 2 W (in the hub), host USB-C port on the hub, ANSI. **`archive/rev8/` is the rev 8 design: not
current, read it only for the hub/battery rework, and no tool touches it** (`gen_kicad.py`, `kicad-check.sh`, `check_interconnect.py` cover only
`hardware/usb-port` and `hardware/dial`; check run 2026-11-14: file formats current, ERC 0, interconnect 0 errors). Open items in the spec §7.
Decisions go to the user as options with pros and cons.

## Working rules
- **PCB design work, the overall layout and the keyboard body (case, hub CAD) are done by the main session, not
  delegated** (user, 2026-11-13: no tokens spent on fixing a cheaper model's mistakes); FreeCAD and KiCad (CLI and
  MCPs) may be used freely for it. Delegate only work where a mistake is cheap to catch.
- One clean session per milestone, split at a task boundary if it grows. End every session by updating this file and
  committing. Read only what the task needs; bulk work goes to cheaper models (table in the roadmap);
  subagents may nest up to five levels, results are verified by whoever delegated.

## Tools
- TinyGo 0.44.0 installed (`/opt/homebrew/bin/tinygo`; targets `pico`, `pico2`). KiCad 10.0.8, FreeCAD 1.1.4, both MCPs checked 2026-11-13.
- kicad-cli: `/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli`. Schematics are generated by `tools/sch_*.py`
  (never edited in Eeschema); check with `tools/kicad-check.sh`. Rev 8's tool notes are in the archive and mostly no longer apply.
- **FreeCAD MCP** (enclosure/mechanical work; setup in Tools): `/mcp` "Failed to reconnect" / CONNECTION_CLOSED means OrbStack is stopped (the `docker run` never starts) or the bridge is not listening on 9875; check both before anything else. The add-on is a git clone (the Addon Manager's custom-repository route did not persist in FreeCAD 1.1.4); turn on its auto-start in Edit → Preferences → Robust MCP Bridge to skip the manual Start. The bridge (git clone) and the server (Docker image) update separately: after a `git pull` of the add-on, `docker pull spkane/freecad-robust-mcp` too. Registering or changing the MCP server is the user's `! claude mcp …` command (the agent is blocked).
- **Konnect 0.11.1 KiCad MCP** (PCB only; KiCad open with the board in the PCB editor, API enabled; `get_installation_info` → `open_project` → `list_toolboxes` → `load_toolset`): no shove/pathfinding, no DRC on `route_trace`/`add_via`; `update_pcb_from_schematic` refuses footprint-less symbols (use F8); `save_project` before trusting file-based checks; `add_zone` = copper only; `export_specctra_dsn` fails (use headless Freerouting via `pcbnew.ExportSpecctraDSN`; full recipe in `0b22b91`'s next.md); refill zones with kicad-cli after IPC edits. **KiCad segfaults if a Konnect write arrives while the schematic side is loaded**: F8, quit, reopen the PCB editor only, then Konnect.
