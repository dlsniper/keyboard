# Prompt for M3 session 7 (fit prints)

Run this in a clean session once the fit pieces are printed (3D prints, FDM, ASA). Fill in the results block
first; delete the lines of pieces you did not print.

```
Keyboard project, rev 9.1, branch rev9-go. Read next.md (last session block), plans/keyboard.md (§2a and §2b "Open",
§3a "Core section shell" and "Tower under the core") and plans/roadmap.md, nothing else to start.
M3 session 7: fit prints. My results are below (printed plate piece and strip, numpad pieces, the lift-off side lid,
right's full rear lid, a tent base, the left palm rest, the hub's seam test pair with the weight it carried, the core
section or a lid): change cut-outs and print scale, slots, grooves, snap, spring arms, spring heights, palm rest
height, the joint, the lid's hold, the seam magnets' pattern, skin and groove, and the standoff seam from them. Change only
what a result covers. If the test pair shows a module is hard to pull off or to grip, show grip options in FreeCAD
and through the options UI with pros and cons, critique my choices first.
No board changes without asking; say which boards are placed and routed again before changing any.
Printers are FDM, ASA (long tent bases and right's wireless tray fit the H2S only). Budget: tokens are tight. PCB and CAD
work stays with you; delegate only lookups.
No leftover background processes. End by updating next.md, committing, and giving me the prompt for the next session.

Results:

Printed plate (build/case/<name>/, printed as exported: skin on the bed)
- <name>-fit-plate (one switch, one stabiliser)
  - switch in the 14.1 mm cut-out (loose / right / too tight), latches hold in the 15.6 mm pocket:
  - stabiliser in its pockets, wire in the notch:
- <name>-fit-plate-strip (full length between the two farthest screw holes; say which: left / right / numpad)
  - hole centre to hole centre, measured (must be: left 200.95, right 272.87, numpad 154.01 mm):
  - curl: gap under each end with the strip on a flat table:
  - warped off the bed or cracked between layers (yes / no), brim or enclosure used:

Numpad pieces (build/case/numpad-pod/)
- numpad-fit-rail-front + numpad-fit-lid-side
  - Keystone 5201 / 5223 plates in the 0.6 mm slots (loose / right / too tight):
  - spring in its window, force to push a cell in:
  - lid in the groove (0.1 mm play):
  - snap ridge holds / releases:
- numpad-fit-rail-rear + numpad-fit-lid-rear
  - 5223 slot:
  - cell through the west entry:
  - rear cell tips out under the hood's arch (yes / no):
- numpad-fit-power
  - board on the bosses and posts:
  - switch actuator in its slot:
  - both notches, rear spring wall:
- numpad-cover
  - fit over the pod:
  - USB-C opening, lead hood:

Lift-off side lid of left / right (build/case/left-pod/ or right-pod/; say which)
- <name>-fit-rail-lift + <name>-lid-side (the whole lid, not a cut piece)
  - tongue under the front wall, lid drops into the rebate (flush / proud / rattles):
  - the two spring arms: barbs click under the roofed pieces, force to press in (0.6 N an arm estimated):
  - lift at the 7 mm finger notch at the rear: comes off / too hard / an arm bent or broke:
  - lid stays on when the piece is turned over and shaken, with three cells in:
  - tab in the thumb notch (fits / gap / binds); thumb gets under the middle cell with the lid off:
  - Keystone plates in the 0.6 mm slots, force to push a cell in:

Rear lid of right, full length (build/case/right-pod/)
- right-fit-rail-rear-full + right-lid-rear (223 mm sliding lid, 0.2 mm play)
  - lid slides the whole length (free / binds, where):
  - lid bows or lifts in the middle, rattles:
  - snap ridge at the end holds / releases:
  - thumb notch behind the middle rear cell: cell comes out:

Pose parts of left
- tent5 base: the four M2 screws line up, inserts sit, rocks (yes / no):
- palm rest: 26 mm high (too high / right / too low), 100 mm deep, tongue joint flexes or creaks:

Hub
- seam test pair (two rings: build/mech/hub/tower/seam-test-lower + seam-test-upper, the files of 2026-11-21
  with the 0.6 mm chamfer on both walls, which makes a V groove round the seam)
  - weight carried before the seam opened (must be more than 1.4 kg):
  - spring pins push it open at an edge (which):
  - groove: a fingernail catches in it (all four sides / where not), printed clean or closed by elephant foot:
  - hard to pull off or to grip, with the groove:
  - 0.6 mm skin over the magnets intact, magnets stay seated:
- core section / lid (if printed)
  - lid holds on the rear-wall magnets:
  - pod-post: inserts at both ends, the pod sits level on the two posts:
  - M2 x 14 in the standoffs (thread depth, 6 mm stud):
  - plug overmould through the 13 x 7 mm openings:

Not printed:
```

# Prompt for the review session (M2 session: robustness findings; any time before the order)

```
Keyboard project, rev 9.1, branch rev9-go. Read next.md ("Independent robustness review of all boards" block),
plans/keyboard.md §3a (converter, port power, chain) and §2b, plans/roadmap.md M2, nothing else to start.
M2 review session: the nine findings of the robustness review. First check the "inferred" ones (1, 7, 8) against the
datasheets in build/ds and tell me which hold. Then ask me through the options UI, with pros and cons and your
critique first, which to take: hub-conn overvoltage protection on +5V (1), port-module series resistors (3), ESD
arrays in the path (4), converter pin copper (5), power vias (6), AUX_5V on the chain (7), a clamp on the pod's
3.3 V (8). Say which boards are placed and routed again before changing any; no other board changes.
Then ERC / DRC / parity 0, fab outputs, and the shells checked against any board whose outline or holes moved.
Budget: tokens are tight. PCB and CAD work stays with you; delegate only lookups.
No leftover background processes. End by updating next.md, committing, and giving me the prompt for the next session.
```
