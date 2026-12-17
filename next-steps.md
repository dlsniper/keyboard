# Next steps

What is left to do, in order, and who does it. State: 2026-12-17.
Tick a box when it is done. Claude updates this file at the end of every session.
Details: `next.md` (state for the next session), `plans/roadmap.md` (milestones), `plans/keyboard.md` (spec).

**Where we are:** boards, case and hub are drawn and pass all checks. Nothing is printed, ordered or measured yet.

**What the order waits for:** steps 1, 2 and 3. They do not depend on each other. Start with step 1, because you then wait for answers.

## 1. Board house: questions and quote

- [ ] **You:** send the letter in `docs/board-house-questions.md` (from "Hello," to "Thank you.") to JLCPCB, PCBWay or both.
      Files, if they ask: `build/fab/_all/all-boards-for-quote.zip`.
- [ ] **You:** get a real quote. One upload per zip in `build/fab/_all/`, options in `build/fab/README.md`.
      Our estimate: about EUR 1,025, between 870 and 1,325, with VAT and hand parts.
- [ ] **Claude:** go through the answers, change boards only where needed and after asking you. *Prompt A below.*
- [ ] **You decide:** JLCPCB or PCBWay (D6).

## 2. Test on a breadboard (roadmap M4)

The order waits for one result: does the link to a key module (SPI at 4 MHz) work through a real USB-C cable? It checks
the 150 ohm and 1 kohm resistors on the key boards.

- [ ] **You:** buy 2 x Pico 2 W with headers, MCP23S17 in DIP, DIP 74AHCT125, breadboards, jumper wires, micro-USB cable,
      1N4148 diodes, and the 1 m cable you want to use (full-featured USB-C, passive).
- [ ] **Claude:** write the first firmware and the wiring list. *Prompt B below.*
- [ ] **You:** check with a multimeter which wires the cable really connects. Our wire plan (spec section 1) is from memory.
- [ ] **You and Claude:** run the link test. Claude corrects the resistor values if needed.
- [ ] Later, not needed for the order: LED current, idle current, typing speed, n-key rollover.

## 3. Measure real parts before the order

- [ ] **You:** battery holder MPD BC4AAPC: which pin is plus, where the pins are beside the screw holes, pin length, thickness
      of the floor under the screw heads. **Do not order the `battery` board before this.**
- [ ] **You:** a PEC11R encoder, if you have one: distance between its two mounting lugs (we use 11.4 mm).
- [ ] **You:** look at the boards in KiCad once (`hardware/<name>/<name>.kicad_pro`), `right` and `hub-conn` first.

## 4. Fit prints (can start today, ASA)

Best done before the order too: a wrong hole or opening is cheap to change until then.

- [ ] **You:** first the switch plate test: `build/case/numpad/numpad-fit-plate.stl` and `numpad-fit-plate-strip.stl`.
- [ ] **You:** then the numpad pieces: `numpad-fit-bay`, `numpad-fit-front`, `numpad-cover` (upside down).
- [ ] **You:** the hub's magnet test: `build/mech/hub/tower/seam-test-lower.stl` and `seam-test-upper.stl`. It must carry more than 1.4 kg.
- [ ] **You:** wireless pieces and poses: the list is in `plans/prompt-m3-session-7.md`.
- [ ] **You:** measure the tent angle of your K860 and the height of its palm rest.
- [ ] **Claude:** correct the case from your results. Prompt and results form: `plans/prompt-m3-session-7.md`.

## 5. Place the order (D7)

- [ ] **Claude:** list of polarised parts with the rotation to expect in the preview.
- [ ] **You:** check stock first. Low on 2026-11-24: DMN63D8LDW-7, TPS552892QWRYQRQ1. Not in stock: key LEDs (220), radio
      module (2), XAL7070 (2), PMEG045T050EPD (10), BM06B-GHS-TBT (2).
- [ ] **You:** order the boards. Ask for the production file, and check before you approve it:
      - nothing stands in front of a USB-C port;
      - no tab, copper or fiducial at `pod`'s antenna edge;
      - `pod-power` is green, all other boards are white.
- [ ] **You:** order the hand-soldered parts: `docs/parts-by-supplier.md` sections 3 to 5. Check the Preci-Dip pin strip early
      (RS is withdrawing it). The Samtec riser DW-08-09-T-D-496 is made to order.
- [ ] **You:** switches, keycaps, stabilisers, AA cells, cables, filament, M2 screws and inserts. Not in the estimate.

## 6. When the boards arrive

- [ ] **You:** break off the rails and tabs, file the stubs flush, solder the hand parts.
- [ ] **Claude:** a step-by-step first power-on and measuring list (from "Open: at bring-up" in `next.md`).
- [ ] **You:** print the full case and hub, assemble.
- [ ] **You and Claude:** firmware (M5). You decide the keymap and layers (D9).
- [ ] Later: wireless (M6), Qi charging module.

## Prompts

**A. Board house answers**
```
Keyboard project, rev 9.1, branch rev9-go. Read next.md (block "Order decisions (PCB session 8)" and "Open: before
ordering PCBs"), next-steps.md and docs/board-house-questions.md first. The answers / quote from the board house are
below: <paste, say which house>. Go through them point by point: what is accepted, what they want changed, what it
costs. Ask me through the options UI, with costs and pros and cons, about every change to a board, the rails'
conditions, pod-power without rails, and which house we take (D6). Compare the quote with python3
tools/cost_estimate.py and correct the estimate. If PCBWay is chosen, make tools/fab.py write a BOM with one line per
part. Keep PCB design in the main session, delegate tools and docs to subagents; in a brief that deletes anything,
list every path, untracked ones too. Then list the polarised parts with the rotation to expect. Finish with
tools/all.sh --fab, next.md, next-steps.md, a commit by path and the prompt for the next session. Check for leftover
background tasks before you finish.
```

**B. Breadboard test**
```
Keyboard project, rev 9.1, branch rev9-go. Read next.md ("Open: at bring-up (M4)"), next-steps.md, plans/roadmap.md M4,
firmware/RULES.md and plans/keyboard.md section 1, nothing else to start. M4, first session: the Go module in firmware/
(TinyGo, tinygo-keyboard, our SPI-expander matrix) and a test program for one MCP23S17 with 2x2 switches through 1 m of
USB-C cable. Give me the wiring list for the breadboard and how to check the cable's wires with a multimeter. The test
must show whether SPI at 4 MHz is free of errors with the 150 ohm resistor in MISO and 1 kohm in INT: the board order
waits for that. I have these parts: <list>. Ask me through the options UI where there is a choice. Finish with next.md,
next-steps.md, a commit by path and the prompt for the next session.
```
