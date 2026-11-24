"""Hub tower geometry, rev 9: the one source for the FreeCAD section (mech/hub/build_hub.py) and the board
placement (tools/pcb_hub.py). Plain data, no FreeCAD or KiCad imports.

Axes as rev 8: X to the right seen from the keyboard, Y towards the rear (front wall at -Y faces the keyboard),
Z up. Origin: on the axis of the 94 mm boards (hub-core, battery), which is where rev 8's 100 mm tower had its
axis. Since M2 session 7 the tower is 114 mm square and has grown to the rear and the sides only (the front wall and
the three module ports stay put), so the tower's own axis is at y = AXIS_Y. Units mm. [rev8] = carried over from archive/rev8/mech/hub/build_hub.py (decided
there), [user] = decided 2026-11-13 at M2 session 4, [check] = to confirm on a drawing or a real part.
"""
# --- tower ---------------------------------------------------------------------------------------------------------
OUTSIDE = 114.0             # [user 2026-11-14] outside footprint, square (was 100: no free rear wall for the host port)
WALL = 2.0                  # [rev8]
FRONT_Y = -50.0             # outer face of the front wall: where rev 8 had it
AXIS_Y = FRONT_Y + OUTSIDE / 2      # 7.0: the tower's axis; x is centred
REAR_Y = FRONT_Y + OUTSIDE          # 64.0: outer face of the rear wall
BOARD = 94.0                # [rev8] hub-core and battery board outline, square, centred on the origin
# connector layer board: fills the tower (1 mm to the walls at the sides and the rear, 3 mm at the front as before)
CONN_X = OUTSIDE / 2 - WALL - 1.0   # 54.0: half width
CONN_FRONT = -BOARD / 2             # -47.0: unchanged, the module-port receptacles sit on this edge
CONN_REAR = REAR_Y - WALL - 1.0     # 61.0
T_PCB = 1.6
GAP = 17.5                  # [user] board to board, core over connector layer (ESQ stack); battery seams: BATT_GAP since 2026-11-24
PITCH = GAP + T_PCB         # 19.1
BATT_GAP = 21.0             # [user 2026-11-24, options UI] above every battery board (was 17.5): holder 15.5 + 0.5 + the 5 mm insert
                            # bosses under the holder's screw holes of the board above (HOLDER_BOSS_H)
BATT_PITCH = BATT_GAP + T_PCB       # 22.6: height of a battery module
HOLE_X = 43.5               # [rev8] M2 holes 3.5 mm from the side edges
MOUNT_XY = [(sx * HOLE_X, sy * 20.0) for sx in (-1, 1) for sy in (-1, 1)]      # [rev8] battery board (hub-conn too until 2026-11-23)
CORE_FRONT_Y = -30.0        # [rev8][user] core board front edge: was room for the NKK UB bodies (board 94 x 77)
# Joint D (user 2026-11-23, spec 3d): the core screws (M2 x 14) end in inserts at the top of four posts of the connector
# section, which rise through edge notches in hub-conn to the core seam; hub-conn has four M2 x 6 of its own. Order
# as MOUNT_XY: west front, west rear, east front, east rear. Shown to the user at y -18.5 / 17.5 / -18.5 / 18.5; three moved
# at routing for hub-conn's inner copper (+5V trunk on In2 at y -14.5, PACK5's lane at y 15.5): tools/route_hub.py.
CORE_XY = [(-HOLE_X, -20.3), (-HOLE_X, 17.5), (HOLE_X, -20.3), (HOLE_X, 22.0)]     # posts = core screws [user 2026-11-23, options UI, drawn in FreeCAD: mech/hub/joint_place.py]
CONN_HOLE_X = 50.5          # hub-conn's own screws, 3.5 mm from its side edges
CONN_XY = [(-CONN_HOLE_X, -42.5), (-CONN_HOLE_X, 46.0), (CONN_HOLE_X, -42.5), (CONN_HOLE_X, 46.0)]   # [user 2026-11-23] near the corners
NOTCH_CLR = 0.5             # hub-conn's notch round a post and its bridge to the wall

# --- stack connector, core <-> connector layer (frozen 2x25) ---------------------------------------------------------
# [user] Samtec ESQ-125 stack-through as rev 8: the same part on both boards, body on the TOP side, the core's tails
# pass down through the core into the connector layer's socket. Same footprint, same place, same turn on both boards.
STACK_XY = (6.0, 41.0)      # centre, long axis along X (rear edge; clear of the holder below and the Pico above)
ESQ_BODY_H = 13.59          # [rev8] socket body height
ESQ_TAIL = 9.65             # [rev8] tail length (8.05 below the board)
ESQ_W = 4.95

# --- battery chain seam (2x8) ----------------------------------------------------------------------------------------
# Cost session B (user, 2026-11-15), in 2x8: Samtec DW-08-09-T-D-496 riser on the battery board (pins up; stacker
# 0.496", lead -09 18.54 overall: tail 2.79, post 3.15, 1.55 above the cap board; number by the DW catalogue page's rules,
# made to order; until 2026-11-24 DW-08-15-T-D-358, 9.093, for the 17.5 mm gap), a small cap board on it that carries a Preci-Dip
# 813-S1-016-10-017101 spring-pin strip (build/ds/pogo/pd813_s1.pdf: 7.5 mm high, body 4.0, stroke 1.4, 0.85 N at half
# stroke, 3.5 A, piston 1.07 dia, tail 0.8 dia x 3.0, rows 2.54 apart); bare ENIG pads under the board above.
# Before: DW-08-17-T-D-254 (6.452), Mill-Max 827-22-016-10-004101 (9.957 free, stroke 2.286, 0.59 N), 1578 target
# discs (0.635 high).
CHAIN_RISER_XY = (22.0, 20.0)   # riser on the battery board, long axis along X (behind the holder)
CHAIN_PADS_XY = (22.0, 29.0)    # spring pins on the cap board = target pads under the board above
CAP_BOARD = (26.0, 18.0)        # cap board, spans riser and pin strip; centre between the two
POGO_FREE = 7.5                 # tip above the cap board, free
POGO_BODY = 4.0                 # plastic body above the cap board
POGO_STROKE = 1.4
RISER_SPACE = 12.598            # battery board top to cap board bottom: 0.496" stacker, pins at half stroke (BATT_GAP - T_PCB - 6.8 = 12.6)
TARGET_H = 0.0                  # bare pads: nothing stands under the board
TARGET_D = 2.1                  # pad (footprint PogoTarget_2x08_P2.54mm)

# --- battery module --------------------------------------------------------------------------------------------------
HOLDER = (61.3, 57.2, 15.5)     # MPD BC4AAPC body: across the four cells (X), along the cells (Y), height. On the battery
                                # board the footprint is turned 90 deg since 2026-11-24 (before: 57.2 along X, 0.15 mm into the cap board)
HOLDER_SCREW_XY = [(-32.65, -14.9), (22.35, -14.9)]     # its two 2.2 mm screw holes as placed (pcb_hub.py checks them); 55.0 apart
HOLDER_PIN_XY = [(0.95, 11.2), (17.55, 11.2)]           # PC pins as placed: GND, CELL+ (rear end of the cells)
HOLDER_XY = (-5.0, -15.0)       # [rev8]
HOLDER_BOSS_H = 5.0             # [user 2026-11-24] bosses with M2 inserts under the holder's screw holes, from the seam to the board
                                # (= SKIRT; 0: none); 0.5 mm over the holder of the module below; build_tower.module()

# --- connector layer -------------------------------------------------------------------------------------------------
PORT_X = (-28.0, 0.0, 28.0)     # [rev8] module ports A, B, C on the front wall
USBC = (8.94, 7.3, 3.2)         # receptacle shell w x depth x height [check] JAE DX07S024WJ1R350 drawing (403 so far)
USBC_NOSE = 1.0                 # shell front beyond the board edge [check]
CAN = (8.3, 10.2)               # 220 uF can: diameter, height (8 x 10 case)
JUSB_XY = (-39.0, 31.0)         # host port cable header (JST GH 11), turned 90 deg, rear left

# --- host port board (hardware/usb-port), M2 session 7 [user 2026-11-14] ---------------------------------------------
# In the rear strip of the connector layer, behind the stack connector: lies flat on two M2 x 3 mm threaded standoffs
# that stand on hub-conn, receptacle (GCT USB4085, horizontal, through-hole) through the rear wall, its 11-pin cable
# header at the front edge facing forward. The cable goes to hub-conn's header at JUSB_XY; both plugs are in the open.
UP_X = (-47.0, -8.0)            # board outline, x (39 mm; 1 mm more to the east for the hole 9 mm from the receptacle, 2026-11-23)
UP_Y = (46.49, 61.49)           # board outline, y (15 mm); rear edge 2.51 mm inside the wall face, 0.51 mm from the wall
UP_STANDOFF = 3.0               # hub-conn top to the port board's underside (the receptacle's pin ends are below)
UP_REC_X = -20.0                # receptacle centre line
UP_MOUNT_XY = [(UP_REC_X - 9.0, 57.5), (UP_REC_X + 9.0, 57.5)]     # standoffs left and right of the receptacle (9 mm since 2026-11-23: 7.0 mm screw seat clear of the shell pads)
UP_GH_XY = (-37.5, 49.6)        # cable header (JST GH 11) origin, mating face to the front
USB4085 = (8.94, 9.17, 3.46)    # shell width, depth, height; pin A1 is 8.61 mm behind the mouth (KiCad footprint) [check] GCT drawing
USB4085_OVER = 2.51             # shell beyond the board edge: the mouth is flush with the wall's outer face

# --- core layer ------------------------------------------------------------------------------------------------------
PICO_XY = (3.0, 6.0)            # Pico 2 W centre, long axis along X, USB end towards +X (antenna end towards -X wall); 13 mm east since
                                # 2026-11-23 (user): the west core screws are 21 mm from its antenna
PICO = (51.0, 21.0, 1.0)
PICO_UNDER = 11.04              # Pico underside above the core board: 8.5 mm socket + 2.54 mm header spacer [check] on the real parts
# [user] long discrete spring pins, Pico on standard sockets: Mill-Max 0929-7-15-20-75-14-11-0 (catalogue p. 25,
# build/ds/pogo/): 12.19 mm free above the board, stroke 1.40, hole 0.74 min, tail 0.64, body 1.83 dia.
SPRING_FREE = 12.19
SPRING_STROKE = 1.40
EXP_XY = (-36.0, 41.0)          # 2x5 expansion header, long axis along X, rear left
# No buttons since cost session B (user, 2026-11-15): powered = on; the footprints of the three JST XH plugs stay on the
# core board (power: a wire link between pads 1 and 2; reset, boot: unfitted). Before: NKK UB16 (latching) / UB15 in the
# front wall, cut-out 16.2 square, body 15.8 x 10.0 x 15.8, bezel 17.8.
BUTTONS = (("power", -30.0), ("reset", 8.0), ("boot", 28.0))    # x of the plug footprints
BUTTON_PLUG_Y = -25.5

# --- section heights (board top faces), from the base up ---------------------------------------------------------------
BASE_H = 6.0                    # [rev8]


def levels(n_batt=1):
    """Z of each board's bottom face: battery modules (lowest first), connector layer, core."""
    z = BASE_H + 5.0            # [rev8] pogo skirt: a module's board sits 5 mm above its seam
    out = {}
    for i in range(n_batt, 0, -1):          # module n is the lowest
        out[f"battery{i}"] = z
        z += BATT_PITCH
    out["conn"] = z
    out["core"] = z + PITCH
    return out

# --- core section shell, lid and the radio (M3 session 5, mech/hub/build_core.py) -------------------------------------
SPLIT = 9.5                     # [rev8] core / connector seam below the core board's bottom face (screwed seam)
LID_SEAM = GAP                  # core / lid seam above the core board's TOP face
GRIP = 0.6                      # 45 degree chamfer on the outside of both walls at every seam: a fingernail groove (user, 2026-11-21)
LIP_T, LIP_H, LIP_CLR = 1.2, 2.0, 0.2       # [rev8] lip inside the upper wall; here it stands on a 1.4 mm band of the wall
KEY_X, KEY_W, KEY_D, KEY_CLR = -15.0, 5.0, 1.0, 0.2     # [rev8] key on the front lip
MAGNET = (20.0, 10.0, 2.0)      # [rev8] the user's NdFeB blocks: along the wall, depth, thickness
POCKET_CLR, SKIN, SHELF_FLOOR = 0.3, 0.6, 0.6           # [rev8] loose side-entry pocket, skin towards the seam
# Lid seam magnets on the REAR wall, behind the core board (rev 8 had them mid-way on the side walls: there they would
# overhang the core board, which has to drop straight onto the stack socket, and the west one would lie under the
# pod's antenna). x centres; both east of the carrier and the pod.
SHELF_X = (-8.0, 38.0)
LID_RIM, LID_ROOF = 4.0, 2.0    # flat lid: rim (takes the magnet shelf) and roof
BOSS_D, M2_CLEAR = 6.5, 2.4     # [rev8]
# radio: hub-radio carrier on the expansion header, the pod on its bay header (tools/pcb_pod.py CAR_*, POD_*)
CAR_OUT = [(-52.0, 31.5), (-24.5, 31.5), (-24.5, 37.0), (-26.6, 37.0), (-26.6, 51.5), (-52.0, 51.5)]      # 1.0 mm to the front, 2026-11-23 (H1's screw seat)
CAR_XY = (-39.5, 54.5)          # bay frame (a, t) -> hub (CAR_XY[0] - a, CAR_XY[1] - t)
BAY_GAP = 11.04                 # board top to the underside of the board plugged on it: 2.54 header body + 8.5 socket
BAY_SCREWS = ((-11.5, 20.0), (9.0, 20.0))
POD_A, POD_T = 15.0, (1.5, 52.19)           # pod board: half width, front / rear edge in the bay frame
POD_USB_T, POD_LEAD_T = 42.9, (25.5, 37.5)   # service port on the pod's west edge: centre along t; the lead's connector along t (mech/case/build_case.py)
POD_TOP = 3.31                  # tallest part on the pod: the USB4105 shell (cost session D; the radio module is 2.0)
RADIO_AIR = 1.0                 # roof above the pod's tallest part
NUT = (4.1, 1.6)                # M2 nut: across flats (pocket), thickness

# --- sections under the core: connector section, battery module, base (M3 session 6, mech/hub/build_tower.py) ----------
SKIRT = 5.0                     # [rev8] a pin seam lies this far under the board above it (levels() uses the same 5.0)
RAB_T, RAB_H, RAB_CLR = 0.9, 2.0, 0.2       # screwed seam core / connector: lip in the wall's inner half (hub-conn fills the tower)
HOST_NOTCH = 0.4                # the host receptacle's shell ends 0.06 mm above that seam: notch in the core section's rear wall
INSERT = (3.2, 5.0)             # [rev8] Ruthex RX-M2x4: hole diameter, depth
# Magnets of the pin seams (base / battery module / connector section): (wall, centre along it). The pins push at
# CHAIN_PADS_XY, so the magnets have to stand around that point: rear-wall magnets alone (as the lid has) let the front
# of the seam lift. A side-wall shelf overhangs the 94 mm battery board by 3 mm (the lane is 8 mm, a shelf 11).
PIN_SHELVES = {"diag": (("east", 0.0), ("rear", -43.5)),                    # one overhang: the board goes in 3.3 mm to the west, then down
               "sides": (("east", 0.0), ("west", 0.0)),                     # rev 8: both overhang, the board goes in under one of them
               "three": (("east", 0.0), ("rear", -43.5), ("rear", 43.5))}   # 6 magnets a seam
PIN_FORCE = 0.85                # N per spring pin at half stroke (Preci-Dip 813 datasheet; the Mill-Max 827 had 0.59)
MAGNET_PULL = 10.0              # N per pair through 2 x SKIN [estimate, grade unknown]: the seam test piece measures it
PORT_CUT = (13.0, 7.0)          # module-port openings in the front wall: USB-C plug overmold (12.35 x 6.5 max) + play [check] on the cable
BASE_FLOOR = 2.0                # [rev8]
FOOT = (13.3, 1.0, 3.5)         # [rev8] 3M Bumpon SJ5012: recess diameter, recess depth, foot height
FOOT_IN = 10.0                  # foot centres from the outer faces
