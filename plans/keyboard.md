# Split K860-alike, rev 9: hub tower, one Pico 2 W, Go firmware

Three-piece MX keyboard styled on the Logitech ERGO K860: `left` (alphas), `right`
(alphas + arrows + nav + dial, the encoder soldered on it), `numpad`, each cabled to a **hub tower** that is the
keyboard as far as the host is concerned. Firmware in Go (TinyGo).

**Rev 9.1 (2026-11-13, user):** the hub tower and the AA battery modules are back.
They are an integral part of the product and its differentiator; the first rev 9
draft had dropped them and put a Pico in every module. Now: **one socketed Pico 2 W,
in the hub**; key modules carry no controller. Rev 8's files stay under
`archive/rev8/` (tag `rev8-archive`) as the reference for the hub and battery work.

Decided by the user 2026-11-13: wired USB first; Pico 2 W; ANSI; D1 key set (§2);
hub tower + AA modules restored; key modules read through SPI port expanders scanned
by the hub; the hub's core layer is the swappable unit; up to 5 AA modules;
latency like a proper keyboard and n-key rollover.

Priorities, unchanged: repairable and user-friendly before compact; modular and
upgradeable; FDM-printed ASA case; parts from Mouser Europe / European distributors.

## 1. Topology

```
                         +--------------------------+
 host --USB-C----------->| hub tower                |--cable--> left
        (Bluetooth: M6)  |  core layer: Pico 2 W    |--cable--> right
                         |  connector layer: 3 slots|--cable--> numpad
                         |  AA modules 1..5         |
                         +--------------------------+
```

- **Hub tower** (114 x 114 mm ASA stack on the desk since M2 session 7, user, 2026-11-14; rev 8 concept, was 100 x 100): top to
  bottom optional layers, core layer, connector layer, AA battery modules. It holds
  the only controller, the host USB-C port, the power path and the cells. **No
  buttons (user, cost session B, 2026-11-15): powered = on** (§3a "Buttons").
- **Core layer = the upgrade unit**: Pico 2 W on pin sockets. The connector between
  core layer and the rest is frozen at M1 so a later core board (for example with a
  Nordic module, if Bluetooth on the Pico 2 W proves too hard) drops in without
  touching key modules, cables or battery modules.
- **Key modules are dumb**: sockets, diodes, LEDs, one SPI port expander
  (MCP23S17 class; two on `right`), a cable connector. No firmware, nothing to flash.
- **Cable, hub to each module (D3, user, 2026-11-13): a full-featured USB-C cable
  (USB 3 / Thunderbolt class, all wires present) used as plain wiring, not as USB.**
  A USB 2.0 or charge-only USB-C cable does not work; ports and cables get marked.
  Chosen over RJ45, GX16 and a ribbon header. **Wire plan (M1, 2026-11-13)**,
  flip-proof without a mux: on every receptacle the two lanes of each kind are tied
  together (A2=B2, A3=B3, A10=B10, A11=B11, A6=B6, A7=B7, A8=B8), so each signal
  runs on two cable wires in parallel and either plug orientation gives the same
  circuit. Pairs are chosen by what tolerates crosstalk inside a pair:

  | Signal | Hub receptacle | Module receptacle | Why there |
  | --- | --- | --- | --- |
  | SCK | TX1+/TX2+ (A2, B2) | RX1+/RX2+ (B11, A11) | shielded, alone |
  | GND (SCK return) | TX1-/TX2- (A3, B3) | RX1-/RX2- (B10, A10) | clock gets its own return |
  | MOSI | RX1+/RX2+ (B11, A11) | TX1+/TX2+ (A2, B2) | data with data: both settle before the SCK edge |
  | MISO | RX1-/RX2- (B10, A10) | TX1-/TX2- (A3, B3) | as above |
  | CS | D+ (A6, B6) | D+ | slow; 1 k + 100 pF and a 100 k pull-up at the module |
  | INT | D- (A7, B7) | D- | open drain, 10 k pull-up on the key board (on the module's port board until 2026-12-16 / 17); none at the hub, so a port that is off is not back-fed |
  | LED data, 5 V level | SBU1 = SBU2 (A8, B8) | SBU1 = SBU2 | 330 R at the hub, 220 R in front of the first LED |
  | 5 V | VBUS x 4 | VBUS x 4 | 3 A cable |
  | GND | GND x 4, shell | GND x 4, shell | |
  | CC1, CC2 (separate) | Rp each | Rd 5.1 k each | real USB-C roles, below |

  The cable crosses TX to RX, so **hub side and module side have different
  pin-outs**. Checked at the M1 review against the Type-C cable wiring (A2 to B11,
  A3 to B10, B2 to A11, B3 to A10, D+/D- straight, SBU1 to SBU2, one CC wire): right
  for passive full-featured cables; **active or redriver cables do not pass DC and
  do not work**. Still buzz out the real cable before M4's bench test (O2).
- **CC is used as USB-C means it**: every hub port is a plain 5 V source (Rp, VBUS
  switched on only when Rd is seen, current-limited; one **TPS25810** Type-C source
  switch per port, user, 2026-11-13, §3a), every module is a plain
  sink (Rd). That gives module detect and the per-module rail switch, and makes
  mis-plugs harmless: a module in a charger or laptop is just powered and idle
  (INT is open drain, MISO is off while CS is high, CS is held high by the key
  board's pull-up; the port board's until 2026-12-16 / 17); a phone in a hub port is charged, sees CS (3.3 V) on D+ and no
  clock or data. The hub drives SCK and MOSI on a port only while that port's CS is
  low, and holds LED data low while a module's LED rail is off.
- Modules are told apart by expander address, so **any module works in any hub
  port**: `left` 0, `numpad` 1, `right` 2 and 3 (MCP23S17 address pins, HAEN).
- Other consequences: there is no 3.3 V wire, so 3.3 V is made on the key board
  (on the module's port board until the port merge, 2026-12-16 / 17); there is one 5 V wire, so the LED rail is switched **on the key board** by
  an expander pin; the 24-pin receptacle (**Shou Han TYPE-C 24P QCHT**, JLC C456013, horizontal, hybrid, same pin grid; user, 2026-11-24, the Amphenol 12401548E4-2A chosen at M2 went obsolete; the JAE part drawn at M1
  was an upright type) sits on the key board since the port merge (see "Port on the key board" below; on the small port board before).
- **Port bay (D3, user, 2026-11-13; the receptacle moved onto the key boards 2026-12-16 / 17, below):**
  each key board has a frozen through-hole **2x6 header** in a rear bay (about
  30 x 25 mm), 2.54 mm pitch, pins on the key board, socket on the bay board (the port board until the merge, now only a pod, O10):

  | Pin | Net | Pin | Net |
  | --- | --- | --- | --- |
  | 1 | 5 V | 2 | 5 V |
  | 3 | GND | 4 | LED data in |
  | 5 | 3.3 V in | 6 | spare (to the spare-pin header) |
  | 7 | INT | 8 | CS |
  | 9 | MISO | 10 | MOSI |
  | 11 | GND | 12 | SCK |

  (Detect needs no pin: it is done on CC, by the 5.1 k resistors at the receptacle.)
  **M2 (user, 2026-11-13):** the bay is at the inner (split) end of a full-width rear strip, 25 mm deep behind the
  F-row caps; the bay board plugs on the **top side** of the key board (header pins up, socket on the underside
  of the bay board), under a small top cover. Bay geometry: `tools/pcb_keys.py` `BAY`.
  **Port board, 2026-11-13 .. 2026-12-17 (history):** D3 put the receptacle, Rd, the 3.3 V regulator, CS filter and
  pull-up, INT pull-up, 1 k in INT and 150 R in MISO (robustness review, 2026-11-14; MISO was 33 R), ESD arrays and a
  VBUS TVS on a small swappable board on the bay header, held by two M2 screws placed off-centre so it could not go on
  reversed: a worn port was a two-screw swap, a different cable would have needed only new port boards.
  `hardware/port-module` (M2 session 6, 2026-11-14): 30 x 23.5 mm, 4 copper layers with 1 oz inner copper (user,
  2026-11-14; the receptacle carries every signal twice and each pair was joined across it, +5V on inner 2), placed by
  `tools/pcb_port.py`, routed by `tools/route_hub.sh`, 5 boards of which 2 assembled in the order. **The cost study
  (user, 2026-11-25) merged it into the key boards**: `left` and `right` 2026-12-16, `numpad` 2026-12-17, each on
  2 layers; with that the board, its script, its checks and its fab order are gone. Its width (30 mm) and its two
  off-centre M2 screws are still the pod's (§2b).
- **Port on the key board (user, 2026-12-16 `left` and `right`, 2026-12-17 `numpad`; PCB sessions 2-4 of the cost
  study).** The circuit of the former port board is placed and routed on `left` (J4 receptacle, U20 AP2112K-3.3 with
  output net +3V3_LDO, U21 / U22 TPD4E1U06, D1 TVS0500, R11 1 k and R12 100 k on CS, R13 1 k and R14 10 k on INT,
  R15 150 R in MISO, R16 / R17 5.1 k on CC, C7-C9 1 u, C10 100 p; `tools/sch_keys.py`, `tools/pcb_keys.py`,
  `tools/route_keys.py` `PORT_TRACKS`), with one addition: **D2, a Schottky B5819W between the regulator and +3V3.**
  Why: a pod on the bay header feeds +3V3, and without D2 that would run into the unpowered regulator's output (its
  discharge resistor, about 60 ohm). Cost: the key board's 3.3 V rail is about 3.1 V when wired. Checked for 3.1 V against the MCP23S17
  datasheet: runs from 1.8 V (10 MHz SPI from 2.7 V; we use 4 MHz), input high 0.8 x VDD = 2.5 V from a 3.3 V hub, output
  high at least VDD - 0.7 = 2.4 V against the hub buffer's 2.0 V. The hub's 3.3 V stands 0.2 V above VDD at the inputs:
  inside the absolute limit (VDD + 0.6 V), just outside the characterised range (VDD). Chosen with the
  options UI: **left stays 2 layers** (4 layers not chosen); the receptacle sits **under the board at the rear edge
  between the two bay screws** (not chosen: at the outer side edge); the bay header J1 (2x6, pinout frozen) is
  **always fitted**, so a pod still fits (O10); **the swappable port board is given up on `left`** (agreed
  2026-11-25): a broken receptacle there is rework on the key board. +5V from the receptacle to the LED rail switch U10
  is drawn by script (1.2 mm track, 0.8 mm at the narrowest) and checked by `tools/power_path.py`: the autorouter's
  finishing pass had drawn it at 0.2 mm, which DRC accepts and 1.3 A does not. `tools/check_interconnect.py` checks
  J4 against the hub's wire plan; `tools/esd_stub.py` covers `left`.
  **`right` (user, 2026-12-16, PCB session 3)**: the same answers (2 layers; receptacle under the board at the rear
  edge between the bay screws; bay header J1 always fitted; swappable port board given up; D2 behind the regulator, 3.3 V
  rail about 3.1 V when wired). References on `right`: J4, U20, U21 / U22, D1, D2, R18 1 k and R19 100 k on CS, R20 1 k and
  R21 10 k on INT, R22 150 R in MISO, R23 / R24 5.1 k on CC, C9, C10 and C11 1 u, C12 100 p. What differs from `left`:
  **the chips are on the other side of the bay** and the LEDs of `right` are fed at the split edge, so a switch beside
  the chips would have carried 5 V out (about 40 mm) and 1.8 A of +5V_LED back (about 60 mm) through the port. **U10
  with C1-C4, R2 and the 220 R R1 now stand between the bay header and the split edge** (chosen with the options UI;
  not chosen: the switch stays by the chips, most likely a 4-layer board): the 5 V path from the header pins is about 4 mm
  (0.9 mm at the narrowest, 1.5 mm mostly), the LED rail 1.4 mm wide and about 4 mm long to the 1.0 mm bus on the
  split edge. **LED_EN moved from U2 GPB7 to U1 GPB7** (as on `left` and `numpad`; 36 mm shorter wire, user, options UI);
  the spare header J2 carries SP_U2_GPB7 in place of SP_U1_GPB7. `tools/power_path.py` checks the 5 V feed (`left` 0.8,
  `right` 0.9 mm) and the LED rail from U10 to LED1 (0.8 mm on both); `tools/esd_stub.py`, `tools/via_in_pad.py` and
  `tools/check_interconnect.py` cover `right` too.
  Routed 2026-12-17 on 2 layers (second try of `tools/route_board.sh`, one spare INT loop of the router taken off by hand):
  DRC 0 errors, 0 warnings, parity 0, 0 unconnected; 5 V feed 0.90 mm and LED rail 0.80 mm at the narrowest, ESD stubs
  0.0 mm, no via in a solder pad. The port, the 5 V feed, the LED rail, the bus to both expanders, LED data, LED_EN and
  COL0 are drawn by script (`tools/route_keys.py` `RIGHT_TRACKS`).
  **`numpad` (user, 2026-12-17, PCB session 4)**: the same answers as `left` (2 layers, lead-free HASL; receptacle under
  the board at the rear edge between the bay screws; bay header J1 always fitted with the tall cover; swappable port board
  given up; D2 B5819W behind the AP2112K, 3.3 V rail about 3.1 V when wired). References on `numpad`: J4, U20, U21 / U22,
  D1, D2, R8 1 k and R9 100 k on CS, R10 1 k and R11 10 k on INT, R12 150 R in MISO, R13 / R14 5.1 k on CC, C7, C8 and
  C9 1 u, C10 100 p (17 more placed parts, 118 a board). The circuit of the matrix, expander and LEDs is unchanged;
  LED_EN stays on U1 GPB7. Placement: the pull-ups R4-R7 in the order of the expander's pins; the spare header J2 is
  turned by 180 degrees (pin 1 at the bay's end; pin numbers and nets unchanged). **The whole strip is drawn by script**
  (`tools/route_keys.py` `NUMPAD_TRACKS` / `NUMPAD_VIAS` / `NUMPAD_ROWS`, `DRAWN`): no autorouter, the same tracks on
  every run, under a minute. 5 V feed 1.2 mm, 0.80 mm at its narrowest (between the spare header's last pin and the seat
  of H5); LED rail 0.80 mm; ESD stubs 0.0 mm; no via in a solder pad; DRC 0 errors, 0 warnings, parity 0, 0 unconnected.
  `tools/power_path.py` (numpad 0.8 mm), `tools/esd_stub.py`, `tools/via_in_pad.py` and `tools/check_interconnect.py`
  cover `numpad` too. With it **`port-module` is gone** (board, `tools/pcb_port.py`, its checks, its fab order).
- **PCB session 6 (2026-12-17, user, options UI; `right`, `plate-right` and the right case shown in KiCad and FreeCAD first): the
  dial board is merged into `right`.** The encoder is **soldered on the key board** with its **15 mm shaft** (not chosen:
  20 mm, shaft top 34.5, knob 6 mm above the caps); the plate has a **plain opening**, no hood (not chosen: a printed ring
  round the encoder); **both dial holes of `plate-right` are gone** (not chosen: the rear one as a real screw into the tray;
  leaving them open). Found on the way: Bourns measures the shaft from the top of the encoder's body, not from the board, so
  the old design's shaft top was 36.1 mm, not the 29.6 mm written here before. Now: body top 14.5 mm (1.5 above the plate),
  shaft top 29.5, cap tops 30.5; an 18 x 15 mm example knob stands 16.5 to 31.5 (knob not chosen; up to about 19 mm diameter
  fits between the caps).
  - **`right`**: J3 (JST GH) gone. New: SW111 (Bourns PEC11R-4215F-S0024, through-hole, top side, by hand), D111 (B5819W),
    R25 / R26 (1 k), C13 / C14 (10 n), U23 (TPD4E1U06 ESD footprint, not fitted, as on the dial board). A / B / C pins to the
    rear, filter parts behind the dial on the back, diode and U23 under the encoder. Nets as before; expander pins unchanged
    (U1 GPB3 / GPB4, push switch row 0 column 10). Only copper within 25 mm of the dial changed (`tools/route_keys.py right
    --dial`, can be run again); every other track of the accepted board is untouched. 0 errors, 0 parity, 0 open, 0 warnings,
    pours checked by eye.
  - **`plate-right`**: opening 14.0 x 15.5 mm (was 17.0 x 16.75), 5 holes (was 7), DRC 0.
  - **Case**: `dial-hood`, `dial-frame`, the five wires, the 7.0 x 1.4 mm wire notch in the tray's rear wall, two M2 screws
    (M2 x 6, M2 x 10) and two M2 nuts are gone. Clash checks: `right` 69 pairs, `right` with the pod 74, 0 clashes. Tray size
    unchanged. The push on the knob goes into the tray's support posts under the key board.
  - **Gone**: `hardware/dial`, its parts of the scripts and checks, its fab order, the JST SM05B-GHS-TB for it. Order: **9
    designs, 6 of them assembled** (were 10 and 6); bare boards `hub-core`, `battery`, `chain-cap`. D111, R25 / 26, C13 / 14 are
    now placed by JLC on `right` (2 of 5); the encoder is fitted by hand, one per `right` board (2 for 2 boards).
- **PCB session 7 (2026-12-17, user, options UI; both boards shown side by side in KiCad first): `left` and `numpad` are
  ordered as one panel, `left-numpad`.** 248.2 x 178.3 mm, drawn by us with `tools/pcb_panel.py` from the two accepted
  boards (`hardware/left` and `hardware/numpad` stay unchanged; the script checks copper, mask and paste object by object
  against them). 16 tabs, 5 mm wide, each with 6 break-off holes of 0.55 mm (0.35 mm between holes) outside the outline:
  after breaking, stubs of up to about 0.28 mm stay and are filed flush (the printed tray has 0.3 mm of play). Milled gap
  2 mm, wider between the boards towards the rear (left's split edge is slanted). No tabs on left's split edge and
  numpad's outer edge: a row track runs 0.57 mm inside them. Frame 5 mm on all four sides, 4 fiducials in its corners on top and bottom
  (1 mm copper, 2 mm mask opening), 4 non-plated tooling holes of 2 mm. The frame is cut open in front of both USB-C
  mouths (they stand 0.53 mm past the rear edge): 14 mm wide, 10.7 mm deep at `left`, 16.8 mm at `numpad`. Order: **5
  panels, 2 assembled**, so left and numpad always come in the same number; 295 parts placed by machine, 19 kinds, all
  on the bottom. References in the panel's placement file and BOM carry a prefix: `L_R1` is left's R1, `N_R1` numpad's.
  With it the order has **8 uploads, 5 of them assembled** (`left-numpad`, `right`, `hub-conn`, `pod`, `pod-power`;
  bare: `hub-core`, `battery`, `chain-cap`). Not chosen: V-cut (straight lines across the whole panel only; left has
  three slanted edges), tabs without holes, the board house drawing the panel (JLCPCB's panel option is for copies of
  one design), two separate orders, rails only at the rear and front. The panel suits the published rules of both
  JLCPCB and PCBWay (D6, open); what is left to ask is in `docs/board-house-questions.md`. Found on the way (JLCPCB's
  tables, 2026-12-17): Standard assembly takes single boards from 70 x 70 mm, and Economic has no white mask with ENIG
  (decided the same day, next item).
- **Order decisions (2026-12-17, user, options UI; tables, terms and part pages read at the source):** white mask and black
  silkscreen on every design **except `pod-power`: green mask, white silkscreen, ENIG, JLCPCB's Economic assembly**, ordered
  alone, no rails. `left-numpad`, `right`, `hub-conn` and `pod` go to Standard assembly. Reasons: the key LEDs SK6812MINI-E
  are "Standard Only" at JLCPCB, so no mask colour takes the key boards to Economic; `hub-conn` is Standard by its 1 oz inner
  copper; `pod` would fit Economic in green, but that oven runs at 255 +/- 5 C and Raytac allows 230 to 255 C for the
  radio module (Standard: 240 +/- 5 C). Below 70 x 70 mm JLCPCB adds the rails itself in Standard, so `pod` needs no panel.
  **Rails and fiducials on `right`, `hub-conn` and `pod` are added by the board house**, with our conditions on sides, tabs
  and receptacles (`tools/fab.py` `RAILS`, `docs/board-house-questions.md` point 6). Not chosen: black or green key boards,
  both pod boards green, one joint panel of `pod` and `pod-power`, both white, rails drawn by us. PCBWay stays an option
  (D6, open); it has no Economic / Standard split.
- **Cable-free modules are a wanted upgrade (user, 2026-11-13), not rev 9's first
  build.** The module's cable connector doubles as a **pod socket**: a later pod
  (its own controller with radio, its own AA pack and converter) plugs in where the
  cable goes and becomes the SPI master of that module's expander. Key boards stay
  the same in both cases: the pod plugs onto the 2x6 bay header (where the port board sat until 2026-12-17) and
  feeds 5 V and 3.3 V through it (O10).
  **User, 2026-11-14 (M3 session 1): the cable-free (wireless) variant of the modules must be part of the final
  hardware design before anything is built and tested**, beside the wired one: pod electronics, its board and its
  place in the shell are designed before the order (D7). The software stack is left open until the hardware
  exists. **Decided at M3b session 1 (2026-11-14): §2b** (radio-only pod with an nRF52840 module, power board and
  4 / 6 AA in a rail along the rear and outer side, the same pod as the hub's receiver); nothing is drawn yet.
- The hub has a rear **expansion port**; each key board keeps a few spare expander
  pins on a header.

## 2. Modules

| | left | right | numpad |
| --- | --- | --- | --- |
| Keys (D1; **final, D2 signed off 2026-11-13**) | 36 | 52 + dial push | 22 |
| Matrix (rows x cols), by physical position; final | 6 x 7 | 6 x 11 | 6 x 4 |
| Reader | 1 x SPI expander (13 pins used) | 2 x SPI expander (17 matrix + 2 dial) | 1 x SPI expander (10 pins) |
| LEDs (SK6812MINI-E, D10) | 36 | 52 (none under the dial) | 22 |
| Dial | none | PEC11R, 24 detents, push switch in the matrix, soldered on the key board (since 2026-12-17; the separate dial board is gone) | none |

- Switches: MX, hotswap sockets **HanElectricity CPG151101S11-2 (JLC C49352235), fitted by JLC (user, 2026-11-15,
  cost session C)**: its drawing equals Kailh's CPG151101S11 dimension for dimension (6.35 x 2.54 mm receptacles,
  2.90 mm bosses in our 3.05 mm holes, same tabs, 1.85 mm under the board), so the kiswitch footprint and the shells
  are unchanged; contacts are tin-plated (Kailh: gold over nickel), life 5000 cycles by the maker's claim; real parts
  not measured. Drawings: `build/ds/socket/`.
  One **Schottky diode per key, B5819W (JSCJ, JLC C8598, SOD-123; user, 2026-11-15; was BAT43W)**, so every module
  has full n-key rollover. Datasheet check (`build/ds/diode/`; the forward curve stops at 0.1 A, lower currents are
  extrapolated): about 0.12-0.15 V at 0.3 mA (BAT43W 0.23 V), so a pressed key reads about 0.2 V against the
  expander's 0.66 V; leakage at 3.3 V about 6 uA at 25 C, 20 uA at 50 C (BAT43W 0.035 uA; the table's maximum is
  about 20 times the curve); 183 pF at 0 V, 67 pF at 3.3 V (BAT43W 9.5 / 4.2 pF). **Two firmware rules follow:
  (1) rows that are not being scanned are driven high, never floating** (floating, the three-key ghost path puts one
  diode's leakage into a 10 k pull-up: 0.06 V typical, 1.2 V at the table's maximum, more when warm: a false key);
  **(2) at least 20 us between a row write and the column read** (a column with six keys held is about 600 pF on
  10 k: about 10 us to reach 0.8 x VDD; back-to-back SPI frames at 4 MHz leave about 4 us; writing the row on all
  three modules before reading them gives the time for free). Value-only change, no board routed again. Not a 1N4148W
  (M1 review): at the 0.3 mA of a 10 k pull-up its drop (up to about 0.68 V) leaves
  the column above the expander's guaranteed input-low level (0.2 x VDD = 0.66 V).
- **Latency target: that of a proper keyboard.** The hub scans all three matrices
  at 1 kHz or faster (about 0.1 ms per module pass at 4 MHz SPI). A keypad-scanner
  chip was rejected for this: the TCA8418 datasheet gives a fixed 25-40 ms.
- **ANSI (US) layout.**
- **Key set (D1, user, 2026-11-13)**, K860 as the model, all alpha keys 1u (stepped
  inner edge, standard caps):
  - `left`: Esc F1-F6 / ` 1-6 / Tab Q-T / Caps A-G / Shift Z-B / Ctrl 1.5, Win 1.5,
    Alt 1.5, Space 2.75.
  - `right`: F7-F12 + 2 extra 1u keys / 7-= Backspace / Y-\ / H-Enter / N-Shift /
    Space 2.75, Alt 1.75, Fn 1.75, Ctrl 1.5 (1.75u modifiers need blank or relegended
    caps); TKL nav block (Ins Home PgUp / Del End PgDn, inverted-T arrows); above it
    two keys and the dial in the rear outer corner.
  - `numpad`: K860 copy, 4 keys level with the F-row, Clr / * -, tall +, 1u Enter,
    2u 0, `.`, `=`.
- **Positions: `layout/keys.json`**, written by `tools/gen_layout.py` (parameters at
  the top; never edit the JSON by hand), drawn by `tools/render_layout.py`. Pitch
  19.05 mm. Each alpha half: rows are concentric arcs (Shift row radius 790 mm), 0° at
  the outer edge to about 10° at the split, constant pitch along each arc; the bottom
  row is straight, on the 5° chord; F-row 0.25u behind the number row; nav block and
  numpad square. Checked against the K860 print and the printed test cell
  (`mech/testcell/`: switch in the 14.1 mm cutout, cap gap at the tightest rotated
  spot, socket seating, LED window under the switch slot); **signed off by the user,
  D2, 2026-11-13**. The file is independent of where the controller sits.
- **Key board circuit (M1, 2026-11-13).** Rows are driven low one at a time,
  columns are read; diode anode towards the column, cathode on the row. Each column
  has an **external 10 k pull-up to 3.3 V**: the expander's internal 100 k is too
  slow to let a column recover between two rows at 1 kHz+. The same for the two dial
  phases. Expander pins (MCP23S17, `GPA`/`GPB`):

  | | left (addr 0) | numpad (addr 1) | right U1 (addr 2) | right U2 (addr 3) |
  | --- | --- | --- | --- | --- |
  | Columns | GPA0-6 | GPA0-3 | GPA0-7 = col 0-7, GPB0-2 = col 8-10 | |
  | Rows | GPB0-5 | GPB0-5 | | GPA0-5 |
  | Dial A, B | | | GPB3, GPB4 | |
  | LED rail enable | GPB7 | GPB7 | GPB7 | |
  | Spare, on the header | GPA7, GPB6 | GPA4-7, GPB6 | GPB5-6 | GPA6-7, GPB0-7 |

  On `right` one 4-byte read of U1 returns all columns and the dial, so a full scan
  is 6 row writes and 6 reads. INT outputs are open drain, wired together. The LED
  rail goes through a load switch with slew control (TPS22918 class, 2 A) whose
  enable is pulled down, so LEDs are off until firmware turns them on (CT 1 nF:
  about 2.5 ms rise, about 0.2 A inrush). LED chain: 100 nF per LED, bulk capacitor
  at the switch output, 220 R in front of the first LED's data input.
  **Decoupling places (M2 session 9, 2026-11-14, from the PCB review):** each LED's 100 nF sits between the LED and
  the key's diode, its +5V pad 2.1 mm from the LED's VDD pad centre to centre (0.6 mm between the pads) and its
  ground on its own via 1.1 mm away, in line with the switch's peg hole (**user, 2026-11-14**; it was west of the
  LED on 9.5 mm of track; one capacitor on `left`, CL32, found no room for its via and is grounded by the pours
  only); the expander's 100 nF sits in front of its VDD / VSS pins (9, 10), each pin on a 3.2 mm track straight to
  its pad (was 13 mm away).
- Stabilisers: Cherry MX plate/PCB 2U footprint from the vendored kiswitch subset.
- **Printed plates first (user, 2026-11-15, cost session C; the FR4 plates below stay as the fallback).** Part
  `plate-print` of `mech/case/build_case.py`, from the `printed` block of `tools/pcb_plate.py`: ASA, **5.0 mm, ribbed**:
  a 1.5 mm skin with the M0 test cell's 14.1 mm cut-outs, 15.6 mm square pockets under it for the switch latches,
  pockets for the stabiliser housings and wire (sizes from memory: `PRINT_STAB`, `PRINT_WIRE`), ribs everywhere else
  down to 0.2 mm above the key board, 6 mm bosses at the plate screws standing on the board (no loose spacers; the
  same M2 x 10). **Same outline, top face and holes as the FR4 plate, so no tray or cover part changed (the dial's two holes and its opening went with the dial board, 2026-12-17; the printed plate follows `tools/pcb_plate.py`)** and
  either plate fits. Bending stiffness per key pitch at a row of cut-outs (estimate, E = 2 GPa): 75 kN mm2 against
  38 for FR4 1.6 mm and 2.8 for a flat 1.5 mm print. 29 / 62 / 112 g (numpad / left / right). Printed top face
  down, no supports. **`right` (240.6 x 170.2 mm) in one piece, on the H2S** (it fits the CORE One with 4.7 mm to
  spare); the risk is shrink, not size: the report gives a check distance between two holes (154.01 / 200.95 /
  272.87 mm), 0.1 % of scale error is 0.15 / 0.20 / 0.27 mm against sockets fixed on FR4; correct XY in the slicer.
  **`fit-plate`** (64 x 46 mm round the first stabilised key) is printed first: latch pockets, stabiliser pockets.
  0 clashes in all six shells. Not modelled: switch bodies and stabilisers.
- **Plates, FR4 fallback (M2 session 8, 2026-11-14): `hardware/plate-{left,right,numpad}`, 1.6 mm FR4, no copper** (user, 2026-11-14:
  1.6 mm, the stock thickness, inside Cherry's 1.5 +/- 0.1 mm; was 1.5 mm as rev 8). Generated by `tools/pcb_plate.py`
  from `layout/keys.json` and the key board outline: **the key board's own outline with the port bay cut away to the
  inner edge (user, 2026-11-14)**, so plate and key board share the strip and front screw places (5 on `left` and
  `right`, 4 on `numpad`); 14.0 mm square switch cut-outs with 0.5 mm corners (Cherry's figure for a machined plate;
  the test cell's 14.1 mm was for FDM), Cherry stabiliser cut-outs with the wire notch on the large-hole side, a slot
  over the spare-pin header, an opening at the dial (17 mm, provisional, until 2026-12-17; **now 14.0 x 15.5 mm** for the encoder soldered on the key board, no holes of its own). Plate top
  5 mm above the key board. The script checks every cut-out against the routed key board's footprints and stops on
  a mismatch; least web 1.44 mm (switch to stabiliser cut-out). DRC 0 errors, 0 warnings.
- **Key board outline (M2, user, 2026-11-13):** four straight edges with 3 mm fillets (outer, front parallel to the
  bottom row, inner along the split, rear parallel to the F-row chord), 4 mm beyond the caps at the sides, 6 mm at
  the front; all SMD parts on the back; provisional M2 holes, final with the case (M3). On `right` the split edge mirrors
  left's angle (user, 2026-11-13), which leaves a wedge of empty board in front of N / Space; the port bay is the same on
  every module (one port board until the port merge; since 2026-12-16 / 17 the receptacle is on each key board, no port board), only its place in the strip mirrors. **Board house (D6): JLCPCB
  or PCBWay (open since 2026-12-17; JLCPCB was chosen 2026-11-13), the same house makes and assembles.** `left` and
  `numpad` are ordered as one panel (PCB session 7, above). Placement is generated by `tools/pcb_keys.py`, routing by
  `tools/route_keys.py` (one scripted pattern per key cell, the rear strip autorouted; all three key boards routed
  2026-11-13, DRC 0 with parity). The rows start at the west end on every module, so the LED supply enters along the
  west edge: on `right` that is the split edge, and its LED rail switch sits beside the bay instead of mid-strip (since 2026-12-16, with the port on the key board, between the bay header and the split edge).
- **Key LEDs: SK6812MINI-E chain (D10, user, 2026-11-13)**, one per key, reverse
  mount through a 3.4 x 3.0 mm board window south of the switch, one data wire per
  module. Chain order (M2): every row west to east, top row first; the index of each key's LED is in `layout/keys.json`. Chosen over rev 8's IS31FL3733 matrix (I2C would add 2-3 cable wires, no
  TinyGo driver, 28 matrix nets per module, chip must not be power-gated). Costs
  accepted: about 1 mA per LED with the rail on and the LEDs dark (datasheet typ,
  about 110 mA for 110 LEDs), so **the hub switches the LED rail off whenever the
  LEDs are off**; a dead LED cuts the chain behind it; the 3.3 V data line needs a
  5 V level shifter at the hub (74AHCT125 class; VIH is 0.7 x VDD). Driver:
  `tinygo.org/x/drivers/ws2812` (PIO on RP2350). Source: not found at Mouser so far
  (Adafruit 4960 packs, or OPSCO parts from another distributor); to settle in the
  M1 parts list.

## 2a. Key-module shell (M3 session 1, 2026-11-14)

`mech/case/build_case.py` (FreeCAD), fed by `tools/case_dump.py` (reads the routed key board and the plate). Done for
`numpad`; `left` and `right` use the same script (the bay parts are built in the bay frame).

- **Held by screws from the top into inserts (user, 2026-11-14)**: a flat-bottomed ASA tray (floor 2.4 mm, 4.0 mm
  cavity under the board, wall 2.4 mm with 0.3 mm to board and plate, wall top 1 mm above the plate); the key board
  lies on bosses with Ruthex M2 inserts under **its existing M2 holes, which are now final** (no board changed) and
  on 4 mm support posts at the key cell corners; a 3.4 mm printed spacer and an M2 x 10 at each plate hole.
- **Port bay**: the port board stands 11.04 mm above the key board (header body + 8.5 mm socket) on two printed
  sleeves; a cover over the bay (skirts between the F-row caps and the port board, and over the plate's notch edge)
  with the cable opening (13.5 x 7.5 mm, takes the plug's overmould) in its rear wall; one M2 x 22 at each bay hole
  holds cover, port board, sleeve and key board in the tray's insert. Cover top 14.6 mm above the plate, about 3 mm
  under the cap tops. The cover is the wired variant; the pod variant (§1) replaces it. (M3 session 1; since the port
  merge, 2026-12-16 / 17, no module has a port board: the tall cover stays, its cable opening closed, and the receptacle
  sits under the key board, below.)
- **Left, wired, port on the key board (user, 2026-12-16)**: the receptacle is under the key board, axis 4.77 mm above
  the tray's underside, its mouth 0.53 mm past the board edge. **Window in the tray's rear wall 25.5 x 7.5 mm, closed on
  all sides, 12 mm wider towards the outer side** (6.75 mm to the split side, 18.75 mm to the outer side) so a
  side-angled plug fits too, plus a **groove in the wall's inside face** for the receptacle's mouth (9.6 x 0.53 mm).
  The tall bay cover stays, its cable opening closed on `left`. 1.02 mm of material under the window; the angled
  plug head is assumed a box 7.0 mm high reaching 18.0 mm from the plug centre: **to be checked with the fit print
  `build/case/left/left-fit-bay.stl`**. 0 clashes (62 pairs). The pod variant of `left` has the
  groove but no window: the receptacle is hidden behind the pod's rail. Not chosen: 13.5 mm straight-only window, slot
  open to the top, low or flat lid, solder jumper, rails joined.
- **Right, wired, port on the key board (user, 2026-12-16)**: as `left`, mirrored: closed 25.5 x 7.5 mm window and
  groove (9.6 x 0.53 mm) in the tray's rear wall, bay header always fitted with the tall cover, cable opening closed.
  Window in bay coordinates a -8.00 .. 17.50 (6.75 mm to the split side, 18.75 mm to the outer side), z 1.02 .. 8.52,
  1.02 mm of material under it, wall 1.87 mm behind the groove, 0.33 mm of air each side of the receptacle, 3.41 mm to
  the strip-hole boss. Bay sleeves 12.64 mm, bay screws still M2 x 22. The tent-base rear insert on the split side
  moved from (-15.4, 11.5) to (+17.7, 11.4) in bay coordinates, out from under the LED switch parts; tray size
  unchanged. 77 pairs wired, 82 pairs pod, 0 clashes; the pod variant has the groove only, no window. Fit print
  `build/case/right/right-fit-bay.stl` (same assumptions as `left`'s).
- **Numpad, wired, port on the key board (user, 2026-12-17, the answers for `left`)**: closed 25.5 x 7.5 mm window
  and groove in the tray's rear wall, bay header always fitted with the tall cover, its 13.5 x 7.5 mm cable opening
  closed (it was open until then, for the plug in the port board). Window, groove, walls, sleeves and
  screws measure as on `left`; 0 clashes (31 pairs). Pod variant: groove only, 1.87 mm of wall to the rear cell's lane, 0 clashes (47 pairs).
- **D8 (user, 2026-11-14)**: **negative tilt by screwed-on front foot bars, swappable, 4 and 7 degrees**, the tray
  bottom stays flat (flat = no bar; two inserts set from below in the tray); **tenting by a separate printed base
  per alpha half** (the numpad stays untented; angle to be taken from the user's K860, about 7 degrees from memory);
  **palm rest separate and attachable**, one per alpha half, none on the numpad.
- Feet: four 3M Bumpon recesses (8.4 mm); the tilt bars carry their own.
- **`left` and `right` (M3 session 3, 2026-11-14)**: the same script; wired trays 154.4 x 169.6 mm (`left`) and
  246.0 x 175.6 mm (`right`), 14 clash pairs / 26 with the dial (the dial parts are gone since 2026-12-17), 0 clashes. The bay cover is mirrored on `right`
  (its open side faces the outer end; found: it was built along the whole rear strip). The tilt-bar inserts now keep
  clear of the foot recesses.
- **Dial on `right` (2026-12-17, PCB session 6: see §2, "PCB session 6")**: the encoder is soldered on the key board, its body top 14.5 mm and
  shaft top 29.5 mm; the plate has a plain 14.0 x 15.5 mm opening; no board, hood, frame, wires, notch, screws or nuts.
  **Replaced**: the dial board on the plate, as follows (history, user, 2026-11-14): the key board runs on under the dial and only 3.4 mm lie between key board
  and plate, so **the dial board lies on top of the plate, long end to the rear**, held by **two M2 screws through
  two new holes in `plate-right`** (the dial board's H901 / H902; front M2 x 6 (2026-11-21: an M2 x 5 held 1.4 of the nut's 1.6 mm), rear M2 x 10 through the hood) into
  nuts held by a printed frame between key board and plate (`dial-frame`). The plate's dial opening became
  17.0 x 16.75 mm (encoder pins and lugs; least web 1.25 mm to the front hole; 2.6 mm since 2026-11-23, when the dial board grew 1.4 mm to the front and its front hole moved 1.35 mm, section 3d); `plate-right` re-run by
  `tools/pcb_plate.py` (DRC 0, fab output again); **the key board is not changed**. A printed hood (`dial-hood`,
  top 22.0, cap tops about 30.5) covered the board's rear end, its plug and the wires; the five wires go to the rear
  wall, down a 7.0 x 1.4 mm notch in its inner face and forward under the key board to J3 (on its underside,
  17 mm from the edge). Shaft top 29.6 with the 15 mm shaft (**wrong**: Bourns measures from the top of the encoder's body, so it was 36.1 mm). Serviced from the top.
- **Tent base joint (user, 2026-11-14)**: **screwed, four M2 from below** into tray inserts: the two tilt-bar
  inserts and two new ones near the rear edge (in the `left` and `right` trays, both variants; the numpad has
  none). **The base's underside repeats the tray's insert pattern and feet**, so the same tilt bars screw under it.
- **Palm rest joint (user, 2026-11-14)**: **a 3 mm tongue of the palm rest under the tray's front, two screws into
  the tilt-bar inserts; with the palm rest fitted the pose parts go under both**: the tilt bar sits under the palm
  rest's front edge (a taller bar from the same script), the tent base is printed in a long form. Reason: a palm
  rest hung on the tray's front is a 72 mm lever under the hand. Drawn in M3 session 4 (next point).
- **Pose parts (M3 session 4, 2026-11-14; `mech/case/pose_case.py`, called by `build_case.py` for `left` and
  `right`, both variants; options shown in FreeCAD by `mech/case/pose_preview.py`)**. User decisions (options UI):
  - **Tent: 5 and 7 degrees, a base for each** (swappable as the tilt bars; the K860 was not measured: its wave is
    curved, so a flat base at its steepest slope would over-tent). **`left`'s base is lifted so both split edges
    stand at one height** (`right` is 91.7 mm wider, one plane from the desk would put the right hand 12 mm higher
    at 7 degrees): lift 8.0 / 11.3 mm at 5 / 7 degrees. Base thickness: 5.0 mm at `right`'s outer edge, 13.0 /
    16.3 mm at `left`'s, 26.5 / 35.2 mm at the split edge (wired; 28.2 / 37.5 wireless); highest cap about 59 / 67
    mm above the desk (60 / 70 wireless). `right`'s nav keys slope with the half.
  - **Palm rest: 100 mm deep, 26 mm high, pillow top** (23 mm at the tray, 26 mm at 40 mm, 8 mm at the front, all
    above the tray's underside; cap tops are at 30.5). I recommended 85 x 22: at 26 the heel of the hand may touch
    the bottom row and the thumb the rest's edge; to judge on the print. Sides run straight to the front (along the
    split line the two rests would cross), front edge parallel to the tray's front, top edges rounded 3 mm.
  - Parts: `palm` (tongue 3 mm under the tray's front between the bar positions, two M2 x 6 (2026-11-21: an M2 x 8 bottoms out in the 4.6 mm insert hole and presses on the key board) into the tilt-bar
    inserts, head recess 1.4 mm; holes for the tray's front Bumpons; its underside lies 3 mm under the tray's, so
    flat on the desk the tray's front stands 3 mm higher, 1.3 to 1.4 degrees; four own Bumpons; two inserts from
    below 12 mm behind its front edge). `tiltp4` / `tiltp7`: bar under the palm rest's front edge, 13 to 16 mm /
    26 to 30 mm at its screws. `tent5` / `tent7`: frame (18 mm rim, open middle) under the tray, four M2 x 6
    through access bores into the tray's four inserts. `tent5-long` / `tent7-long`: under tray and palm rest,
    stepped 3 mm for the tongue, front screws M2 x 10 through base and tongue.
  - **Found: the base's underside cannot carry inserts where the tray has them** (the access bores for the base's
    own screws come out there). Its two inserts lie `BAR_ALT` = 20 mm inward of the tray's along the front, and
    **the tilt bars (`tilt4`, `tilt7` of `left` / `right`) have both hole pairs**, so the same bar fits tray and
    base. The feet pattern is the tray's. The long base carries the tray's rear feet, the palm rest's front feet
    and its two inserts, so `tiltp*` fits under it (0.7 degrees steeper there: the palm rest's underside is 3 mm
    lower than the tray's and the base's is one plane).
  - Print: bases desk face down (the STL is laid flat), palm rest FLAT on its underside since 2026-11-21 (user: load across the layers; three front feet, the third mid-span; `right`'s is 246.5 x 130.7 mm, so the H2S) (before: standing on its outer end, the STL turned;
    the tongue rules out standing on the rear face; `right`'s is 246 mm tall, 265 mm wireless), bars top face
    down. **The long bases are 270 to 304 mm deep: H2S only.** Volumes: bases 235 to 815 cm3 as frames, palm rest
    400 to 676 cm3 as a solid (infill by the slicer).
  - To judge on prints: the palm rest's joint (a 20 N hand at mid span with a tilt bar under the front puts about
    50 N of pull on each of the two front inserts, estimate); the driver's reach in the access bores (up to 35 mm
    deep, 4.8 mm wide); the tongue's 1.6 mm under the screw heads.
- **Hub: `hub-core` and `battery` stay 94 mm (user, 2026-11-14, final)**; the room to the 114 mm shell is for walls,
  seam magnets and grips.

## 2b. Wireless variant of the modules (M3b session 1, user, 2026-11-14)

Hardware only; the software stack (link protocol, pairing, firmware of pod and receiver) is open until the boards
exist. Decided through the options UI, the numpad shell shown in FreeCAD. **No key board, hole, outline or bay
changes: no board is placed or routed again.** Nothing below is drawn yet; parts marked "candidate" are from memory
and are checked against their datasheets when the schematics are written.

```
 cells (4 or 6 AA, in the rail)                      radio pod, in the bay (2 screws)
   |                                                +---------------------------------+
   v                                                |  nRF52840 module                |
 +-- power board (in the rail, behind the bay) --+  |   SPI master, INT (wake), CS    |
 | fuse, reverse protection                      |  |   LED data -> 5 V level shifter |
 | 3.3 V buck, always on, uA idle  --- +3V3 -----+--+-> 3.3 V                         |
 | 5 V buck-boost, about 0.5 A     --- +5V_LED --+--+-> 5 V                           |
 |   enable (off by default)      <--- EN_5V ----+--+   USB-C (USB 2.0): flashing     |
 | pack divider                    --- VBAT_S ---+--+   SWD pads, reset button        |
 +-----------------------------------------------+  +----------- 2x6 socket ----------+
              6-wire lead                                             |
                                                      frozen 2x6 bay header (key board)
                                                      or hub-core's own bay header (since 2026-12-17)
```

- **Radio pod = the bay board, radio only (user)**: a soldered **nRF52840 module** (MDBT50Q class, candidate) on a
  board of the port board's size and holes (30 x 23.5 mm, 2x6 socket underneath, two M2 screws; the port board of §1, gone since 2026-12-17), so a dead radio is a
  two-screw swap of a small board. On it: the module, a single-gate 5 V level shifter for LED data (fed from the
  5 V pins), CS and INT pull-ups, series resistors, the lead connector, a **16-pin USB-C receptacle on the module's
  own USB for flashing and a console (user; it does not power the module and does not make it wired)**, SWD pads,
  a reset button. The pod is the SPI master of the module's expander(s) and wakes on the INT line. Header pins as
  the former port board (§1): 5 V and 3.3 V are fed INTO the key board from the lead.
- **Power board at the cells (user)**: converters, fuse and the pack input are on a second small board in the
  battery rail, behind the bay; a 6-wire lead joins it to the pod (+5V_LED, +3V3, 2 x GND, EN_5V, VBAT_SENSE). A
  dead converter is a swap of that board only. Input **4.0 to about 10 V, so the same board takes 4 or 6 cells**:
  3.3 V by an always-on buck with microamp idle current (candidate TPS629210), 5 V for the LED rail by a
  buck-boost that is off unless the pod enables it (candidate TPS63070 family, as the hub's first converter).
- **Cells (user): 6 x AA on `left` and `right`, 4 x AA on `numpad`**, NiMH (alkaline tolerated), charged outside
  the keyboard, as the hub's packs. The user first asked for cells under the modules; shown and withdrawn: an AA
  is 14.5 mm and the tray has 4 mm under the board, so cells under the keys raise every key by about 19 mm.
- **Place (user): a battery rail along the rear edge and the outer side of each module**, at desk level, 19 mm wide
  and 19 mm high (lower than the bay cover, key height unchanged), cells in single file, changed from above. The
  rear part ends behind the bay, so the lead to the pod is short on every module. `numpad`: 3 cells along the
  right side, 1 cell and the power board (about 48 x 14 mm, provisional) along the rear; the module grows from
  88.6 x 154.4 to 107.6 x 173.4 mm. The pod's service port faces the rear above the rail (bay board top 20.64 mm,
  rail top 19 mm; the plug's overmould needs a notch of about 0.5 mm in the rail's lid). Preview:
  `mech/case/pod_preview.py` (envelopes only; the script is gone since 2026-12-17). **Found, open: `left` takes only 5 cells in single file** (side 3,
  rear 2 beside the power board; its rear edge is 141 mm); the sixth needs a doubled piece of rail or another
  place for the power board. `right` (241 mm rear edge) takes 6.
- **LEDs on battery (user): capped.** The 5 V converter is sized for about 0.5 A (2.5 W) and is off by default;
  the LED rail is on only while LEDs are lit (the dark chain alone draws 22 / 36 / 52 mA). Estimates, to measure:
  months per charge without LEDs; at 5 mA per LED about 15 h on `numpad` (4 cells) and about 9 h on `right`
  (6 cells). Full brightness needs the cable.
- **Hub side (user): the same radio pod, first on a carrier board, now on `hub-core` itself** (gone since
  2026-12-17: the carrier `hub-radio` is merged into `hub-core`, see §3a "PCB session 5"). It was a passive board on
  the core's 2x5 expansion header (found: the header carries +3V3, +5V, GND and GP0 / GP1, which are also UART0;
  SP1-SP4 reach no Pico pin): 2x5 socket, a 2x6 header and two M2 holes as a key board's bay, the pod's 3.3 V pin fed
  from the Pico, UART on two of the pod's SPI pins, the spare pin tied low so the pod knows it sits in the hub. Now
  `hub-core` carries the 2x6 bay header J3 itself, with the same nets. The Pico's own radio stays free for the host
  link (M6). Chosen over the Pico 2 W's radio
  (Bluetooth only, 7.5 ms connection interval at best, one radio for three pods and the host) and over a Nordic
  core board. One radio board design in four places.
- **One design for all three modules**: one radio pod, one power board; the rail print and the cell count differ
  per module.
- **Decided at M3b session 2 (user, options UI, 2026-11-14)**: **on / off slide switch on the converters' enables**
  (carries no load current); **cells in printed pockets with bought spring / button contacts**, wired in a printed
  channel (slots need a fit print); **lead = JST GH, 6 pins, 1:1**; **32.768 kHz crystal fitted, and the pod board
  made roomier** (user's own wording: easy to work on, good properties; how it grows is decided at the board session
  with the shell in FreeCAD: the bay is 30 mm wide between the screws' key-board parts, so the room is to the rear,
  over the rail, which also gives the antenna its free edge). **Sixth cell on `left`: the user proposes a wider left
  shell on its outer side**, the strip beside the keys kept for later LEDs or buttons. My estimate, not modelled:
  about 20 mm more width makes the rear run three cells long (3 rear + 3 side); anything in that strip would be a
  small board on the spare-pin header, the key board stays as routed. To show in FreeCAD at left's shell (M3).
- **Schematics (M3b session 2): `tools/sch_pod.py`** writes `hardware/pod`, `hardware/pod-power`, `hardware/hub-radio`
  (gone since 2026-12-17) and `firmware/pod-pinmap.json`, then checks the netlists (bay socket against the key boards' table, the lead pin
  for pin on both boards, every module pin, IC pins against a second copy of the datasheet tables, the carrier
  against hub-core's expansion header; since 2026-12-17 the bay header J3 of `hub-core` is checked instead).
  ERC 0 on all three. Datasheets read: TPS629210, TPS63070, TPS2553,
  MDBT50Q-1MV2, nRF52840, SN74AHCT1G125, AO3401A, MF-MSMF, JST GH, USB4085 (`build/ds/`).
  - **`pod`**: MDBT50Q-1MV2 with VDD = VDDH = 3.3 V (normal-voltage mode; the 32 MHz crystal and the REG1 inductor
    are inside the module). SPI on pins that are not "low frequency only": SCK P0.19, MOSI P0.21 (33 R each),
    MISO P0.20, CS P0.23 and INT P0.22 (100 k pull-ups), LED data P0.24 through a 74AHCT1G125 on the 5 V pins
    (100 R out, 100 k pull-down in), EN_5V P0.15, pack sense P0.04 (AIN2), status LED P0.06, hub detect P0.25
    through 1 k to bay pin 6, crystal on P0.00 / P0.01 with 12 pF. USB-C (GCT USB4085) on the module's USB: VBUS
    feeds only the USB regulator pin (2.2 R, 10 uF), 27 R in D+ / D-, Rd on both CC, USBLC6-2. **The pod must be
    powered from the lead or the hub to be flashed.** Debug: 2x5 1.27 mm Cortex header (my choice over bare pads:
    any debugger's cable fits), reset button. Lead J2: 1 +5V, 2 GND, 3 EN_5V, 4 VBAT_SENSE, 5 GND, 6 +3V3.
  - **`pod-power`**: pack on a 2-pin JST XH (my choice: 3 A contacts; the GH's 1 A is too little for the pack
    line), MF-MSMF150/16X fuse (ordered as MF-MSMF150/24X-2, same 1812 and ratings, 24 V; user 2026-11-24) (user, 2026-11-14: 1.5 A at 23 C, 1.08 A at 50 C, trips at 3.0 A; was the 110), AO3401A against a reversed pack (10 V Zener on its gate, 47 uF on the pack rail),
    slide switch C&K OS102011MA1QN1. **TPS629210** (27.4 k on MODE/S-CONF: VSET mode, automatic power save, output
    discharge; FB/VSET open = 3.3 V; 2.2 uH, 22 uF). **TPS630701** (fixed 5.0 V, power save, 1.5 uH, 2 x 22 uF +
    10 uF), enabled only by EN_5V (1 k, 100 k pull-down), **behind a TPS2553 with 49.9 k: the LED rail is capped at
    475-565 mA in hardware** (added by me: the converter alone would give 2 A and the lead's contacts carry 1 A).
    Pack divider 2.2 M / 680 k behind the switch. Test pads for the pack rail, 3.3 V, 5 V, GND.
    **M3b session 5 (user, options UI, 2026-11-14)**: a 10 uF / 25 V 0603 across the 5 V converter's VIN pins and
    pin 15 (new part; EN leaves between its pads), the 10 uF 0603 output capacitor moved under pins 5 / 7 / 8
    (it was 2.5 mm away: no second new part needed, the datasheet's C4 is this one), 100 nF at the TPS2553's IN
    pin (new part), the pack path wide behind the fuse too (fuse to FET 0.8 mm, VPACK 1 mm on top from the FET to
    the 47 uF can and into the converter's bulk capacitor). Outline, holes, connectors and switch did not move.
    **Pack cut-off (review finding, added)**: a divider on the 3.3 V converter's precise enable turns the module
    off at 0.9 V per cell and on again at 1.0 V per cell; without it the converter runs a NiMH pack down to
    2.75 V. **Its top resistor depends on the cell count: 1 M for 4, 1.33 M for 5, 1.65 M for 6 (drawn)**: the one
    part that differs between modules (**session 3: replaced by a solder jumper, below**). Idle cost: the two dividers draw about 6 uA at 7.2 V. Off: 3 to 13 uA.
  - **`hub-radio`** (gone since 2026-12-17: its bay header J3 and the 10 uF C4 are on `hub-core`, same nets):
    2x5 socket onto hub-core's expansion header, a bay header, 10 uF. GP0 (UART0 TX) to bay pin 9
    (the pod's MISO pin), GP1 (UART0 RX) from bay pin 10 (its MOSI pin); bay pin 6 to GND; CS, SCK, INT to
    SP1-SP3 (no Pico pin today, for a later core board). **Hub firmware must not start I2C0 on GP0 / GP1 when the
    pod is fitted** (`firmware/hub-pinmap.json` now says itself that GP0 / GP1 are UART0 with a pod fitted).
  - **Independent review (Opus, datasheets and netlists only)**: nothing wrong in pins, ratings or UART
    direction; 3 should-fix and 9 notes, all taken into the generator except two left as limits: the fuse held
    only 0.85 A at 50 C, which is the pack current if the LED rail sits in its limit at a 4.0 V pack (firmware
    budget: 450 mA; **closed in session 5 by the MF-MSMF150/16X**); `hub-pinmap.json` as above. Not checkable from the files: USBLC6-2 pinning (no datasheet on
    disk), whether the slide switch is break-before-make (its third contact is left unused, so it cannot short
    the pack either way), capacitor derating (no part numbers yet).
- **Boards (M3b session 3, 2026-11-14)**: `tools/pcb_pod.py` places `pod`, `pod-power` and `hub-radio` (gone since 2026-12-17),
  `tools/route_hub.sh <board>` places, routes and checks each; DRC 0 errors, 0 unconnected, parity 0 on all three;
  fab outputs by `tools/fab.py`. **Decided by the user (options UI, numpad shell and rail shown in FreeCAD)**:
  - **Pod grows straight to the rear, over the rail: 30 x 50.7 mm** (bay frame a -15 .. 15, t 1.5 .. 52.2). Measured
    first: its parts need 735 mm2, the port board's 30 x 23.5 mm is 705 mm2, so one-sided at that size was never
    possible. Sideways was ruled out (the bay is at opposite ends on `left` and `right`). 4 copper layers (my
    choice, not asked: inner 1 is a GND plane under the module). Module with its **antenna end on the rear edge** (body 0.3 mm inside it),
    2.7 mm from the east edge; the footprint's own rule area (12.4 x 3.75 mm, all copper layers) is free of tracks,
    vias, pours and foreign pads on all four layers (`pcb_pod.py --check`). USB-C at the rear edge, its shell ends
    flush with the rail's rear face (board edge 2.51 mm inside it); lead connector on the west side over the rail,
    mouth to the west; debug header, reset button, status LED and level shifter over the bay. Socket and holes
    checked against the bays of the three routed key boards (worst offset 0.005 mm). **Cost, accepted with the
    choice**: the antenna sits about 3 mm above the rail with the power board 14 mm under it and steel cells
    beside it: range to be measured at bring-up; the fallback is the MDBT50Q-U variant with an antenna socket
    (same footprint).
  - **Rear leg of the rail 27 mm deep (side leg stays 19), power board 48 x 22 mm**, one side, 4 copper layers (my
    choice). Measured first: its parts need 627 mm2, the 48 x 14 mm guess was 672 mm2. `numpad` becomes
    107.6 x 181.4 mm. West end: pack plug (mouth to the west, into a wiring channel beside the rear cell: the
    cell lies in the front lane of the rear leg), fuse, reverse FET, 47 uF can; slide switch on the rear edge
    (actuator through the rail's rear wall, about 1.6 mm proud of a 2 mm wall); converters in the middle; **lead
    connector vertical (JST BM06B-GHS-TBT, plugged from above) in the rear-east corner. The front-east corner
    (15.5 x 6.6 mm) is cut away**: found in FreeCAD after the choice, the numpad's three side cells with a contact
    end about 6 mm inside the board's rectangle. Two M2 holes on the front edge, both in the west half: the east
    end needs printed posts under it (the lead is pushed in there).
  - **Cell count by a solder jumper**: 1.65 M is always fitted (6 cells, as delivered); bridging `JP1` puts
    2.55 M in parallel (1.0 M, 4 cells: `numpad`). One assembled board for every module. (I offered a 3-pad
    jumper; a 2-pad one that is only ever bridged does the same without a cut.) 5 cells are no longer provided for.
  - **Copper, group D (user, options UI, 2026-11-24)**: `pod-power` VOS (TPS629210 pin 3) by two vias and the back to the 22 uF's pad, the inductor's output into that pad scripted beside it (not chosen: the autorouter's 8.5 mm between the inductor's lands); `pod` +5V (LED rail from the lead to the bay socket) a 0.8 mm trunk on inner 2, about 36 mOhm, 20 mV at the 565 mA cap (not chosen: 0.4 mm as routed, 1 oz inner copper); inner copper of both boards stays 0.5 oz. The 47 uF can clears the rail in all three pod shells (1.09 mm at the least, as its courtyard box).
  - **Kept (user)**: TPS2553 LED rail cap, 47 uF can and gate Zener, 2x5 debug header, pack on a JST XH plug;
    also kept: status LED, four test pads, the carrier's SP1-SP3 wires (now on hub-core's bay header J3).
  - **Footprints** (`tools/gen_kicad.py`, from the datasheets): `TI_VQFN-HR-15_2.5x3mm_RNM0015A` (land pattern
    4222000/B; the VIN and VOUT leads are U-shaped, drawn as two legs and a bar), `L_Coilcraft_XGL3530` (lands
    0.81 x 3.2 mm, 1.8 mm apart; drawing from a distributor's copy of Document 1607, 2020: compare with Coilcraft's
    current sheet), `L_Coilcraft_XFL4020` (0.98 x 3.4 mm, 2.37 mm apart, Document 745-3). **KiCad's
    `RF_Module:Raytac_MDBT50Q` against Raytac's spec: outline 10.6 x 15.6 mm, 61 pads (55 numbered round the edge
    plus 6 inner), antenna end, the 10.5 x 3.8 mm no-ground area and the 1.6 x 1.2 mm top-layer patch 2.95 mm from
    the edge all agree; Raytac's separate footprint package could not be downloaded, the review checked every pad
    against the spec's drawing instead.**
  - **Scripted copper** (`route_hub.py` `pod_power_copper`): the two converters' supply and switch pins to their
    capacitors and inductors, 0.25 mm, each under 5 mm; the rest by the autorouter (supply nets 0.5 mm) and the
    finishing pass. The GND via pass and the finishing pass now respect footprint rule areas and the power
    board's notch.
  - **Hub (superseded 2026-12-17: the pod stands on `hub-core` itself, front left, on two printed posts, see "PCB
    session 5" below)**: the carrier (`hub-radio`, 27.5 x 20 mm, 2 layers, stepped round the stack connector) sat on the
    expansion header at the rear left; the bay is turned by 180 degrees, so **the pod points to the front of the
    tower, above the Pico** (the other way its rear end would pass the rear wall). Socket checked pad by pad
    against the routed `hub-core`. Found: the pod's module top is 27.3 mm above the core board, the plain shell
    tube of the section ends 19.5 mm above it: **the tower's core section must be at least 9 mm taller with the
    radio fitted** (M3 hub shell). The two antennas (Pico at x -35, pod at x -47, 13 mm higher) are close: the
    host link and the module link may disturb each other, to measure at M6.
  - **Independent PCB review (Opus)**: footprints, module pads (every coordinate against the spec's drawing, which
    settles the pad pitch), mating and the lead found correct. Fixed: PGND of the 5 V converter (inductor at
    1.15 mm, two PGND vias between its pads, two vias at each capacitor), the 3.3 V output capacitor at the chip's
    GND end, pack current on top at 1.0 mm, crystal under its pins, level shifter capacitor at its pin, through
    vias, module 0.3 mm inside the edge. Left open: GND copper and the USB-C shell beside the antenna area on the
    rear edge (moving the port is a user decision), an 0603 at the converter's VIN / VOUT pins, D+ on a stub at the
    ESD array, a support for the carrier in the hub (done 2026-11-14 by a wall shelf; since 2026-12-17 by two printed posts), the "buried" via mark on `hub-conn`, `port-module` (gone since 2026-12-17)
    (**fixed 2026-11-14, user: `route_hub.py <board> --through-vias`, 262 / 12 / 8 vias, drill files identical before
    and after, DRC unchanged**).
- **Shell (M3b step 3 with M3 session 2, 2026-11-14)**: `mech/case/pod_case.py`, loaded by `build_case.py` with
  `CASE_VARIANT=pod` (output `build/case/numpad-pod/`); `numpad` only so far. **Decided by the user (options UI, each
  shown in FreeCAD)**:
  - **Service port stays on the pod's rear edge; the copper beside the antenna is cut back**: a rule area `ANT_band`
    (no tracks, vias or zone copper on any layer) from 0.6 mm east of the USB-C shell's lug to the east edge, 4.15 mm
    deep (`route_hub.py` `ANT_BAND_*`). `pod` routed again, same placement; measured: 0 mm2 of copper in the band.
    The shell itself stays 5.3 mm from the antenna area: range is measured at bring-up, fallback MDBT50Q-U.
  - **Superseded 2026-11-23 (user, options UI, candidates shown in FreeCAD): the service port is on the pod's WEST
    edge**, mouth to the west, centre 42.9 mm behind the F-row cap line, just in front of the antenna band; the lead
    connector J2 moved 1.5 mm to the front (t 31.5). Reason: Raytac's RF layout sheet asks for 3.8 mm without ground
    over the whole board width on every layer (the port and its ground stood in the west 11.1 mm of that band). `ANT_band`
    now spans the width; GND vias round the module's corners (`route_hub.py corner_vias`). `pod` placed and routed
    again: DRC 0, parity 0, band 0 mm2 of copper, 0 foreign pads. Cover: 13 x 7 mm opening in its west wall (mouth
    7.9 mm inside on numpad / left, 4.1 mm on right), no rear opening, no notch in the rail's rear wall. Plug: over the
    rear cell lid (numpad, left), out of the split-side face (right), towards the tower's centre (hub). Not chosen:
    leave it, top-entry receptacle. Not fixed by this: pod-power under the antenna (11.4 mm board to board; measured and signed off the same day, 3d).
  - **Tray and rail are one print** (107.6 x 181.4 x 19 mm; wired tray unchanged, 88.6 x 154.4). Feet at the four
    corners of the larger rectangle; the tilt bars run on under the side leg and are computed from the new rear feet.
    A wired module that goes wireless gets a new tray.
  - **Contacts: Keystone 5201 (coil spring on an 11.2 x 12.0 x 0.51 mm plate, spring 10.5 mm high) and 5223 (button,
    dome 1.4 mm)**, drawings in `build/ds/contacts/`. The three side cells lie end to end with **a 5201 at both ends**
    (3.75 mm each with three 50.5 mm cells, 5.70 mm with three 49.2 mm cells); the rear cell has a 5223 at the west
    wall and a 5201 at the east end (4.5 to 5.8 mm). Plates drop into 0.6 mm slots behind a rib with a 7 mm window.
    **Not in any drawing: the spring's solid height and force** (fit print).
  - **Power board notched at its west-front corner too (4 x 13 mm)**: the rear cell's lane was 3.9 mm short for a
    coil spring (found at this step: the 48 x 22 mm board was placed in session 3 without the contacts drawn).
    West mounting hole moved to (6.8, 19.3) from the board's west end / rear edge, three test pads moved;
    `pod-power` placed and routed again (clean on try 1).
  - **2026-11-21 (review, user, options UI)**: on `left` and `right` the side lid is a LIFT-OFF lid (rebate, 1.0 mm tongue
    under the closed front wall, two in-plane spring arms 22 x 2.2 mm with 0.45 mm barbs under roofed pieces of the
    walls, 7 mm finger notch at the rear), so cells swap with palm rest and tent base fitted; the numpad keeps its
    sliding side lid; thumb notches beside the middle side cell (open on the numpad) and behind `right`'s middle rear
    cell; sliding lids have 0.2 mm play (was 0.1). Fit pieces `fit-rail-lift` (+ `lid-side`), `fit-rail-rear-full`
    (`right`, + `lid-rear`). Nothing printed: the snap force is an estimate (0.6 N an arm).
  - **Lids: two sliding cell lids** (side 179.9 x 16.2 mm, out to the front; rear 47.9 x 24.7 mm, out to the west),
    1.0 mm edge flanges in 0.7 mm grooves of the rail walls, a 0.4 mm ridge under the outer end that drops behind
    the lowered end wall (the snap). The side lid also covers the lead's plug in the rear-east corner.
    **Changed from the option text, by me**: sliding instead of hook-and-latch (a latch pocket does not fit a 2 mm
    wall), no separate lid over the lead corner, no deck plate under the pod (the rail walls end at 16.5 mm there
    and the cover closes it; the lead has to drop from the pod's west edge into the rail at that spot).
  - **Cover over the pod**: the bay cover carried on to the rail's rear face (42.3 x 54.2 mm, same height 27.62),
    a hood west of the pod for the lead's plug, arched over the cell lane so the rear cell tips out, USB-C opening
    9.5 x 3.8 mm for the shell (flush with the rear face), same two M2 x 22 screws.
  - **Power board** on two bosses with inserts and five posts, underside 6.0 mm above the desk side (can top 13.4);
    switch slot 8.0 x 3.4 mm in the rear wall. **Wires** (not modelled): tabs up and bent over; column wires in the
    pocket's bottom corner beside the cells, west along the 2.5 mm strip in front of the board; the column's minus
    wire passes under the board to the pack plug.
  - Clash checks 31 pairs, 0 clashes (wired: 14, 0). Fit pieces: `fit-rail-front`, `fit-rail-rear`, `fit-power`,
    `fit-lid-side`, `fit-lid-rear`.
- **`left` and `right` (M3 session 3, 2026-11-14)**: `pod_case.py` now works in two frames (rear frame = the bay
  frame, side frame along the outer edge), so the rail turns with the rear strip (4.4 / 3.7 degrees). Decided by
  the user (options UI, FreeCAD):
  - **`left` has 4 cells, not 6, and is not widened**: 3 side + 1 rear, as the numpad (`JP1` bridged). Measured:
    with the 48 mm power board in the rear leg the rear lane is 91 mm and two cells need 109 mm, so `left` never
    held 5; single file needs +18 mm for 5 (a count the jumper does not provide) and +68 mm for 6. `left` has 36
    LEDs against 52, so 4 cells there last about as long with LEDs lit as 6 on `right` (estimate). Offered and
    not taken: a doubled side column (6 cells, +16.2 mm), single file at +68 mm.
  - **`right` has 6 cells**: 3 side + 3 in the rear lane east of the power board (a 5201 at both ends, as the
    column), 12.8 mm spare to the side leg.
  - **The rail's split-side end is square to the rear edge** on `left` and `right`: the split edge leans 7 to 8
    degrees and the pod's rear corner would lie 0.35 mm (`left`) / 1.1 mm (`right`) inside that line. The rail
    corners stand 3.7 / 3.3 mm past the split line: **two wireless halves pushed together stay about 7 mm apart**
    (wired trays close fully). Offered and not taken: chamfered pod corners (pod routed again), a thinned wall.
  - Layouts: `left` 173.4 x 198.2 mm, side leg on the outer (west) side, power board against the split-side wall
    under the pod (a = -31.7 .. 16.3 from the bay's centre line), the rear cell west of it with its spring wall in
    the board's notch, the rest of the lane a wire bay. `right` 265.0 x 203.9 mm (**too wide for the CORE One's
    250 mm bed: H2S only**), power board at the split-side wall with 12 mm in front of its pack plug
    (a = -4.8 .. 43.2), cells east of it. On both the corner belongs to the rear lid (126.7 mm on `left`, 223 mm on
    `right`, sliding out over the side leg's rear end); the side lid ends in front of it. Power board bay starts
    at the cell lane (no strip in front of the board; a wire to the pack plug passes under it).
  - Clash checks: `left` 32 pairs, `right` 47, `numpad` 32 (volumes unchanged), 0 clashes. No fit pieces for
    `left` / `right` (the numpad's cover the same features).
  - **Tight, to check on the lead**: on `right` the pod's lead connector faces the split-side wall with 5.8 mm
    from its mouth to the cover's inside (9.6 mm on `left` and the numpad).
- **Pod rear support (M3 session 5, user, 2026-11-14, options UI, FreeCAD)**: a tooth on the rail's rear wall
  under the pod's rear edge (`POD_TOOTH` 6 x 2.5 mm, 2.0 mm of bearing, top 0.1 mm under the pod, 45 degrees
  underneath, standing free inside the cover above the lowered wall). `pod_case.py` puts it as near the service
  port as the port's solder tails, the pack plug and the lead connector on the power board allow: a = -3.5 .. 2.5
  on `left` (8.5 mm from the port's centre line), 1.0 .. 7.0 on `numpad` (13 mm), 8.0 .. 14.0 on `right` (20 mm;
  there it lies under the radio module's end, plain ASA: range is measured at bring-up). Offered and not taken: a
  post beside the power board (only `left` has a free spot, 13 mm behind the screws), no support. Clash pairs
  tray / pod and cover / tray added; 0 clashes on all three.
- **Hub: core section, lid and pod support: §3a "Core section shell"** (carrier and its support gone since 2026-12-17).
- **Cost session D (2026-11-16, user, options UI; the cover shown in FreeCAD): cheaper pod parts. Where the text
  above names the MDBT50Q-1MV2, the USB4085, the Coilcraft inductors, 27 R, 2.2 M / 680 k or 1.65 M / 330 k / 2.55 M,
  this bullet replaces it.**
  - **Radio module MDBT50Q-P1MV2** (printed antenna). Raytac's sheet has one land pattern, one pin table and one
    keep-out drawing (3.8 mm, every layer) for both variants; the module is 2.0 mm high (was 2.05). No footprint or
    placement change; `pcb_pod.py --check`: 12.4 x 3.75 mm free on 4 layers. Raytac's open-space range is lower
    (1 Mbps: "up to 250 m" against "over 300 m"); range is measured at bring-up as before, fallback MDBT50Q-U.
  - **USB-C service port: GCT USB4105-GF-A** (SMD pads, four shell legs in plated slots, 20,000 cycles; user's choice
    over the HRO TYPE-C-31-M-12). Found: every SMD receptacle ends at the board edge, the USB4085 stood 2.51 mm over
    it. **The board keeps its length, so the mouth is 2.51 mm inside the cover's rear face and the cover's opening
    takes the plug's boot: 13 x 7 mm (was 9.5 x 3.8)**, centred 1.73 mm above the pod; the tray's rear wall top is
    notched 0.13 mm under it (a 12.35 x 6.5 mm boot clears tray and cover by 0.25 mm). Rule exception in
    `pod.kicad_dru`: the part's two peg holes are 0.175 mm from its own GND lands. `pod` routed again (same
    placement otherwise). The tooth and `DECK` keep their places (set by the old part's tails).
  - **Inductors: Sunlord MWSA0402S** (moulded, shielded, 4.4 x 4.2 x 1.8 mm; sheet in `build/ds/sunlord/`), footprint
    `L_Sunlord_MWSA0402S` (lands 1.5 x 2.5 mm, 2.2 mm apart). **L1 2R2MT**: 4.0 A at -20 %, 58 mOhm max, against the
    TPS629210's 2.1 A limit. **L2 1R5MT**: 4.4 A at -20 %, 46 mOhm max, against a peak of about 1.2 A (LED rail at
    its cap, 3.6 V pack, TI's equation 8) and the TPS630701's 4.15 A limit. No Sunlord part fits the Coilcraft lands;
    the only one of the XGL3530's size (SWPA3015S, 1.6 A) fails the limit. Cost: the 5 V inductor's resistance is
    three times the Coilcraft's (about 0.8 % of LED runtime); **core loss at light load is not in the sheet, so the
    idle estimate ("months") is to measure**. `pod-power` placed and routed again: L1 at (144.0, 111.6), the pack
    divider moved from the east edge to (130.4, 108.0 / 109.8), the two 22 uF output capacitors 0.6 mm to the
    front, the 100 nF at the TPS2553 0.2 mm east. Outline, holes, connectors, switch unchanged.
  - **Values (JLC's library read 2026-11-16)**: pack divider **1 M / 330 k** (pack volts = pin volts x 4.0303,
    `firmware/pod-pinmap.json`; 10 V gives 2.48 V); cut-off divider **1 M / 200 k, JP1 adds 1.5 M in parallel**
    (exactly 1.0 V on / 0.9 V off per cell for 6 and 4 cells); USB series resistors 33 R (27 R is not basic);
    **back to 27 R on 2026-11-23** (user, options UI: Raytac's reference circuit for this module, spec Ver.L p. 40).
    **27.4 k on MODE/S-CONF stays** (user; the mode table has no basic value for this setting). The dividers draw
    about 11 uA at 7.2 V (were 6). Not basic and left: 1.5 M ("preferred"), the 9 pF crystal, the green LED, the
    10 V Zener, USBLC6-2, 74AHCT1G125, both JST GH parts (genuine; take the cheaper of JLC's listings).
  - Checks: ERC 0, DRC 0, parity 0, 0 open on `pod` and `pod-power`; schematic checks 0 failed; shells `left`,
    `numpad`, `right` (pod variant) 49 / 39 / 67 pairs, 0 clashes; hub core 0 clashes (the radio lid is 0.1 mm
    taller: the USB4105's shell top is 3.31 mm; the deep radio lid is gone since 2026-12-17), tower 0 clashes.
- **Open**: lid snap, groove play, plate slots and
  spring heights on the fit print; slide switch actuator against its slot (C&K drawing); a real plug in the 13 x 7 mm opening (fit print of the cover); on `pod-power` the
  finishing pass closed one +5V_RAW link and the +3V3 line at 0.2 mm (review before the order).
- **+3V3 overvoltage (robustness review 8, M3b session 6, 2026-11-15)**: a shorted TPS629210 high side puts the pack
  on the pod's 3.3 V rail within 3-4 us. A series 4.7 ohm + PTC with a comparator-latched FET behind it was designed
  and simulated (`tools/sim_crowbar.py`, peak 3.7 V) but **not built (user)**: 13 parts do not fit the top of the
  48 x 22 mm board. Accepted risk; design notes in `next.md`.

## 3. Power

- Sources: host USB (priority) or **AA battery modules, up to 5** stacked under the
  hub (user, 2026-11-13; rev 8.1 planned 3). Each is passive: 4 x AA NiMH (alkaline
  tolerated), holder, PTC; charged outside the keyboard. No Li-ion, no charging.
- Power path in the hub, on the connector layer, from rev 8.1's design (one diode
  per pack, USB priority switch, under-voltage cut-off at about 1.0 V per cell, 5 V
  buck-boost, pack voltage read by the controller), drawn at M1 for 5 packs and the
  Pico 2 W. **The packs drain together through one Schottky diode each (user,
  2026-11-15, cost session A)**; the lowest-module-first priority of 2026-11-13 is
  dropped. Details in §3a.
- The hub switches each module's rail, so LEDs draw nothing when off and on battery.
- Firmware caps LED current from what the source offers (USB 500 mA / 1.5 A / 3 A
  from the CC pins; battery: its own cap). Values by measurement (O3).
- Batteries only pay off with Bluetooth (M6). Expect days to weeks per pack on a
  Pico 2 W, to be measured; the swappable core layer is the way out if that is not
  enough.

## 3a. Hub boards (M1, 2026-11-13)

Source of every table here: `tools/sch_hub.py` (generates `hardware/hub-core`,
`hardware/hub-conn`, `hardware/battery`; the script checks the netlists against its
tables and the boards against each other).

- **Two hub boards.** Core layer `hub-core`: Pico 2 W on sockets, buttons, stack
  connector, expansion header (holes only since 2026-12-17, not fitted), the pod's bay header. Connector layer `hub-conn`: three module ports, the
  host USB-C receptacle with its eFuse (TPS25942A), and the
  whole power path (user, 2026-11-13: not a separate power board).
- **Pico USB and BOOTSEL by pogo pins** (user, 2026-11-13): the Pico 2 W has USB
  D+/D- and BOOTSEL only on underside pads (TP3, TP2, TP6); three spring pins on the
  core board reach them. Pin height and positions are set at M2 from the Pico
  drawing. The Pico's VSYS is fed from +5V through a Schottky; its 3V3 output is the
  hub's logic rail.
- **Hub mechanics (M2 session 4, user, 2026-11-13)**, numbers in `mech/hub/hub_geom.py`, section model
  `mech/hub/build_hub.py`, placement `tools/pcb_hub.py`: **tower 114 mm square outside (user, 2026-11-14; was 100)**, grown
  to the rear and the sides so that the front wall and the module ports stay where they were; connector layer board
  108 x 108 mm, core (94 x 77) and battery (94 x 94) boards unchanged for now and all on the same four screw places
  (+-43.5 / +-20 mm), 17.5 mm between core and connector boards, **21.0 mm above every battery board** (user, options UI, 2026-11-24; was 17.5 everywhere). Stack: Samtec ESQ-125 stack-through socket on both boards (both on top, the core's tails
  in the connector layer's socket). Pico on standard sockets; USB and BOOTSEL by three Mill-Max 0929-7 spring pins
  (1.15 mm of 1.40 mm stroke used: check on the real socket stack). Buttons: none since cost session B (2026-11-15; were NKK UB16 / UB15 on
  leads to JST XH plugs on the core board: the three plug footprints stay). Module ports: Shou Han TYPE-C 24P QCHT (was Amphenol 12401548E4-2A, obsolete) on the connector layer's front edge.
  Chain seam (cost session B, 2026-11-15): riser (Samtec DW-08-09-T-D-496, 12.60 mm, since 2026-11-24; before DW-08-15-T-D-358, 9.09 mm) and cap board with a Preci-Dip
  813-S1-016-10-017101 2x8 spring-pin strip on each battery board, bare ENIG pads under the board above (were
  DW-08-17-T-D-254, Mill-Max 827, Mill-Max 1578 discs; see "Chain seam parts" below). Placed and routed (next point).
- **Core section shell, lid and the radio (M3 session 5, 2026-11-14; changed by PCB session 5, 2026-12-17: see
  the last point of this block)**, `mech/hub/build_core.py` (run through `run_core.py`), numbers in
  `hub_geom.py` (block "core section shell"); output `build/mech/hub/core/` (`core-section`, `lid`, `pod-post`
  as STL, `report.txt`; `HUB_OPTIONS`, `lid-radio` and `carrier-sleeve` are gone). Heights below are from the core
  board's top face. The points on the deep lid, the carrier support and the pod's far end describe the design of 2026-11-14
  and are history.
  - **Shell**: ring of wall from 9.5 mm under the core board (screwed seam to the connector section: bosses with
    through holes at the board's four screws, fused to the side walls) to the lid seam at 17.5 mm (the button
    bezels end 0.65 mm under it). The lip (1.2 x 2.0 mm, key at x = -15 between the power and reset buttons)
    stands on a 1.4 mm band of the wall, chamfered underneath (rev 8's lip had nothing under it).
  - **Lid magnets on the rear wall, by me (rev 8: mid-way on the side walls)**: two shelves behind the core board
    (x = -8 and 38, 11 mm deep, on 45 degree wedges) for the user's 20 x 10 x 2 mm magnets. On the side walls the
    shelves would overhang the core board by 3 mm, and the board has to drop straight onto the stack socket; the
    west one would lie 10 mm under the pod's antenna. The lid's front is held by the lip and the key only: to
    judge on the print.
  - **Height with the radio (gone since 2026-12-17: one flat lid for every hub; user, options UI, FreeCAD): a deeper lid, the core section is the same with and
    without the radio.** Measured: the tallest part on the pod is its USB-C shell (28.48 mm), not the module
    (27.33), so the room is 29.5 mm (1 mm of air); without the radio 21.5 mm (lid rim 4 mm for the magnet
    shelf). `lid` 4 + 2 mm, `lid-radio` 12 + 2 mm: **the radio costs 8 mm (tower top at 101.4 instead of 93.4 mm
    with two battery modules), not 9 on the core section.** Offered and not taken: a taller core section (the pod
    lies 0.5 mm from the west wall, so the lip would be missing along 55 mm of it; every hub 8 mm taller), a
    spacer ring (one more seam, four more magnets).
  - **Carrier support (gone since 2026-12-17: wall shelf, nut pocket and `carrier-sleeve` removed; two printed posts instead) (user): a shelf on the west wall and a nut sleeve, no board change.** Standoffs under the
    carrier's two screws are not possible: the west screw (-48.5, 35.5) lies 1.5 mm outside the core board, and
    `hub-core` has no hole under the east one (-28, 35.5; the spot is free of footprints). The shelf (top at
    11.04 mm, to x = -47.3, 0.3 mm outside the board's edge; -47.9 beside the bay header's solder tails) carries
    the carrier's west edge and an M2 nut in a half-open pocket; the loose `carrier-sleeve` (6 x 11.04 mm, nut
    pocket on top) stands on the core board under the east screw. Two M2 x 16 through pod, bay sleeve (the
    modules' `sleeves`) and carrier into the nuts. Order: core board, nut and sleeve, carrier, sleeves, pod.
    Offered and not taken: a tab on the carrier to the core board's west-rear screw on a standoff (`hub-radio`
    placed and routed again; FR4 4 mm from the Pico's antenna).
  - **Pod's far end** (history; the horn stays, now at y -39 .. -31 on the west wall under the pod's west edge): it points to the front, 32 mm past its screws: a horn on the west wall under the pod's west
    edge (y 9.3 .. 21.3, 3 mm of bearing, behind the antenna area), rising 6 mm above the seam inside the lid's wall.
  - Clash checks (shell parts against boards, parts, pod and each other): 0, with and without the radio.
  - **PCB session 5 (2026-12-17, user, options UI; the board in KiCad and the tower in FreeCAD shown first): `hub-radio` is merged into `hub-core`.**
    The pod stands **front left on `hub-core` itself**; the 2x5 expansion header stays as holes, **not fitted**
    (J2, DNP); the pod's 2x6 bay header J3 with its 10 uF C4 is **always fitted**; the pod stands on **two printed
    posts with an M2 insert at both ends**. Not chosen: front right (the pod's USB-C port 8 mm from the wall); over
    the Pico on a socket and a double-length header (second, deeper lid); expansion header fitted or removed; pod
    header only with a pod; a long screw with a loose nut; brass standoffs. Why the pod had to move: plugged
    straight onto `hub-core` it sits 11.04 mm above the board (was 23.68), level with the Pico and below the stack
    socket's top (13.59); at the old place it would hit the stack socket and one screw lay outside the board.
    - **`hub-core`**: 2 layers, outline unchanged (94 x 77 mm), 17 parts (was 15): new J3 BAY and C4 10 uF, two new
      M2 holes H5, H6. **The Pico moved from (3, 6) to (-4.16, 20) in hub coordinates and is turned round: antenna end
      to the east, USB end to the west.** The antennas are 71 mm apart (were about 23). All copper is drawn by script
      (`tools/route_hub.py` `CORE_*`, no autorouter, two runs give the same board), 0 errors, 0 warnings. Bay header
      nets as on `hub-radio`: GP0 = UART0 TX to the pod's MISO pin, GP1 = UART0 RX from its MOSI pin, pin 6 to GND =
      "in the hub", pin 4 open, CS / SCK / INT on SP1 / SP2 / SP3.
    - **Pod in hub coordinates**: bay frame (a, t) to (-34 - a, 7 - t); x -49 .. -19, y -45.2 .. 5.5. Its front end
      stands past the core board's front edge (y -30), so no `hub-core` copper lies under its antenna. Its USB-C port
      faces east over the free front part of the board: the pod can be flashed in the tower with the lid off.
    - **Tower**: one flat lid (4 + 2 mm) for every hub; the deep radio lid, the wall shelf, the M2 nut pocket and
      the loose carrier sleeve are gone. New printed part **`pod-post`** (6.5 x 11.04 mm, print two, an M2 insert in
      each end; M2 x 6 from below through `hub-core` and from above through the pod; no nut). A horn on the west
      wall under the pod's west edge (y -39 .. -31) supports its far end. **Tower top with the radio 100.4 mm with
      two battery modules (was 108.5; the 101.4 above is the figure of 2026-11-14, before the tower grew).** 0 clashes.
    - **Antenna rule kept**: `tools/antenna_clear.py` also checks the pod's antenna in the hub (`hub-core`,
      `hub-conn`, the two bay screws) and both antennas against the lid magnets: 0 too near. Nearest: core screw H1 at
      20.1 mm from the pod's antenna and H4 at 22.1 mm from the Pico's.
    - **Firmware**: `firmware/hub-pinmap.json` says itself that GP0 / GP1 are UART0 with a pod fitted; the rule in
      `firmware/RULES.md` stays (no I2C0 with a pod fitted).
    - **Gone**: `hardware/hub-radio`, its parts of `sch_pod.py`, `pcb_pod.py`, `route_hub.sh`, `gen_kicad.py`,
      `fab.py` and `kicad-check.sh` (the netlist check now covers `hub-core`'s bay header), `mech/case/pod_preview.py`,
      and the 5 bare boards in the order: 10 designs, 6 of them assembled (were 11 and 6). Not recomputed: the cost
      estimate. 4 more M2 inserts per hub with a radio, 4 screws M2 x 6, no M2 x 16 and no nuts there.
  - Bottom seam since M3 session 6: a rabbet in the wall's inner half (next point) in place of the inner key notch. 0 clashes still.
- **Tower under the core: connector section, battery module, base, seam test pair (M3 session 6, 2026-11-14)**,
  `mech/hub/build_tower.py` (imports `build_core.py` for helpers and the core section), numbers in `hub_geom.py`
  (block "sections under the core"); output `build/mech/hub/tower/` (`base`, `battery-module`, `connector-section`,
  `seam-test-lower`, `seam-test-upper` as STL, all printed bottom down, `report.txt`); options with `HUB_OPTIONS=1`
  (document `hub_tower_options`), whole tower in document `hub_tower`. No board changed.
  - **Core screws (user, options UI, FreeCAD): hex standoffs.** hub-conn is screwed down by four M2 x 8 + 6
    male / female standoffs (stud through the board, 4.4 mm into the Ruthex insert of the boss under it); the core
    section's bosses stand on them and four M2 x 14 through the core board end in them. hub-conn stays down when
    the core is pulled off the 2x25 stack connector. Checked on `hub-conn`: 4.15 mm free of copper around H1-H4
    (hex 2.3 mm). Critique given first: one long M2 x 25 with a loose sleeve leaves hub-conn loose with the screws
    out (drawn, `HUB_SCREWS=long`); inserts beside the board have no room (hub-conn 108 mm in 110 mm) without
    notching `hub-conn` or moving `hub-core`'s holes (not drawn). To judge on the print: the seam's height is set
    by standoff and wall together; the standoff's thread depth for M2 x 14.
  - **Screwed seam core / connector, by me**: the lip is the inner 0.9 mm of the wall, 2 mm high, in a rabbet of the
    core section (45 degrees above it, printable); key = a gap in the lip at x = -15 with a rib left in the
    rabbet. The magnet seams' band and lip cannot be used here: they stand 1.4 mm inside the wall and hub-conn
    would not pass.
  - **Connector section** 14.6 mm (5 mm under hub-conn to 8 mm above it): four insert bosses under the board on
    bridges to the side walls, three front openings 13 x 7 mm for the cable plugs' overmould (check on the cable),
    rear opening 13 x 7 mm in the rear wall for the host receptacle, which stands recessed behind it (its mouth is
    0.5 mm past hub-conn's rear edge), like the module ports.
  - **Magnets of the pin seams (user): one shelf mid-way on the east wall, one in the rear-west corner**, same
    shelves, pockets and wedges as the lid's. The lid's rear-wall pair does not hold a pin seam: the 16 spring pins
    push with about 9.4 N (60 g each at mid stroke, Mill-Max standard spring, to check on the 827 drawing) at
    (22, 29), in front of the magnets, and the front lifts (holding / lifting moment 0.8 with 10 N a pair and 2 N
    of weight, all three estimates). Chosen pattern: least ratio 1.8 (about the west edge). A side-wall shelf
    overhangs the 94 mm battery board by 3 mm: the board goes in 3.3 mm to the west, down, then to the middle.
    Offered and not taken: east wall and both rear corners (2.8, six magnets a seam), both side walls as rev 8
    (1.5, board tilted in under one shelf), the same with a notched battery board.
  - **Battery module** 22.6 mm (2026-11-24; was 19.1): the BC4AAPC holder lies with its cells along Y (61.3 mm across the tower, turned on
    the board 2026-11-24; 1.90 mm to the cap board, 3.40 mm to the front edge) and is screwed with two M2 x 6 from the cell bay
    through the board into two bosses with M2 inserts (5 mm, at x -32.65 / +22.35, y -14.9, bridged to the side walls at the
    seam); 0.50 mm between a boss and the holder of the module below, which is why the seam grew by 3.5 mm. Tower with two
    modules 7 mm taller.
    Print: bosses and upper shelves at the bottom, band, lip, key and lower shelves on wedges
    at the top; the lip has gaps for the shelves and the boss bridges of the section above. **Base** 6 mm: 2 mm
    floor, shelves standing on it, four Bumpon recesses 10 mm in from the corners; with no battery module the
    stack connector's tails end 0.95 mm above its floor.
  - **Seam test pair (user): two low rings** (12 and 8 mm) with the real lip, key, pockets and bosses and a bar
    with a 5 mm hole at the pins' place in each: lift by the upper hole, hang weight on the lower one until the
    seam opens; it has to carry more than 1.4 kg (cost session B: 13.6 N of pins; was 1 kg). Offered and not taken: a small coupon, waiting for the boards.
  - Clash checks (28 solids, sections against boards, parts and each other, with two battery modules): 0.
  - **2026-11-21 (user)**: grip = a 0.6 mm 45 degree chamfer on the outside of both walls at every seam (`GRIP`,
    `build_core.py` `tube`), a 1.2 mm V groove; 1.4 mm of wall face left. Battery boards M2 x 6 (was M2 x 5).
  - **Open**: grips beyond the V groove (judge on the test pair whether a module comes off by hand); module-port
    openings are plain rectangles; the test pair's result decides pattern and skin.
- **Hub board layouts (M2 session 5, 2026-11-14)**, `tools/pcb_hub.py` (placement) and `tools/route_hub.py` (routing):
  - **`hub-conn` has 4 copper layers (user, 2026-11-13)**: top = parts and signals, inner 1 = unbroken GND plane (no
    tracks), inner 2 = power trunks and signals, bottom = signals. All SMD parts stay on top. The heavy copper is
    drawn by the script; the autorouter adds only the thin nets and never touches the plane layer.
  - Arrangement: host-port header rear left with a clear strip for its plug; USB switch, battery switch and the SYS
    bulk capacitors around one SYS node behind it; the converter under them at the left edge; the five pack inputs as
    five columns across the middle (west to east packs 3, 2, 1, 4, 5), each entry vias, TVS, Schottky (since cost session A, 2026-11-15; the text that follows describes the stage before it: ideal-diode FET, priority
    FET, VBAT vias; the three ports along the front, each ESD arrays and series resistors behind the receptacle, the
    buffer behind them, the TPS25810 at the receptacle's east side; the +5V 220 uF at the front left.
  - Converter as the TPS552892 datasheet layout: input and output capacitors at the VIN and VOUT strips with PGND
    between them, a GND via row behind the capacitors, inductor on the other side with the boot capacitors on the
    switch strips, VCC capacitor at its pin. **Not as the datasheet: AGND is not a separate island**; pins 2, 5, 17
    and the FSW, FB, COMP and EN parts go to the GND plane by their own vias (to judge at the PCB review).
  - **Chain seam comb**: every pack line has one target pad in the north row and one in the south row, in mirrored
    order, so no two can be joined on one layer between the rows. The north pads cross the pad block on inner 2; on
    the bottom all ten ends then lie in one row and the pairs nest (PACK1 outermost), joined by five 1.2 mm lanes.
    Each lane leaves through two vias and a 1.2 mm trunk on inner 2 to its column (PACK1 straight on the bottom).
  - Supply copper: SYS 2.2 mm on top (USB switch to the input capacitors); VBUS_IN 2.5 mm on the bottom under the
    header; VBAT 3 mm on inner 2 along the columns and up to the battery switch; +5V 3 mm on inner 2 from the output
    capacitors along the front to the three ports (3 mm branch and three vias at each TPS25810) and the 220 uF; port
    VBUS through two vias and an inner-2 bar to the receptacle's two VBUS through-pins. All four hub boards: DRC
    0 errors, 0 unconnected, parity 0 (2026-11-14).
  - **Host port on `hub-conn`**: the GCT USB4085 stands in the rear strip behind the stack connector at x = -20 (hub
    coordinates), soldered by hand, recessed: its mouth is 0.5 mm past the board's rear edge, behind the 13 x 7 mm
    opening in the connector section's rear wall. The eFuse (TPS25942A) and its parts stand west of the receptacle;
    the CC lanes, the ESD array and the TVS parts stand at its pins. Placement `tools/pcb_hub.py`, copper
    `tools/route_hub.py` `host_port`: `VBUS_CONN` is a 2 mm bar on inner 2 under the pin rows to the eFuse's IN pins;
    the eFuse's OUT pins feed `VBUS_IN` through a 3 mm trunk on top and the existing 2.5 mm trunk on the bottom.
    Inner copper 1 oz (below).
  - **Inner copper of `hub-conn`: 1 oz (user, 2026-11-14)**, an order option at JLCPCB (default 0.5 oz; goes into
    D7). On 0.5 oz a 1.2 mm pack trunk would warm by roughly 20 K at 2.2 A (one pack at its 8-10 W) and more at the
    fuse's 5 A; the 3 mm trunks are fine either way.
  - After routing a tidy pass (`route_hub.py --tidy`) removes unused stubs and pushes close via pairs apart, and
    `tools/silk_keys.py` places the references (hidden where a dense spot leaves no room). Left on `hub-conn`: two
    via pairs with holes 0.49 mm apart (our margin is 0.5 mm) and one of port B's two VBUS vias that joins nothing.
  - `hub-core` and `battery` are plain 2-layer boards, routed by the autorouter (battery pack lines 1.5 mm, their
    vias 1.5 / 0.9 mm since the PCB review). **They stay 94 mm for now (user, 2026-11-14: shown at 108 mm in FreeCAD,
    taken back; to decide at M3).**
  - **Power areas (PCB review, 2026-11-14; `route_hub.py` `power_areas`, on a routed board `--power-areas`)**: the
    TPS552892's VIN, VOUT and switch strips are 0.25 mm wide at 0.5 mm pitch and left through 0.25-0.4 mm necks up to
    1.8 mm long (the review's one must-fix). Now each neck is 0.25-0.45 mm long and opens into a copper area on top:
    SYS over the input capacitor bar (about 26 mm2), +5V over the output capacitors and their vias (30 mm2), SW1 and
    SW2 down to the inductor pads (25 mm2 each); a PGND via at each end of the PGND strip. Module ports: VBUS as an
    area on top (switch to vias) and on inner 2 (vias to the receptacle's through-pins; port B's second via now
    carries); extra vias under the TPS25810 exposed pads where the routed board has room (A 2, B 1, C 3; three each
    on the next routing). `port-module` (merged into the key boards, gone since 2026-12-17): +5V area on inner 2 round the receptacle's through-pins.
  - **Placement findings of the PCB review, closed at M2 session 9 (2026-11-14); boards placed and routed again.**
    Distances are pin to capacitor pad, centre to centre, measured on the routed boards.
    `hub-conn`: the 74AHCT125's 100 nF beside its pins 12-14 (2.5 mm; was 45 mm); each port buffer's 100 nF beside
    its pin 14 (1.9 mm; was 27 mm); each port's TVS0500 at the port's VBUS vias beside the receptacle, its VBUS pads
    inside the top VBUS area (1.3 mm from the vias, 5.6 mm from the receptacle's VBUS pins over the inner-2 area;
    was 13-23 mm on a 0.4 mm track). Converter, a quiet corner west of the chip, away from the switch nodes (**user,
    2026-11-14: no separate AGND island; every ground end has its own via to the unbroken plane**): **a 1 uF 0603
    added right at VCC pin 18 (user, 2026-11-14; 1.7 mm, pad edge 1.2 mm, 0.3 mm track)**, because the 22 uF 1210
    cannot come nearer than 2.4 mm without shutting the FB, COMP and AGND pins in; the 22 uF stands below it on the
    same 0.3 mm track, each capacitor's ground end on its own via(s), the AGND pin's via between them. The 470 pF
    on COMP is 3.3 mm from pin 15 (was 15 mm), the track to the 12 k and 15 nF runs on under the 470 pF's body to a
    column below it; the FB divider sits beside the +5V vias (FB about 8 mm, routed along the edge of the +5V area).
    Key boards: §2.
  - **Finishing pass on every routed board (M2 session 9).** `tools/route_hub.py` `finish()` (a small maze router that
    closes what KiCad's DRC lists as open and redraws autorouted tracks DRC reports for clearance) now also runs on
    the 2-layer key boards (`tools/route_keys.py`, after the strip autorouter) and once more after the tidy pass on
    the 4-layer boards (the tidy pass took a via that lands in the middle of a wide trunk for a loose one).
  - **Cap board `hardware/chain-cap`** (26 x 18 mm, 2 layers, no parts but the riser's upper end and the spring-pin
    strip): riser pin n to spring pin n, nets `LINE1`-`LINE16`. Every line passes one row of foreign pins through the
    0.84 mm gap between two pads as a 0.4 mm neck 2.5 mm long (about 3 mOhm), 1.2 mm wide otherwise.
- **Buttons: none (user, options UI, cost session B, 2026-11-15). Powered = on.** Found first: no cheap generic
  button fits (18 mm behind the front wall to the core board; generic 12 / 16 mm latching buttons are 23-36 mm deep
  and have silver contacts with a 3 V / 5 mA minimum load, ONPOW catalogue, against a microamp gate line; short APEM
  latching ones are single-contact and NKK-priced). The user then asked to do without. **Removed features, accepted**:
  switching off with a battery module attached (off on batteries = lift the tower off the module at its magnet seam;
  left attached, a 4 x AA pack is empty after about 2-3 days idle: my estimate from 0.15-0.25 W, Pico 2 W idle current
  not measured; the 4.0 V UVLO still protects the cells), and reset / firmware load from outside the closed tower
  (reset = unplug USB and lift off the battery modules; firmware load = the flashing tool or a key combination
  restarts into the loader, both from memory of TinyGo, to prove at M4; a hung firmware: lid off, hold the Pico's own
  BOOTSEL button while plugging USB in, no battery module attached). **Board unchanged**: `SW1` (JST B3B-XH-A
  footprint) gets a **wire link between pads 1 and 2** (`PWR_SW_A` = UVLO output to `PWR_SW_B` = battery-switch
  gate; open = off), `SW2` (RUN) and `SW3` (BOOTSEL) stay unfitted; stack pins 41 / 42 and the BOOTSEL spring pin
  stay, so a switch or tact switches can be added later. Core section: plain front wall, no cut-outs. Offered and
  not taken: keep the NKK UB16 for power, a gold slide switch with a printed slider (not looked up), a deep generic
  button in a bulged wall; for reset / boot recessed tact switches, E-Switch PV5 (12 mm, gold, about USD 7).
- **Chain seam parts (user, options UI, cost session B, 2026-11-15).** Found first: no stock generic 2x8
  through-hole spring-pin strip with a datasheet exists (LCSC / AliExpress hits are pin headers or 2-pin parts;
  CFE, UPE, Hecon on quote only); catalogue strips are 7.5 mm high at most with 1.4 mm stroke. Chosen:
  **Preci-Dip 813-S1-016-10-017101** (`build/ds/pogo/pd813_s1.pdf`: through-hole, 3.5 A a pin against 1.25 A of
  load, 10 mOhm, 7.5 mm high, body 4.0, stroke 1.4, 0.25 N initial / 0.85 N at half stroke, 50 000 cycles, piston
  1.07 mm, tails 0.8 mm x 3.0, rows 2.54 apart: the cap board's 2x8 header pattern with 1.0 mm holes fits, no copper
  changed; about USD 12 at Mouser, listing only, against EUR 25-43 for the 827). **Riser Samtec DW-08-09-T-D-496** (2026-11-24, for the 21.0 mm battery seam: stacker 0.496" = 12.60 mm, lead -09 = 18.54 mm overall, tail 2.79,
  post 3.15 of which 1.55 above the cap board; before: DW-08-15-T-D-358,
  stacker 0.358" = 9.09 mm, tail 2.79, post 4.1 of which 2.5 above the cap board; part number built from the DW
  catalogue page; checked 2026-11-17: valid by its ordering rules, stacker height a free field, -D rows 2.54 mm apart,
  made to order; enter it at samtec.com at the order). **Targets: bare ENIG pads** 2.1 mm, no paste (`PogoTarget_2x08_P2.54mm`),
  so `hub-conn` and `battery` are ordered in ENIG and hub-conn is assembled on one side only. Checks
  (`mech/hub/build_hub.py`, `build_tower.py`): pins pressed 0.69 mm of 1.4 (0.71 left; the window is +-0.7 mm, was
  +-1.14); the stack connector's tails now end 1.24 mm below the cap board's top face and pass 4.96 mm behind it;
  0 clashes. **Magnets**: 16 pins push with 13.6 N (was 9.4), the chosen two-pair pattern's ratio falls from 1.76
  to 1.22 on estimates; **user: keep two pairs, the seam test pair decides** (it must carry more than 1.4 kg, was
  1 kg; `HUB_MAGNETS=three` gives 1.91). Offered and not taken: W+P 3234 (0.6 N, but reflow only and no price),
  16 single Same Sky CPG-02-TH-B (16 N, 10 000 cycles, no cheaper), the 7.0 mm code pressed 0.19 mm, keeping the 827.
- **Stack connector, frozen: 2x25, 2.54 mm**, pins on the core, socket on the
  connector layer. `SDA`/`SCL` (GP0/GP1), `RUN` and `SP1`-`SP4` are reserved for
  later boards; `SDA`/`SCL` and `SP1`-`SP4` also sit on the core's 2x5 expansion header (holes only, not fitted, since 2026-12-17; with +3V3, +5V, GND) and on the pod's bay header J3 (all but SP4), `RUN`
  does not (it reaches only the stack and the unfitted `SW2` footprint). `GP22` (pin 39) is `HOST_FLT`, the host port's
  eFuse fault line: on the core it joins the Pico to the stack pin, on the connector layer it goes to the eFuse's
  FLT pin with a 10 k pull-up to +3V3.

  | Pin | Net | Pin | Net |
  | --- | --- | --- | --- |
  | 1 | +5V | 2 | +5V |
  | 3 | GND | 4 | GND |
  | 5 | +3V3 | 6 | +3V3 |
  | 7 | USB_DP | 8 | GND |
  | 9 | USB_DN | 10 | GND |
  | 11 | SCK | 12 | GND |
  | 13 | MOSI | 14 | MISO |
  | 15 | CS_A | 16 | CS_B |
  | 17 | CS_C | 18 | GND |
  | 19 | INT_A | 20 | INT_B |
  | 21 | INT_C | 22 | PORT_FLT |
  | 23 | LED_A | 24 | LED_B |
  | 25 | LED_C | 26 | GND |
  | 27 | EN_A | 28 | EN_B |
  | 29 | EN_C | 30 | USB_PRESENT |
  | 31 | DET_A | 32 | DET_B |
  | 33 | DET_C | 34 | GND |
  | 35 | CC1_SENSE | 36 | CC2_SENSE |
  | 37 | VBAT_SENSE | 38 | GND |
  | 39 | GP22 (HOST_FLT) | 40 | RUN |
  | 41 | PWR_SW_A | 42 | PWR_SW_B |
  | 43 | SDA | 44 | SCL |
  | 45 | SP1 | 46 | SP2 |
  | 47 | SP3 | 48 | SP4 |
  | 49 | GND | 50 | GND |

- **Hub pin map (Pico 2 W).** SPI0 on GP16/18/19; everything else is plain GPIO.
  No internal pull-downs are relied on (RP2350-E9): every input has an external
  pull-up or a divider.

  | GPIO | Net |
  | --- | --- |
  | GP0 | SDA |
  | GP1 | SCL |
  | GP2 | EN_A |
  | GP3 | DET_A |
  | GP4 | INT_A |
  | GP5 | CS_A |
  | GP6 | LED_A |
  | GP7 | EN_B |
  | GP8 | DET_B |
  | GP9 | INT_B |
  | GP10 | CS_B |
  | GP11 | LED_B |
  | GP12 | EN_C |
  | GP13 | DET_C |
  | GP14 | INT_C |
  | GP15 | CS_C |
  | GP16 | MISO |
  | GP17 | LED_C |
  | GP18 | SCK |
  | GP19 | MOSI |
  | GP20 | PORT_FLT |
  | GP21 | USB_PRESENT |
  | GP22 | HOST_FLT (stack pin 39) |
  | GP26 | CC1_SENSE |
  | GP27 | CC2_SENSE |
  | GP28 | VBAT_SENSE |

  `EN_x` high powers port x (10 k pull-down: off at reset). `DET_x` low = a sink
  (Rd) is attached and VBUS is on. `PORT_FLT` low = a port is in current limit or
  too hot (wired-OR). `HOST_FLT` (GP22) low = the host port's eFuse reports overvoltage, thermal shutdown or reverse
  current (open drain, 10 k pull-up to +3V3; high with no host; plain current limiting gives no flag). `INT_x` is the module's open-drain interrupt (pull-up on the module; firmware
  enables the Pico's pull-up on it only while `DET_x` is low). `USB_PRESENT` high = host VBUS above about 3.8 V. `CC1/CC2_SENSE` read the
  host's Rp for the current cap (§3). `VBAT_SENSE` is 1/3 of the highest pack (less a BAT54C drop, about
  0.30 V) through a **fixed 3.3 k / 1.65 k** divider on `SENSE_K` (user, 2026-11-21, options UI; was 20 k / 10 k for
  a few hours, before that 200 k / 100 k switched by a CSD25483F4 from `BAT_DIV_EN`). It costs 1 mA from the packs,
  also while the hub is off (a 2.5 Ah pack: about 100 days). On USB with no pack the
  reading is not zero: the empty inputs float up on the Schottkys' reverse leakage (below, "Pack inputs"). `USB_PRESENT` is a 10 k / 15 k divider (stiff
  enough for RP2350-E9; 2.3 V at the pin with VBUS at 3.8 V, 3.3 V at 5.5 V). **Exported for the firmware: `firmware/hub-pinmap.json`**,
  written and checked by `tools/sch_hub.py`.
- **Module port (x3).** 24-pin receptacle wired per the hub column of §1.
  **TPS25810** (user, 2026-11-13, over the 1.5 A TPS25821): advertises 3 A, limit
  3.4 A; a strap changes it to 1.5 A / 1.7 A. Confirmed by the user after the M1
  review; the 5 V rail was raised to match (TPS552892, §3b). **One 74LVC125A per port** (user, 2026-11-13): SCK and MOSI reach the
  cable, and MISO comes back, only while that port's CS is low; the CS line itself
  is driven only while `DET_x` is low. So each cable is driven point to point, a
  dead module cannot hold MISO, and a phone or an unpowered module sees no SPI.
  33 R in series at the buffer outputs, 100 k pull-downs on the cable side. LED
  data: one 74AHCT125 at 5 V for the three ports, 330 R in series, low by default.
  ESD arrays (TPD4E1U06) on the six signals and CC, TVS0500 on the port's VBUS.
  **Arrays in the path (robustness review 4; user, 2026-11-14)**: on `hub-conn` and the module port (`port-module` until
  2026-12-16 / 17, now `left`, `right` and `numpad`) every receptacle pin reaches its array before anything else. The autorouter joins a net's pads in any order, so for the router each
  such net is cut at the array pad (`route_hub.py` `split_at_arrays` / `merge_at_arrays`) and joined again by a
  1 mm track into the pad. `tools/esd_stub.py <board>` measures it (exit 1 over 2 mm of stub).
  **Module side (review 3; user)**: the module receptacle's INT pins (J1 on `port-module` then, J4 on the key boards now) lie 0.15 mm from +5V and MISO 0.16-0.20 mm (the receptacle's own
  pitch), so INT has 1 k in series before the pull-up and the MCP23S17, and MISO's series resistor is 150 R (9 mA
  into the chip's clamp on a bridge, was 40 mA at 33 R). M4 step 2 measures the MISO edge with it; if 4 MHz has
  too little margin the value goes down again (value only, no copper).
- **Battery chain, 2x8 pogo seam** (user, 2026-11-13), reversal-safe (pin k meets
  17-k): 1 PACK1, 2 GND, 3 PACK2, 4 PACK3, 5 GND, 6 PACK4, 7 PACK5, 8 AUX_5V, 9 AUX_5V, 10 PACK5, 11 PACK4, 12 GND, 13 PACK3, 14 PACK2, 15 GND, 16 PACK1. **`AUX_5V` (robustness review 7; user, 2026-11-14)**: reserved for a Qi module; on `hub-conn` it reaches `VBUS_IN` through an unfitted 1206 fuse and an unfitted SOD-123F Schottky (was one unfitted 0R), so on a built board it floats and a bridge to the PACK4 / PACK5 pins beside it (0.44 mm) does nothing. When fitted: the diode keeps the host from charging a pack over such a bridge; it does NOT keep a pack off `VBUS_IN` (the host eFuse blocks reverse current), and the line is a 1.0 mm trunk on the bottom (user, 2026-11-24; about 13 mOhm, good for 2 A; not chosen: 0.8 / 0.5 mm in place, thin): the fuse's and diode's values belong to the Qi session. Each module puts its own pack on `PACK1` upwards and passes
  `PACK1`-`PACK4` from below on as `PACK2`-`PACK5`, so hub input n is the n-th
  module from the hub and input 5 is the lowest. Modules stay passive (holder, PTC).
- **Power path** (rev 8.1 parts and values unless said): per pack input SMF4L9.0CA and a
  **PMEG045T050EPD Schottky** (cost session A, 2026-11-15, see "Pack inputs" below; was LM74610-Q1 + SQ4184EY);
  the packs meet on `VBAT`; CSD25402Q3A battery switch to
  `SYS` (power switch AND TPS3840PL40 UVLO AND no USB; **UVLO hysteresis 270 k** from `PWR_SW_A` back to `UVLO_VDD`,
  below); second CSD25402Q3A from
  `VBUS_IN` with a **TPS3840PL36** detect and the 2.2 M / 22 n delay, **1 k** on its gate;
  4 x 47 uF ceramic + **220 uF polymer** on `SYS`; a **TPS552892** makes +5V for the ports
  and the Pico. Dropped against rev 8.1: the
  TPS70933 (the Pico has its own regulator; `SYS` reaches 6.4 V, above the Pico's
  5.5 V VSYS limit, which is why the Pico runs from +5V).
- **Pack UVLO hysteresis (review, 2026-11-21).** The TPS3840PL40 (push-pull, active low; 4.0 V falling, 1.5 %,
  +175-225 mV rising, `build/ds/tps3840.pdf`) sits on `UVLO_VDD` = `SENSE_K` through 10 k / 1 u; its output `PWR_SW_A`
  high (= its own VDD) turns the battery switch on. **270 k from `PWR_SW_A` to `UVLO_VDD`**: while on, both ends are at
  the same voltage and the resistor carries nothing, so the hub runs down to 4.0 V on `SENSE_K` = **about 4.25 V at the
  pack** (BAT54C 0.24 V at the 0.15 mA of the fixed divider; spread 4.15-4.35 V over the threshold tolerance and 0-50 C).
  While off, the output is low and 10 k / 270 k divide `UVLO_VDD` down (x 0.964), so the 4.2 V rising threshold needs
  4.36 V on `SENSE_K` = **about 4.6 V at the pack** (4.45-4.75 V). The feedback is positive (low output pulls its own
  supply further down), so there is no linear region. A single resistor cannot move the cut-off: 4.0 V at the pack
  would need a 3.8 V part. Simulated (`python3 tools/sim_switchover.py uvlo`, pack 0.5 Ohm): a pack put in starts the
  hub from 4.65 V up (4.60 V stays off), a fresh 5.2 / 6.3 V pack in 20 / 12 ms; run down at 0.6 W the hub stops at
  4.25 V on the terminal and stays off on the rested pack until a fuller one comes. **Open**: the UVLO reads the
  loaded pack terminal, so a 0.5 Ohm pack sags through the threshold under load: at 3 W one extra on / off cycle at the
  edge, at 6 W the battery switch cycles at about 50 Hz from a 4.9 V pack (the sag, 0.8 V, is larger than any
  hysteresis); with 0.2 Ohm (`rpack=0.2`) 3 and 6 W run cleanly down to the cut-off. The switchover cases, now with
  the UVLO in the model (`python3 tools/sim_switchover.py`): no overlap of the two switches and one `USB_OK` edge in
  every case, as before; but at the unplug the UVLO now drops a pack that cannot carry the load at 4.25 V on its
  terminal: 4.4 V pack at 6 W and more (it carries 0.6 W), 5.2 V at 10 W, 6.3 V at 16 W (off after 2-25 ms). So the
  "4.4 V pack takes over about 5.5 W" below assumed a UVLO that never trips (the cut-off threshold was the same before
  this change). The firmware's battery LED cap must keep the pack terminal above about 4.35 V (firmware/RULES.md).
  hub-conn now has 159 parts (was 154: switched divider -6, fixed divider +2, RH +1, test pads +8).
- **Restart delay and the 3.3 k / 1.65 k divider (user, 2026-11-21, options UI): supersedes the figures above.**
  **1 u on the supervisor's CT pin** (C17, `UVLO_CT`; tD = 618937 x C + 50 us = 0.62 s, 0.3-1.0 s over tolerance):
  the output goes high only that long after `UVLO_VDD` is back above the rising threshold. A cut-off under load is
  now a full power-down (`SYS`, +5V and the Pico are gone within milliseconds) and the firmware starts again with
  the LEDs off; the 50 Hz cycling above is gone (`python3 tools/sim_switchover.py uvlo`: 3 switch edges at 0.6, 3
  and 6 W where 6 W had 165). A fresh pack starts the hub about 0.7 s after it is put in, and a pack put in on USB
  is armed 0.6 s later. The divider now draws 1 mA through the BAT54C (0.30 V, was 0.24 V), which moves both
  levels up: **off about 4.3 V at the pack terminal** (4.2-4.4 V), **restart about 4.7 V** (4.65 V stays off, 4.70 V
  starts; 4.5-4.8 V). Cost of that shift: at the unplug a 4.4 V pack no longer takes over even 0.6 W (the inrush
  into `SYS` takes it under 4.3 V; it did carry 0.6 W before); 5.2 V carries 6 W and drops out at 10 W, 6.3 V
  carries 10 W and drops out at 16 W, as before. Not chosen: firmware only; a TPS3840PL36 (off about 3.85 V).
  The firmware side (start low, step up, closed loop on the loaded reading): `firmware/RULES.md`. The pack
  resistance (0.5 Ohm assumed) is still to measure at M4. hub-conn has 160 parts. Board: C17 sits south-east of
  U14; the `UVLO_VDD` track that ran under U14 goes round its south side to a new via (edited in place).
- **Test pads on hub-conn (review, 2026-11-21)**: TP1-TP8, bare 1.5 mm pads on top for `SYS`, `VBAT`, `VBUS_IN`,
  `+5V`, `+3V3`, `CONV_EN`, `PWR_SW_A`, `GND`, outside the host-port board's shadow, reachable with the core layer lifted.
- **5 V converter, TPS552892 (M1 task 5, 2026-11-13)**, 21-pin VQFN 3 x 5 mm, no I2C,
  circuit from its datasheet: 400 kHz (FSW 49.9 k), 4.7 uH (XAL7070-472 class: Isat
  15 A against the 13 A peak limit; the loop needs more than 3 uH at 400 kHz), FB
  **150 k / 47 k = 5.03 V** (JLC basic values, cost session A; was 100 k / 31.6 k), MODE low = PFM at light load, DITH/SYNC to GND, EXTVCC and
  CDC open (internal VCC regulator, no cable compensation), ISP = ISN = VOUT (no
  output current limit; each port has its own), PG and CC unused, boot capacitors
  2 x 100 n, VCC 22 uF + 1 uF 0603 at the pin (M2 session 9), COMP **15 k** (user, options UI, 2026-11-24; was 12 k) + **22 n** (basic value, cost session A; was 15 n) with 470 p in parallel. Simulated
  (`tools/sim_conv.py`, averaged ngspice model from the datasheet's equations; TI's only model is encrypted PSpice): crossover
  3.5 kHz (3.04 V in, 3.5 A) to 7.1 kHz (buck), phase margin 70-74 deg, gain margin 11.1 dB at 3.04 V in / 3.5 A (12.8 dB at
  3.6 V), right-half-plane zero 17.8 kHz at 3.04 V in, 24.9 kHz at 3.6 V; one tolerance at a time not under 64.7 deg / 9.2 dB
  (amplifier gain +25 %, assumed: the datasheet gives no limits); a 3 A load dump overshoots to 5.36 V at 3.6 V in, 5.43 V at
  3.04 V (overvoltage detector from 5.55 V): LED current changes ramp in firmware, load dump measured at bring-up, output
  3 x 22 uF + 100 n + **220 uF polymer** (the TPS25810 asks for 120 uF or more; the
  converter allows 10-1000 uF). **EN/UVLO 100 k / 27 k + 27 k** (basic values, cost session A; was 54.9 k): on above about 3.54 V, off
  below about 3.04 V, so a sagging pack switches the converter off cleanly instead of
  running it under its 3.0 V minimum. **Overvoltage detector (robustness review 1; user, 2026-11-14)**: with the FB
  divider broken (100 k open or 31.6 k bridged) the converter would run +5V up to its own limit of 22.5-24.5 V, with
  no current limit (ISP = ISN = VOUT), into parts rated 7 V (TPS25810) and 5.5 V (Pico VSYS). A **TPS3700** (window
  comparator, 0.4 V reference, open drain, supplied from `SYS`; datasheet `build/ds/tps3700.pdf`) senses +5V through
  **200 k / 15 k** (basic values, cost session A; was 133 k / 10 k, 5.72 V) and pulls `CONV_EN` low above 5.73 V (about 5.56-5.90 V with tolerances) after about 30 us. The rail does
  not latch off: it saw-tooths between about 5.5 V and, at worst, about 6.7 V (27 V/ms from 8 A into 300 uF, plus
  the inductor's energy), and the keyboard restarts over and over, which is the sign of the fault. INA+ to GND,
  OUTA unused. Not covered: the detector's own divider open (protection lost, no harm). Start-up: VCC comes from VIN, then from the 5 V
  output while VIN is below it. Layout notes for M2 are on the sheet (AGND and PGND
  join at the VCC capacitor).
- **USB / battery switchover, simulated** (`python3 tools/sim_switchover.py`, new at
  M1 task 5; the rev 8.1 values did not survive the higher load):
  - *Both switches were on together for about 20 us at every unplug* (10 k gate
    resistor); with a full alkaline pack that lifted `VBUS_IN`, the detector saw
    "USB" again and the two switches chattered. Fix: **1 k** on the USB switch gate
    (5 mA, on USB only): no overlap in any case.
  - *A 4.3 V detect threshold reads a loaded host as absent.* USB allows 4.0 V at the
    connector at 3 A; with a pack fitted the hub then flipped between the sources at
    several hundred Hz. Fix: **TPS3840PL36** (falls at 3.6 V, rises at 3.8 V). The
    price: after an unplug `SYS` sags to 3.6 V before the pack takes over, which the
    converter does not notice (lowest `SYS` 3.3-3.6 V up to 10 W with the extra
    **220 uF on `SYS`**).
  - Unplug onto a pack, **with the Schottky inputs (cost session A, 2026-11-15; `python3 tools/sim_switchover.py
    input=pmeg045t050`)**: no wake-up time any more, the pack is behind 0.3-0.45 V at once and for good. A nearly
    empty pack (4.4 V, 0.5 Ohm) takes over about 5.5 W (`SYS` settles at 2.96 V at 6 W: the edge; 10 W restarts
    the hub); a 5.2 V pack takes 10 W (`SYS` 3.14 V), a 6.3 V pack 16 W. Before, with the LM74610 asleep: 3 W on
    the 4.4 V pack at the unplug, about 8 W once awake. So O12 is smaller at the unplug and the steady limit of
    a weak pack is lower; several packs share and raise both.
  - Plug-in: the load runs through the USB switch's body diode for about 7 ms
    (lowest `SYS` 3.9 V at 10 W), then the switch closes. With a pack above 5 V the
    eFuse blocks the current back into the host.
  - A host and cable outside the USB limits (4.75 V behind 0.35 Ohm, 12 W): the
    sources still flip, or the hub restarts without a pack. The firmware lowers the
    LED cap when `USB_PRESENT` drops under load (§4). Not modelled: the eFuse
    limit (it retries about 128 ms after a thermal shutdown), the converter's soft start.
- **Pack inputs: one Schottky per pack, the packs drain together (user, options UI, 2026-11-15, cost session A).**
  Each of the five inputs is the SMF4L9.0CA and a **Nexperia PMEG045T050EPD** (trench Schottky, CFP15 / SOT1289,
  stock KiCad symbol and footprint, datasheet `build/ds/pmeg045t050epdz.pdf`) straight onto `VBAT`. The fullest pack
  carries the load and the others join as the voltages meet; a pack put in reversed is blocked (13 V against 45 V).
  **Dropped: the lowest-module-first priority of 2026-11-13** (4 CSD25402Q3A, 4 TPS3840PL43 with 100 k / 910 k,
  6 DMN63D8LDW, 8 BAT54 / BAT54C, the 22 k bleeders) and the LM74610-Q1 + SQ4184EY stages: 59 parts fewer on the board (213 -> 154). The price
  the user accepted: all packs run empty at about the same time, so there is no full reserve module to rotate.
  - Diode, 25 C: 0.29 V at 0.1 A (table), 0.365 V at 1 A (table), about 0.41 V at 2.5 A, 0.465 V typ / 0.525 V max
    at 5 A (table). Heat: about 1.0 W at 2.5 A (the most one pack sustains), 2.1 W at 4.5 A (abuse; fuse hold
    4.2 A at 40 C). 3 K/W to the cathode tab, 70 K/W on 1 cm2 of single-sided copper (datasheet); on the board
    each tab sits on about 0.9 cm2 of `VBAT` copper on top and the same on inner 2, joined by eight vias (estimate
    50-60 K/W: about 55 K above the case air at 2.5 A; not measured). Tj max 175 C.
  - Reverse leakage: 7 uA typ / 24 uA max at 10 V and 25 C (table), about 0.25 mA at 75 C and 1 mA at 100 C (read
    from the graph, +/- a factor 2). **It does matter on USB with no pack** (review, 2026-11-21): `VBAT` then sits one
    body diode under `SYS` (about 4.4 V) and every empty input leaks up to its `PACKn`, which the BAT54C pass on to
    `SENSE_K`. Before, only the supervisor (microamps) loaded it, so `SENSE_K` sat near 4 V. The fixed 4.95 k divider (3.3 k / 1.65 k, user, 2026-11-21; 30 k
    before) holds it down (`python3 tools/sim_switchover.py leak`, five empty inputs, leakage x2 per 10 C): 0.13 V
    typ. / 0.44 V max at 25 C, 0.36 / 1.2 V at 40 C, 1.3 / 3.3 V at 60 C, 2.3 / 4.0 V at 70 C, 3.9 / 4.2 V at 85 C
    (30 k: 0.7 / 2.0 V at 25 C, 3.9 / 4.2 V at 60 C). So an empty input reads low up to about 60 C typ. (40 C in
    the worst case); hotter, the reading on USB still approaches a weak pack's (firmware: on USB a pack counts only
    above 4.4 V on `SENSE_K`, `firmware/RULES.md`). The UVLO is not fooled: its restart needs about 4.4 V on `SENSE_K`, above the 4.3 V the leakage reaches at
    85 C, and on USB the battery switch is held off anyway. Otherwise a
    fuller pack pushes at most that current into an emptier one.
  - Price against the ideal diodes (simulated and calculated): battery life about 6 % shorter at idle, 9-10 % at
    2.5 A; a nearly empty pack alone gives about 5.5 W in place of 8 W (see the switchover results above).
  - Rejected: V10PM45 (TO-277A; 0.04 mA at 75 C but 0.38 V already at idle, not listed at JLC), SS54 in SMA (JLC
    basic; 1.2 W in an SMA body, 0.6 mA at 75 C), keeping the LM74610.
  - `tools/sim_priority.py` is kept as the record of the dropped priority stage (it now also takes
    `--input=pmeg045t050 --leak=A --bleed=OHMS --empty`: with Schottkys the stage worked, hand-over clean, but
    needed 4.7 k bleeders); it no longer mirrors the board.
- **Other basic-part moves on hub-conn (cost session A)**: the five 4.7 M are gone with the priority stage but the
  one on `PWR_SW_B` is now 0603 (JLC "preferred" in that size); the single BAT54 are BAT54C with one anode unused
  (Nexperia BAT54C,215, "preferred", same pads). Unchanged: 49.9 k and 2.2 M ("preferred" in 0805), the 1210
  capacitors (no basic 1210 exists), SMF4L9.0CA (the only basic TVS stands off 6.5 V against a 6.4 V fresh pack).
  Not checked: that "preferred" parts carry no extended-part fee (from memory). TPS3840PL36 is not listed at JLC.

## 3b. Sizing (M1 task 3, 2026-11-13)

From the datasheets in `build/ds/` (tables with sources were gathered by look-up
agents and spot-checked). "Graph" = read from a datasheet plot.

- **Loads at 5 V.** SK6812MINI-E: 12 mA per colour, so 36 mA per LED at full white
  and 1 mA dark: `left` 1.30 A, `right` 1.87 A, `numpad` 0.79 A, all 110 LEDs 3.96 A;
  0.11 A with the rails on and the LEDs dark. Expander 1 mA, the key board's 3.3 V regulator
  0.06 mA (on the port board until 2026-12-16 / 17). Pico 2 W: not in its datasheet, 0.1 A allowed, to measure at M4.
- **Module cable and port.** Receptacle: 4 VBUS and 4 GND contacts at 1.25 A, other
  contacts 0.25 A; a 3 A cable drops at most 0.25 V on VBUS and 0.25 V on GND (Type-C
  figures from memory, not from a file). TPS25810: limit 3.16 / 3.40 / 3.64 A at the
  3 A setting, 37 mOhm max. At `right`'s 1.87 A the module still sees about 4.5 V;
  LEDs work down to 3.7 V and the AP2112K (0.4 V dropout at 0.6 A) needs 3.7 V.
  Ground shift up to 0.16 V, harmless for 3.3 V SPI.
- **LED rail switch (key boards).** TPS22918: 2 A at 70 C, 59 mOhm max; firmware
  caps `right` at 1.8 A (the switch of `right` stands by the bay since 2026-12-16).
- **Ports stay at 3 A and the hub rail is raised to 3 A or more (user, 2026-11-13).**
  The TPS630701 was a 2 A part, so three 3.4 A ports could pull the rail down (the M1
  review's one must-fix finding). **Drawn at M1 task 5: TPS552892** (§3a): average
  inductor current limit 7 / 8 / 9 A, so about 4.4 A at 5 V from 3.6 V in and about
  6 A from 5 V in (calculated at 88 %, before heat: about 1.3 W in the chip at 3.5 A
  from 3.6 V, 43 K/W); peak inductor current 5.8 A at 3.5 A out. Efficiency at 5 V
  out and 5 V in (graph, PFM): about 80 % at 10 mA, 88 % at 50 mA, 91 % at 100 mA,
  96 % at 1-3 A; quiescent 0.76 mA (0.86 max) against the TPS630701's 0.05 mA, so idle
  battery life drops by roughly 15 % (accepted, to measure at M4).
- **What the sources can give.** USB: at most 3 A from the host, about 2.7 A at the
  rail for all ports together. **One AA pack: about 8-10 W, not 3 A at 5 V**: a pack
  with its path is about 0.3-0.5 Ohm, so it cannot deliver more than V^2 / 4R (9.7 W
  at 4.4 V and 0.5 Ohm, about 17 W at 5.2 V and 0.4 Ohm, and only with `SYS` near
  2.6 V); the earlier "3.8 A from one pack" was wrong. Several packs share
  from the start through their Schottkys (cost session A, 2026-11-15; with the priority stage they shared only
  once the active pack had sagged by 0.7 V). So the battery LED cap is a firmware value that follows the
  measured pack voltage: about 8 W of input per pack as the starting point, about 5.5 W below 4.6 V since the Schottky inputs (O3); **withdrawn 2026-11-21**: the cap is a closed loop on the loaded pack reading (§3a, restart delay; `firmware/RULES.md`).
- **Host port (`hardware/hub-conn`, §3a).** TI **TPS25942ARVCR** eFuse (2.7-18 V, lockout 2.3 V, abs. max 20 V,
  22 V for 10 ms; 42 mOhm typ, 58 mOhm max at 85 C). **Overvoltage** switches it off at about 5.71 V (62 k / 13 k,
  1 %: 5.50-5.92 V worst case) and on again below about 5.3 V (a legal 5.5 V host stays on). **Current limit** 89 / 25 k = 3.56 A typ (about 3.25-3.85 A), the 25 k as 12 k + 13 k in
  series. It blocks reverse current, so `VBUS_IN` never feeds back into the host. After a thermal shutdown it retries
  after about 128 ms; plain current limiting gives no flag. `FLT` (open drain: low = overvoltage, thermal shutdown or
  reverse current; high with no host) goes to Pico GP22 over stack pin 39, 10 k pull-up to +3V3. `IMON` has a 5.1 k
  to GND (probe at the resistor): 0.27 V/A. Input 1 uF 50 V + 100 nF on `VBUS_CONN` (about 11 V peak at the 5.7 A fast
  trip with 1 uH of cable), 1 uF on `VBUS_IN`, SMF6.0A on `VBUS_IN`. The receptacle is a GCT USB4085, recessed behind
  a 13 x 7 mm opening in the connector section's rear wall, soldered by hand; no host cable inside the hub.
- **Battery path.** Pack fuse **MF-LSMF500/16X (user, 2026-11-13)**: holds 5.0 A at
  23 C, 4.2 A at 40 C, 3.3 A at 60 C, trips at 10 A, 25 mOhm max, 2920 size (was
  MF-MSMF125, 1.25 A, which capped the battery at about 0.8 A at 5 V). Note: it needs
  10 A to trip, which NiMH cells deliver into a short and alkalines may not. Chain
  seam: pack lines doubled, Preci-Dip 813 spring pins 3.5 A each, 10 mOhm (cost session B; were Mill-Max, 4.8 A derated); headers 4.6 A or more per pin. Battery switch CSD25402Q3A: 8.9 mOhm max at
  -4.5 V, 15.9 at -2.5 V; about 0.3 W at 4.5 A, package limit 35 A. Pack diode PMEG045T050EPD: about 1.0 W at 2.5 A, 2.1 W at 4.5 A (§3a, cost session A).
- **Core layer.** +5 V over two stack pins feeds only the Pico (MBR120: 0.28 V at
  0.1 A, VSYS about 4.7 V). The connector layer takes a few mA from the Pico's 3V3
  (limit 300 mA).
- **Firmware budget (O3), until measured:** LED current is capped from what the
  source offers: host 0.5 / 1.5 / 3 A (CC) less the Pico and conversion loss; on
  battery the cap follows the pack voltage (about 8 W in per pack; the fuse's 4.2 A
  is the hardware ceiling).

## 3c. Cost review (2026-11-15)

Three priced reviews (key modules, hub tower, pods; prices from JLCPCB's parts API, ti.com and samtec.com fetched that
day, the rest from search results or memory; fabrication prices are estimates until a real quote). **Finding: on a
one-off the board house's fixed fees weigh as much as the parts** (hub: about EUR 165 of parts, about EUR 190 of
fees; USD 3.07 per extended part type and order, about USD 10 per assembled design, X-ray per leadless part).
Estimate for a wired keyboard with one battery module, without switches, keycaps, cells, shipping and VAT:
**about EUR 880 before, about EUR 600 after** (+/- 25 %); a pod set about EUR 52 before, about 32 after.
Port merge (2026-12-16 / 17): these figures are not recomputed. What follows from the numbers above: one assembled
design fewer (`port-module`, about USD 10), the same extended part types (receptacle, AP2112K, TPD4E1U06, TVS0500 stay
in the order on the key boards), 2 more placed parts per key board (D2 and a third 1 u); the 4-layer port board's
fabrication (5 boards) is gone and the key boards are 2-layer as before (not priced here).

**Decided by the user (2026-11-15, "all of them" plus the options UI). Applied in `tools/fab.py`:**
- `hub-core`, `battery`, `chain-cap` are ordered **bare** and soldered by hand (`BARE`; `hub-radio` and `dial` were too, until 2026-12-17).
- **MCP23S17 and TPS22918 on the key boards are fitted by hand** (`HAND`: left out of the placement file and BOM;
  bought in Europe; spare assembled boards carry none). JLC had 6 MCP23S17 in stock against 8 needed.
- **Pod debug header J4 unfitted** (`HAND`), footprint kept; soldered on, or pogo pins held on, for a first flash or
  a recovery. Replaces the "fitted" decision of M3b session 3.
- Assembly of 2, not 5, wherever the board house allows.

**Decided, not applied yet (own sessions, prompts in `plans/prompt-cost-sessions.md`):**
- **Pack inputs: plain Schottky diodes in place of LM74610-Q1 + SQ4184EY. Applied 2026-11-15 (cost session A,
  §3a "Pack inputs")**, and the user went further: the lowest-first priority stage is dropped too.
- **Chain seam: applied 2026-11-15 (cost session B, §3a "Chain seam parts"): Preci-Dip 813 strip, a longer riser, bare ENIG pads.** Decision as taken: generic 2x8 spring-pin strip in place of the Mill-Max 827 (user: "generic strip, maybe double it,
  if current/temps are a concern"). Pack lines are already doubled; one AA pack delivers 8-10 W (section 3b), about
  2.5 A at 4.0 V, so **1.25 A per pin**: a generic pin rated 2 A or more needs no further doubling on the frozen
  2x8, a 1 A pin does (then the seam grows to 26 pins or more on battery, chain-cap, hub-conn and the shells). Pick
  the part by its datasheet rating; stroke and height change the cap board and the compression check.
- **Chain targets: bare ENIG pads** in place of the Mill-Max 1578 discs (hub-conn, battery); compression check again.
- **Hub buttons: applied 2026-11-15 (cost session B, §3a "Buttons"): no buttons at all.** Decision as taken: generic 16 mm latching button and plain momentary buttons in place of the NKK UB16 / UB15; leads
  and JST XH plugs stay, shell cut-outs change.
- **hub-conn: odd resistor values and small parts moved to JLC basic parts. Applied 2026-11-15 (cost session A, §3a).**
- **Plates: applied 2026-11-15 (cost session C, §2 "Printed plates first").** Decision as taken: printed ASA first; the FR4 plate designs stay in the repo and are ordered only if the printed ones
  flex or warp (replaces "FR4" of 2026-11-14 as the first build; saves the plate fabrication and JLC's
  keyboard-design surcharge of USD 16.41 + 49.25 per m2 and design).
- **Matrix diodes BAT43W -> B5819W: applied 2026-11-15 (cost session C, §2), with two firmware rules.** Decision as taken: (JLC basic, same SOD-123) after a datasheet check of capacitance, forward
  voltage at 0.3 mA and reverse leakage against the 10 k pull-ups.
- **Pods: applied 2026-11-16 (cost session D, §2b "Cost session D"): P1MV2, Sunlord MWSA0402S, GCT USB4105, basic values.** Decision as taken: MDBT50Q-1MV2 -> **MDBT50Q-P1MV2** (PCB antenna; keep-out to check), Coilcraft inductors -> Sunlord
  (saturation current to check), basic resistor values (ADC constant in firmware), genuine JST GH under the cheaper
  listing, SMD USB-C receptacle in place of the USB4085.
- Buying: passive USB 3.2 full-featured cables of 0.5-1 m (not USB4 / Thunderbolt: over 0.8 m those are active and
  will not work as wiring), SBU buzzed out on each; one tent / tilt / palm variant printed per half at first; ask
  Samtec for samples of the ESQ and DW parts.
- The SQ4184EY -> cheaper FET idea is void (the FETs go with the LM74610).

**Supply problems seen** (to solve at the order): Kailh CPG151101S11 out of stock and flagged discontinued at JLC (a
clone C49352235 is in stock: **checked and chosen 2026-11-15, §2**); Amphenol 12401548E4-2A, both MDBT50Q variants
and XGL3530-222 out of stock at JLC. **User lookups owed**: a JLC instant quote for `right`, a plate and `hub-conn`
(is the keyboard surcharge charged on key boards too: about EUR 60 more). (Button prices: void, there are none.)

## 3d. Screw seats and antenna distance (user, 2026-11-23, options UI)
Rules for every board, present and future; both are steps of `tools/all.sh`.
- **Screw seats**: a circle of **7.0 mm diameter round every mounting hole** (largest seat on any board, the hub
  shells' 6.5 mm boss, + 0.25 mm) stays free of **tracks, vias, pads and parts (courtyards) on both outer layers**.
  **GND pour may stay** inside it (user: a scratch there only reaches ground). Inner layers are not held to it.
  Not chosen: 5.2 mm (metal parts only: head 3.8, nut 4.7, hex standoff 4.6 across corners), 4.3 mm (head only),
  pour pulled back. How it is kept: `Board.mech()` in `tools/pcb_keys.py` adds a rule area `SCREW` (no tracks, no
  vias, F.Cu + B.Cu; KiCad's DRC and the autorouter obey it) round every hole it places (`SCREW_KEEP`), the hub
  placer blocks the same square for parts, and `tools/screw_clear.py <board> ...` measures all four kinds on the
  finished board. A hole placed by hand (dial) has no rule area: the check alone covers it.
- **Antenna distance**: besides the maker's own keep-out (Raytac: 3.8 mm without copper over the whole board width
  on every layer; the Pico's antenna end free), **no switching converter, inductor, crystal / clock part or steel
  hardware within 20 mm of an antenna, measured in 3D across the boards of one shell**, unless it is listed in
  `EXCEPTIONS` of `tools/antenna_clear.py` with its reason; only the user signs an exception off. Not chosen:
  maker's keep-out only, 30 mm. Signed: the pod's Y1 (the crystal belongs at the module's pins 17 / 18);
  **pod-power's U1, U2, L1, L2 and its screws H1, H2 in the three pod shells (user, 2026-11-23)**: 11.7 mm at worst
  (left: L1), the antenna stands over another third of the board in each shell and height alone is 11-12 mm, so no
  place on the one board passes everywhere; range is measured at bring-up, fallback MDBT50Q-U. Not chosen: converters
  on the underside, both converter layouts drawn anew in the front strip (15-16 mm at best), the board out from under
  the pod. The check covers the pod shells (pod-power and the AA cells) from `build/case/<module>-pod/report.txt`.
  **Numpad's cells (user, 2026-11-23, options UI: move both, no exception)**: the side column's rearmost cell was 19.8 mm
  and the rear cell 17.4 mm from the antenna. The rear cell lay against the west end wall, so the rear leg's west end
  stands **3.0 mm out past the tray** on the numpad (`RAIL_OUT`; module 110.6 mm wide at the rear leg, shoulder 3 mm in
  front of the tray's rear face, rear lid 50.9 mm; the spring wall no longer sits in the board's notch: 3.55 mm from
  it), and the side column stands **0.3 mm nearer the front** (`COL_FWD`: its front wall is 1.7 mm on the numpad, the
  outline does not change there). Now 20.1 / 20.2 mm. Not chosen: exceptions for both (my recommendation), column only,
  another layout for the fourth cell.
- **Hub converter (user)**: the TPS552892 and its inductor on hub-conn are to **move away from under the Pico's
  antenna** (not chosen: rule only and measure at M4; turn the Pico). Measured to the parts' tops the inductor
  (7 mm high) is 14.6 mm from the antenna and the converter 20.6 mm; the inductor needs 13.7 mm or more in plan
  from the antenna area (x 64.5 .. 71.0, y 85.1 .. 102.9 in the hub board frame). **Withdrawn (user, 2026-11-23, hub
  session, options UI): the converter stays.** Those numbers were wrong: `tools/antenna_clear.py` took the standoff's
  8 mm (hub-conn to the core seam) for the board spacing, which is 17.5 mm. The Pico's antenna is 31.1 mm above
  hub-conn: inductor 24.1 mm, converter 30.1 mm, both pass where they are (check corrected). Not chosen: move anyway.
- **Later the same day (user, options UI), not done yet**: the dial's two holes move until the 7.0 mm circle is
  free (not chosen: exception at 4.3 mm for the button head, larger board); **the Pico moves about
  9 mm east on hub-core** so the steel screws and standoffs of the west corners are 20 mm from its antenna (not
  chosen: nylon hardware there, signed exception). **Done in the hub session (2026-11-23): the Pico is 13 mm east,
  `PICO_XY` (3, 6)** (moved again 2026-12-17, see §3a "PCB session 5") (user, options UI: 9 mm was my estimate and leaves the west-rear screw at 17.8 mm; 11.6 mm is the
  least, 13 gives 21 mm; not chosen: 12 mm, Pico stays with the west screws at y -23 / +34.2, Pico stays with a signed
  exception; a u.FL antenna was asked about: the Pico 2 W has no socket for one). No exception to the screw rule exists on any board (pod-power: H2 moved 1.75 mm west instead, test pads 1.0 mm, 2026-11-23).
- **Small boards done (screw-seat session, 2026-11-23; user, options UI)**. **Dial** (board and both holes gone since 2026-12-17: the history below stays as it was): the decided "move both holes
  about 1.4 mm" could not be done: the front hole would have broken the board's front edge (2.3 mm away; my estimate,
  made without looking at the edge) and the rear hole would have had 0.5 mm of FR4 to the west edge. Chosen instead:
  **the board is 1.4 mm longer at the front (20 x 35.4 mm), H901 1.35 mm forward** (KiCad (110, 100.95); `DIAL_HOLES`
  front (0, 11.75); not chosen: a signed exception at 2.21 mm, 0.5 mm forward with a notched encoder courtyard and
  0.7 mm of web); **H902 stays and J901 moves 1.5 mm east** (x 112.0; not chosen: hole 0.7 west + J901 0.8 east, hole
  1.4 west alone). Both holes are the plain `MountingHole_2.2mm_M2` now (socket head). D901 turned by 180 degrees and
  /ENC_B crosses under on B.Cu through two vias (mine, to route J901's new place without a track in H902's seat).
  The front screw is not under the hood (the hood starts behind the encoder): its head stands open in front of the
  knob, top 3.6 mm above the plate, 1.2 mm in plan behind PgUp's cap, whose skirt starts 6.5 mm up; a knob wider than
  19.7 mm stands over it and needs 2.0 mm under its skirt (the encoder body is 6.5 mm high).
  **hub-radio H1** (board gone since 2026-12-17; the Pico has moved on hub-core since, `PICO_XY` (-4.16, 20) and turned round): the hole is the pod's east bay screw and the part in its seat was J1, the socket on hub-core's
  expansion header (courtyard 2.72 mm, body 3.39 mm): **pod and carrier stand 1.0 mm further to the front in the hub**
  (`CAR_Y` 54.5, carrier outline y 31.5 .. 51.5 in `tools/pcb_pod.py` and `mech/hub/hub_geom.py`; J1 courtyard now
  3.54 mm; not chosen: a signed exception, the expansion header moved on hub-core). **port-module H1**: placed and
  routed again with the `SCREW` areas, nothing moved (the board is gone since 2026-12-17).
- **Left done (2026-11-23; user, options UI)**: H5 / H7 had only the +5V_LED feed lane (copper 3.00 mm) and, at
  H7, the riser of the rail's 10 uF (2.81 mm) in their seats. **No hole moves: the lane runs 0.7 mm further back over
  its whole length** (strip t 23.2, copper 1.3 mm from the rear board edge; not chosen: bumps at the two holes, holes
  0.6 mm forward) **and the riser steps 0.85 mm away from H7** (not chosen: H7 1.0 mm west, signed exception). Both
  in `tools/route_keys.py`'s fixed pattern.
- **Right and numpad done (2026-11-23; user, options UI): no board is open.** Their seats held tracks and vias only.
  **Right**: the +5V_LED lane passed the strip hole H8 (1.60 mm) and the bay screws H5 / H6 (2.60 mm; they sit at
  t 20.0 and are frozen with the bay): **the leg from the bus to the 100 uF runs at t 14.0 straight into the
  capacitor's pad** (`FEED_BULK`; the leg to the switch stays at 16.9; not chosen: a rear lane at t 24.1, 0.4 mm from
  the board edge; 23.2 as on left is 2.70 mm from the bay screws). **Numpad: H5 is 2.0 mm further back** (t 21.0,
  4.0 mm from the rear edge; plate hole, boss and spacer with it; not chosen: R2 1 mm forward and a lane at t 14.7,
  the spare header moved east for a rear lane, which its pin row blocks as placed). All other items in the seats were
  autorouter tracks, gone with the new routing.
- **One screwdriver (user, 2026-11-23, options UI)**: **every screw is an M2 socket head cap screw (ISO 4762,
  1.5 mm hex key)**, the dial's two included (until 2026-12-17; the dial's screws are gone with its board). Not chosen: Torx T6, Phillips PH0 pan head. No
  other thread size or head type may enter the design. **The hub's four male / female hex standoffs (4 mm across
  flats) are to be replaced** by a joint in which only screws are turned (not chosen: a printed 4 mm socket in the
  kit, finger-tight and written down); this reopens "Core screws" in 3a: the earlier study found no room for
  inserts beside hub-conn (108 mm in 110 mm) without notching the board or moving hub-core's holes, so it is to be
  drawn again in FreeCAD and put to the user, together with the hub rework above. Not turned by a driver and kept:
  heat-set inserts (set once; the dial's nuts held by `dial-frame` are gone since 2026-12-17).
- **Hub joint without standoffs (user, 2026-11-23, options UI, drawn in FreeCAD: `mech/hub/joint_options.py`): posts
  through notches.** The connector section's four insert posts rise through four edge notches in hub-conn (about
  7.5 x 15 mm each for a 6.5 mm post at 11.5 mm from the wall) up to the core seam; the core screws (M2 x 14 through
  core board and core boss, 2.9 mm in the insert) end in them, so the seam is plastic on plastic and its height no
  longer depends on a standoff. hub-conn is held by four M2 x 6 of its own in inserts under it, at holes that are
  not under the core's screws. Not chosen: M2 x 25 through a pillar of the core section, with or without two screws
  of hub-conn's own (second screw length, pillars 8 mm under the seam; without own screws hub-conn comes up with the
  core on the stack connector); threaded spacers soldered on hub-conn (the solder joints carry clamp and torque).
  **Places (user, 2026-11-23, options UI, drawn on the real boards: `mech/hub/joint_place.py`)**: posts = core screws
  at x -43.5, y -20.3 / +17.5 and x +43.5, y -20.3 / +22.0 (`CORE_XY`: the gaps in hub-conn's edge strips that take a
  7.5 x 14.25 mm notch; the west-rear notch is clear of the parts beside it). Shown to the user at
  y -18.5 / +17.5 / -18.5 / +18.5 as "no part moves"; that check had looked at courtyards only, and at routing three
  notches lay in hub-conn's scripted inner copper (+5V trunk and port C's feed on In2, PACK5's lane), so three posts
  moved 1.8-3.5 mm, the 220 uF can on +5V 2 mm forward, port C's feed passes west of its notch and PACK5's step is
  1 mm further west; each notch has a rule area `NOTCH` (no tracks, no vias, all layers);
  hub-conn's own screws near its corners at (+-50.5, -42.5) and (+-50.5, +46) (`CONN_XY`: clear of the rear-west magnet shelf, the rear pair 5 mm from the stack connector). The battery board keeps
  `MOUNT_XY`. Every pin seam's lip has the gaps of all three hole sets (12, were 4), so one battery-module print fits
  under either. Not chosen: own screws beside the posts, posts at y +-20 (the 220 uF can move).

## 4. Firmware

- Go, built with TinyGo, one program, on the hub's Pico 2 W. Based on
  `github.com/sago35/tinygo-keyboard` (layers, Vial, encoder) with our own matrix
  source that scans the SPI expanders; a small MCP23S17 driver to write and upstream.
- **Rollover:** hardware is n-key. TinyGo's USB keyboard report is to be checked
  at M4; if it is 6-key only we add an n-key report and send it upstream.
- Dial: turn = volume, read through the `right` expander at the scan rate.
- **Rules from the hardware (M1 review):** on `right`, write IOCON.HAEN to address 0
  before any read (both chips answer to address 0 until HAEN is set); set IOCON.ODR
  before enabling interrupts (INTA is push-pull at power-on and the two are tied);
  never assert two CS lines at once (the port buffers share MISO); disable the
  digital input on the three ADC pins; pin data in `firmware/hub-pinmap.json`.
- **MIRROR (IOCON = 0x4C = MIRROR | HAEN | ODR):** only INTA of each expander is wired (INTB is open); on `right` U1
  the columns 8-10 and the dial are on port B, so INTA must mirror INTB or those keys cannot raise INT.
- **Sleep:** drive all rows low while asleep, so a key press pulls a column low and the expander's INT wakes the hub.
- All rules in one table, with their sources: `firmware/RULES.md`; key-board pin roles and expander settings per chip:
  `firmware/keys-pinmap.json` (written and checked by `tools/sch_keys.py`).
  Power (M1 task 5): when `USB_PRESENT` falls, cut the LEDs to the battery cap at
  once (interrupt); if it falls while the host is still there (sagging host, or the
  port's 3.5 A limit cycling every 200 ms), lower the USB cap before trying again.
- Bluetooth (M6): `tinygo.org/x/bluetooth` pairs only on Nordic chips today; we add
  what the Pico 2 W needs and contribute it.

## 5. What is reused from rev 8

- Hub tower concept and CAD script (`archive/rev8/mech/hub/build_hub.py`), stacking
  layers, pogo/magnet battery seams, front buttons, expansion port.
- Battery modules and power path as specified in rev 8.1 (§3).
- The host port circuit (USB-C receptacle, CC sense, ESD), now on `hardware/hub-conn`; `hardware/lib/kiswitch`; the PEC11R footprint (`hardware/dial` is gone since 2026-12-17, merged into `right`).
- Tooling: `tools/schlib.py`, `tools/gen_kicad.py`, `tools/kicad-check.sh`.
- Mechanical decisions: ASA on FDM, Ruthex M2 inserts, magnet seams, 3M Bumpon feet.

Still retired: MDBT50Q, MSPM0G3505 module controllers and their register map,
TCA9548A, I2C-over-USB-cable comms boards, ZMK. Files are brought out of
`archive/rev8/` only when a milestone reworks them; archived KiCad library paths do
not resolve in place.

## 6. Milestones

See [`roadmap.md`](roadmap.md). Hardware first (user, 2026-11-13).

## 7. Open items

- O1 closed 2026-11-13: full-featured USB-C cable, receptacle on a swappable port
  board (since 2026-12-16 / 17 on the key boards, the port board is gone, §1), 2x6 bay header on the key boards (D3, §1). Open under it, for M1: the wire
  plan checked against the USB-C cable wiring, the CC detect and mis-plug
  protection, how ports and cables are marked.
- **O2** SPI at 4 MHz over a 1 m full-featured USB-C cable: prove on the bench at M4
  before PCBs are ordered, or order after M4.
- **O3** LED current caps per source: sized at M1 (§3b), measured at M4.
- O11 closed 2026-11-13: 5 V rail on a TPS552892, drawn and reviewed (§3a, §3b).
- **O12** USB unplug onto a weak pack restarts the hub: since the Schottky inputs (2026-11-15) above about 5.5 W on
  one nearly empty pack (was 3 W at the unplug, 8 W after), and the same limit holds in steady use (§3a). Measure
  at M4; matters from M6. Way out: the firmware keeps the LEDs low while the pack voltage is low.
- **O6** Bluetooth on the Pico 2 W (roadmap M6); idle current on batteries to measure.
- O7 closed 2026-11-13: SK6812MINI-E chain (D10, §2). Open under it: a European source for the LED.
- O8 closed 2026-11-13: 2x8 chain, five pack inputs, lowest-first priority (§3a); **priority dropped 2026-11-15 (cost session A): the packs drain together**.
  Open under it: pogo parts for 2x8.
- **O9** n-key USB report in TinyGo (M4).
- **O10** cable-free pods (**hardware now required before the order, user, 2026-11-14; roadmap M3b**): they take the bay of the former port board (2x6 header, on the hub the bay header J3 of `hub-core` since 2026-12-17,
  two M2 screws; D3); bay size and header position frozen at M1. **Hardware decided 2026-11-14 (§2b)**; schematics, boards and
  the shell's rail are next; the radio link, its latency and the firmware come after the hardware exists.
- O4, O5 closed 2026-11-13 (archive move; Pico 2 W, test image compiles for `pico2-w`;
  RP2350 erratum E9 avoided by pull-up scanning, which the expander's pull-ups give).
