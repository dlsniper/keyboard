#!/usr/bin/env python3
"""Capture the hub tower boards: hub-core (core layer), hub-conn (connector layer with the power path)
and battery (AA module).

Spec: plans/keyboard.md section 1 (wire plan, hub column), section 3 (power) and section 3a (hub: stack
connector, pin map, port circuit, pack priority). The tables below are the source; the spec quotes them.

hub-core: Pico 2 W on pin sockets, three pogo pins to its underside pads (TP2 USB D-, TP3 USB D+,
          TP6 BOOTSEL), the footprints of the former power / reset / boot buttons (cost session B: none fitted), the frozen 2x25 stack connector, the radio pod's
          2x6 bay header (always fitted, hub-radio until 2026-12-17), the 2x5 expansion header (holes only).
hub-conn: three module ports (24-pin USB-C receptacle, TPS25810 Type-C source switch, 74LVC125 SPI
          buffer gated by the port's CS, ESD arrays), one 74AHCT125 for LED data, the host USB-C
          receptacle with its eFuse (TPS25942A) and ESD parts, and the power path: five pack inputs (TVS, Schottky diode onto
          VBAT: the packs drain together), UVLO, battery and USB switches, 5 V buck-boost
          (TPS552892, 3.5 A).
battery:  passive 4xAA module: holder, PTC, chain in / chain out with the one-line shift.
chain-cap: the small board on a battery module's riser that carries the spring-pin strip (pin n to pin n).

Run:   .venv/bin/python tools/sch_hub.py            (generate + verify)
Check: .venv/bin/python tools/sch_hub.py --verify   (verify the files on disk only)
ERC:   tools/kicad-check.sh
"""

import argparse
import json
import sys
import uuid

import schlib
from sch_keys import dielectric, normalise_uuids, paper_for, read_netlist

HW = schlib.ROOT / "hardware"

FP_R = "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"
FP_C = "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder"
FP_C1210 = "Capacitor_SMD:C_1210_3225Metric_Pad1.33x2.70mm_HandSolder"
FP_C0603 = "Capacitor_SMD:C_0603_1608Metric"
FP_R0603 = "Resistor_SMD:R_0603_1608Metric"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"
FP_SOD123 = "Diode_SMD:D_SOD-123"
FP_USBC24 = "keyboard:USB_C_Receptacle_ShouHan_TYPE-C-24P-QCHT"
FP_USBHOST = "Connector_USB:USB_C_Receptacle_GCT_USB4085"     # through-hole, soldered by hand
FP_WQFN20 = "Package_DFN_QFN:Texas_RVC0020A_WQFN-20-1EP_3x4mm_P0.5mm_EP1.6x2.6mm"    # TPS25810, TPS25942A
FP_TVS2200 = "keyboard:TI_WSON-6-1EP_2x2mm_P0.65mm_DRV0006A_TVS2200"
FP_TP = "TestPoint:TestPoint_Pad_D1.5mm"
# stack: the same stack-through socket on both boards, both on the top side (user, 2026-11-13: rev 8's ESQ, 17.5 mm)
FP_STACK = "Connector_PinSocket_2.54mm:PinSocket_2x25_P2.54mm_Vertical"
MPN_STACK = "Samtec ESQ-125-24-T-D (stack-through: body 13.59 mm, tail 9.65 mm; 17.5 mm between the boards)"
FP_TARGET = "keyboard:PogoTarget_2x08_P2.54mm"      # on the board's underside
MPN_TARGET = "bare ENIG pads on the underside (no part; board finish ENIG)"
FP_XH2 = "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"
FP_XH3 = "Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical"

PORTS = ("A", "B", "C")
PACKS = (1, 2, 3, 4, 5)
UVLO_RH = "270k"         # UVLO hysteresis resistor, PWR_SW_A -> UVLO_VDD (tools/sim_switchover.py uvlo)
# hub-conn test pads (review, 2026-11-21): reachable from above with the core layer lifted off
TEST_NETS = ("SYS", "VBAT", "VBUS_IN", "+5V", "+3V3", "CONV_EN", "PWR_SW_A", "GND")  # hub input 1 = the module next to the hub, 5 = the lowest module

# ---- frozen stack connector, core layer <-> connector layer (2x25, 2.54 mm) -----------------------
STACK = {
    1: "+5V", 2: "+5V", 3: "GND", 4: "GND", 5: "+3V3", 6: "+3V3", 7: "USB_DP", 8: "GND", 9: "USB_DN", 10: "GND",
    11: "SCK", 12: "GND", 13: "MOSI", 14: "MISO", 15: "CS_A", 16: "CS_B", 17: "CS_C", 18: "GND",
    19: "INT_A", 20: "INT_B", 21: "INT_C", 22: "PORT_FLT", 23: "LED_A", 24: "LED_B", 25: "LED_C", 26: "GND",
    27: "EN_A", 28: "EN_B", 29: "EN_C", 30: "USB_PRESENT", 31: "DET_A", 32: "DET_B", 33: "DET_C", 34: "GND",
    35: "CC1_SENSE", 36: "CC2_SENSE", 37: "VBAT_SENSE", 38: "GND", 39: "GP22", 40: "RUN",
    41: "PWR_SW_A", 42: "PWR_SW_B", 43: "SDA", 44: "SCL", 45: "SP1", 46: "SP2", 47: "SP3", 48: "SP4",
    49: "GND", 50: "GND",
}
# stack nets the connector layer does not use (reserved for later boards)
STACK_RESERVED = {"RUN", "SDA", "SCL", "SP1", "SP2", "SP3", "SP4"}

# ---- hub pin map: Pico 2 W GPIO -> net ---------------------------------------------------------------
PICO_GPIO = {
    0: "SDA", 1: "SCL",
    2: "EN_A", 3: "DET_A", 4: "INT_A", 5: "CS_A", 6: "LED_A",
    7: "EN_B", 8: "DET_B", 9: "INT_B", 10: "CS_B", 11: "LED_B",
    12: "EN_C", 13: "DET_C", 14: "INT_C", 15: "CS_C",
    16: "MISO", 17: "LED_C", 18: "SCK", 19: "MOSI",
    20: "PORT_FLT", 21: "USB_PRESENT", 22: "GP22",
    26: "CC1_SENSE", 27: "CC2_SENSE", 28: "VBAT_SENSE",
}
# Pico header pin -> GPIO (Pico 2 W pin-out; symbol keyboard:Pico2W)
PICO_HEADER = {1: 0, 2: 1, 4: 2, 5: 3, 6: 4, 7: 5, 9: 6, 10: 7, 11: 8, 12: 9, 14: 10, 15: 11, 16: 12, 17: 13,
               19: 14, 20: 15, 21: 16, 22: 17, 24: 18, 25: 19, 26: 20, 27: 21, 29: 22, 31: 26, 32: 27, 34: 28}
PICO_GND = (3, 8, 13, 18, 23, 28, 33, 38)

# ---- the pod's bay header on hub-core (hub-radio until 2026-12-17): a key board's 2x6 header, same pins (sch_pod.BAY);
# GP0 / GP1 are UART0 TX / RX towards the pod's MISO (its input) and MOSI (its output); pin 4 (LED data) stays open,
# pin 6 low tells the pod that it sits in the hub; CS, SCK, INT reach the reserved lines SP1-SP3 only
HUB_BAY = {1: "+5V", 2: "+5V", 3: "GND", 4: None, 5: "+3V3", 6: "GND", 7: "SP3", 8: "SP1", 9: "SDA", 10: "SCL", 11: "GND", 12: "SP2"}

# ---- hub receptacle (spec section 1 wire plan, hub column), per port ---------------------------------
RECEPTACLE_HUB = {"SCK_{p}": ["A2", "B2"], "GND": ["A3", "B3", "A1", "B1", "A12", "B12", "SH"],
                  "MOSI_{p}": ["B11", "A11"], "MISO_{p}": ["B10", "A10"], "CSO_{p}": ["A6", "B6"],
                  "INTO_{p}": ["A7", "B7"], "LEDO_{p}": ["A8", "B8"], "VBUS_{p}": ["A4", "A9", "B4", "B9"],
                  "CC1_{p}": ["A5"], "CC2_{p}": ["B5"]}

# ---- battery chain, 2x8, reversal-safe (pin k meets 17-k) --------------------------------------------
CHAIN = {1: "PACK1", 2: "GND", 3: "PACK2", 4: "PACK3", 5: "GND", 6: "PACK4", 7: "PACK5", 8: "AUX_5V",
         9: "AUX_5V", 10: "PACK5", 11: "PACK4", 12: "GND", 13: "PACK3", 14: "PACK2", 15: "GND", 16: "PACK1"}
# host receptacle, USB 2.0, 16 contacts; SBU unused
HOST_USB = {"A4": "VBUS_CONN", "A9": "VBUS_CONN", "B4": "VBUS_CONN", "B9": "VBUS_CONN",
            "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND", "A5": "CC1", "B5": "CC2",
            "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN", "A8": None, "B8": None}


class Board:
    """Parts table with a flowing placer (cells wrap at the sheet width; overlaps are caught by the netlist check)."""

    def __init__(self, width=150):
        self.parts, self.flags, self.notes, self.dnp = [], [], [], set()
        self.count = {}
        self.group = "misc"      # placement group, a symbol field read by tools/pcb_hub.py
        self.x0, self.y0, self.w = 12, 12, width
        self.x, self.y, self.rowh = self.x0, self.y0, 0

    def at(self, w, h):
        if self.x + w > self.x0 + self.w:
            self.row()
        pos = (self.x + w // 2, self.y + h // 2)
        self.x += w
        self.rowh = max(self.rowh, h)
        return pos

    def row(self, gap=0):
        self.x, self.y, self.rowh = self.x0, self.y + self.rowh + gap, 0

    def ref(self, prefix):
        self.count[prefix] = self.count.get(prefix, 0) + 1
        return f"{prefix}{self.count[prefix]}"

    def part(self, prefix, lib, value, fp, size, pins, props=None):
        ref = self.ref(prefix)
        props = dict(props or {}, Group=self.group)
        self.parts.append((ref, lib, value, fp, self.at(*size), {str(k): v for k, v in pins.items()}, props))
        return ref

    def r(self, value, n1, n2, tol="1%", dnp=False, fp=None):
        ref = self.part("R", "Device:R", value, fp or FP_R, (8, 18), {1: n1, 2: n2}, {"Tolerance": tol})
        if dnp:
            self.dnp.add(ref)
        return ref

    def c(self, value, n1, n2="GND", fp=FP_C, v="16V"):
        return self.part("C", "Device:C", value, fp, (8, 18), {1: n1, 2: n2}, {"Voltage": v, "Dielectric": dielectric(value)})

    def bulk(self, net):
        return self.part("C", "Device:C_Polarized", "220u", "Capacitor_SMD:CP_Elec_8x10", (10, 18), {1: net, 2: "GND"},
                         {"Voltage": "16V", "MPN": "220 uF 16 V aluminium polymer, ESR 30 mOhm or less, 8 mm can"})

    def schottky(self, anode, cathode):
        # a BAT54C with one anode unused: same pads as the single BAT54, a JLC preferred part (cost session A)
        return self.part("D", "Diode:BAT54C", "BAT54C", FP_SOT23, (28, 12), {1: anode, 2: None, 3: cathode},
                         {"MPN": "Nexperia BAT54C,215"})

    def bat54c(self, a1, a2, cathode):
        return self.part("D", "Diode:BAT54C", "BAT54C", FP_SOT23, (28, 12), {1: a1, 2: a2, 3: cathode},
                         {"MPN": "Nexperia BAT54C,215"})

    def dual_nfet(self, g1, d1, s1, g2, d2, s2):
        return self.part("Q", "keyboard:DMN63D8LDW", "DMN63D8LDW", "Package_TO_SOT_SMD:SOT-363_SC-70-6", (30, 12),
                         {2: g1, 6: d1, 1: s1, 5: g2, 3: d2, 4: s2}, {"MPN": "Diodes DMN63D8LDW-7"})

    def pfet(self, g, s, d):
        # stock symbol: 1-3 D, 4 G, 5 S (CSD25402Q3A top view: D 1-3, G 4, S 5-8)
        return self.part("Q", "Transistor_FET:CSD25402Q3A", "CSD25402Q3A", "Package_SON:VSON-8_3.3x3.3mm_P0.65mm_NexFET",
                         (26, 18), {1: d, 2: d, 3: d, 4: g, 5: s}, {"MPN": "TI CSD25402Q3A"})

    def supervisor(self, value, vdd, out, ct=None):
        return self.part("U", "keyboard:TPS3840PLxxDBV", value, "keyboard:TI_SOT-23-5_DBV0005A", (30, 16),
                         {2: vdd, 3: "GND", 1: out, 4: None, 5: ct}, {"MPN": f"TI {value}DBVR"})

    def flag(self, net):
        n = len(self.flags) + 1
        self.flags.append((f"#FLG0{n}", net, None))

    def finish(self, note):
        self.row(4)
        self.flags = [(ref, net, (self.x0 + 4 + 10 * i, self.y + 2)) for i, (ref, net, _) in enumerate(self.flags)]
        self.notes = [((self.x0, self.y + 14), note)]
        return self.w + 2 * self.x0, self.y + 16 + int(1.2 * (note.count("\n") + 2))


def conn(pins_to_net, skip=()):
    return {p: (None if n in skip else n) for p, n in pins_to_net.items()}


# ---- hub-core --------------------------------------------------------------------------------------------

def build_core():
    b = Board(150)
    pico = {str(p): PICO_GPIO[g] for p, g in PICO_HEADER.items()}
    pico.update({str(p): "GND" for p in PICO_GND})
    pico.update({"30": "RUN", "35": None, "36": "+3V3", "37": None, "39": "VSYS", "40": None})
    b.part("A", "keyboard:Pico2W", "Pico 2 W (on 2x 1x20 sockets)", "Module:RaspberryPi_Pico_Common_THT",
           (44, 36), pico, {"MPN": "Raspberry Pi Pico 2 W (SC1634) on 2 x 1x20 2.54 mm sockets"})
    b.part("J", "Connector_Generic:Conn_02x25_Odd_Even", "STACK (ESQ, tails down)",
           FP_STACK, (44, 36), STACK, {"MPN": MPN_STACK})
    b.dnp.add(b.part("J", "Connector_Generic:Conn_02x05_Odd_Even", "EXPANSION",
           "Connector_PinHeader_2.54mm:PinHeader_2x05_P2.54mm_Vertical", (40, 22),
           {1: "+3V3", 2: "+5V", 3: "SDA", 4: "SCL", 5: "SP1", 6: "SP2", 7: "SP3", 8: "SP4", 9: "GND", 10: "GND"},
           {"MPN": "not fitted (user, 2026-12-17): holes for a generic 2x5 2.54 mm header"}))
    b.part("J", "Connector_Generic:Conn_02x06_Odd_Even", "BAY", "Connector_PinHeader_2.54mm:PinHeader_2x06_P2.54mm_Vertical", (40, 24),
           HUB_BAY, {"MPN": "generic 2x6 2.54 mm header"})
    b.row(2)
    # pogo pins to the Pico's underside test pads
    for net, name in (("USB_DN", "TP2 USB D-"), ("USB_DP", "TP3 USB D+"), ("BOOTSEL", "TP6 BOOTSEL")):
        b.part("TP", "Connector:TestPoint", f"pogo, Pico {name}", "keyboard:SpringPin_MillMax_0929_THT", (16, 16), {1: net},
               {"MPN": "Mill-Max 0929-7-15-20-75-14-11-0 (12.19 mm free, 1.40 mm stroke)"})
    # no buttons since cost session B (user, 2026-11-15): powered = on. The power plug's pads 1-2 are linked by a wire
    # (UVLO output to the battery-switch gate); reset and boot footprints stay unfitted.
    b.part("SW", "Switch:SW_SPDT", "POWER (no switch: wire link 1-2)", FP_XH3, (30, 16), {1: "PWR_SW_A", 2: "PWR_SW_B", 3: "GND"},
           {"MPN": "no part: wire link between pads 1 and 2 (a switch on a JST B3B-XH-A can be added)"})
    b.part("SW", "Switch:SW_Push", "RESET (not fitted)", FP_XH2, (26, 16), {1: "RUN", 2: "GND"},
           {"MPN": "not fitted (footprint for a JST B2B-XH-A kept)"})
    b.part("SW", "Switch:SW_Push", "BOOT (not fitted)", FP_XH2, (26, 16), {1: "BOOTSEL", 2: "GND"},
           {"MPN": "not fitted (footprint for a JST B2B-XH-A kept)"})
    b.row(2)
    b.part("D", "Device:D_Schottky", "MBR120", FP_SOD123, (24, 12), {1: "VSYS", 2: "+5V"}, {"MPN": "onsemi MBR120VLSFT1G"})
    b.c("10u", "+5V")
    b.c("10u", "VSYS")
    b.c("100n", "+3V3")
    b.r("4.7k", "+3V3", "SDA")
    b.r("4.7k", "+3V3", "SCL")
    b.c("10u", "+3V3")                      # the pod's 3.3 V at the bay header
    for net in ("GND", "VSYS"):
        b.flag(net)
    w, h = b.finish(
        "Hub core layer (spec section 3a). The only controller: Pico 2 W on sockets, VSYS from the stack's +5V through D1\n"
        "(so the Pico's own micro-USB cannot back-feed the hub rail); the Pico's 3V3 output is the hub's +3V3 logic rail.\n"
        "Host USB D+/D- and BOOTSEL reach the Pico through three pogo pins on its underside pads TP2, TP3, TP6.\n"
        "J1 is the frozen 2x25 stack connector to the connector layer; pin map in tools/sch_hub.py STACK.\n"
        "No power switch: a wire link joins PWR_SW_A (UVLO output, pack level, microamps) to PWR_SW_B (battery-switch gate); open = gate to GND = off.\n"
        "On USB the hub is on regardless of the switch. GP0/GP1 (SDA/SCL) and SP1-SP4 go to the expansion header (holes, not fitted) and the stack.\n"
        "J3 BAY is a key board's bay header for the same radio pod (spec 2b): 3.3 V from the Pico, 5 V for its level shifter, UART0 on GP0 (TX, to the pod's MISO pin, its input)\n"
        "and GP1 (RX, from its MOSI pin, 33 R on the pod); R1 / R2 hold both lines high while idle. Pin 6 low = the pod sits in the hub; pin 4 (LED data) open.\n"
        "CS -> SP1, SCK -> SP2, INT -> SP3: no Pico pin today. With a pod fitted the firmware must not start I2C0.")
    return b, w, h


# ---- hub-conn --------------------------------------------------------------------------------------------

def build_port(b, p):
    f = lambda s: s.format(p=p)
    b.group = f"port{p}"
    nets = {}
    for net, pins in RECEPTACLE_HUB.items():
        for pin in pins:
            nets[pin] = f(net)
    b.part("J", "keyboard:USB_C_Receptacle_24P", f"MODULE PORT {p}", FP_USBC24, (40, 24), nets,
           {"MPN": "Shou Han TYPE-C 24P QCHT (JLC C456013; 24-pin, horizontal, hybrid SMD + through-hole)"})
    # Type-C source switch: Rp on CC, VBUS on only with Rd, UFP low = sink attached
    b.part("U", "Interface_USB:TPS25810RVC", "TPS25810", FP_WQFN20,
           (44, 30),
           {1: "PORT_FLT", 2: "+5V", 3: "+5V", 4: "+5V", 5: "+5V", 6: f("EN_{p}"), 7: "+5V", 8: "CHG_HI",
            9: f("REFR_{p}"), 10: f("REF_{p}"), 11: f("CC1_{p}"), 12: "GND", 13: f("CC2_{p}"), 14: f("VBUS_{p}"),
            15: f("VBUS_{p}"), 16: None, 17: None, 18: None, 19: f("DET_{p}"), 20: None, 21: "GND"},
           {"MPN": "TI TPS25810RVCR"})
    # SPI buffer: SCK, MOSI out and MISO back only while this port's CS is low; CS out only while a sink is attached
    b.part("U", "keyboard:74x125_SO14", "74LVC125A", "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", (34, 26),
           {1: f("CS_{p}"), 2: "SCK", 3: f("SCKB_{p}"), 4: f("CS_{p}"), 5: "MOSI", 6: f("MOSIB_{p}"),
            10: f("DET_{p}"), 9: f("CS_{p}"), 8: f("CSB_{p}"), 13: f("CS_{p}"), 12: f("MISO_{p}"), 11: "MISO",
            14: "+3V3", 7: "GND"}, {"MPN": "74LVC125A, SOIC-14"})
    for quad in (("SCK_{p}", "MOSI_{p}", "MISO_{p}", "CSO_{p}"), ("INTO_{p}", "LEDO_{p}", "CC1_{p}", "CC2_{p}")):
        b.part("U", "keyboard:TPD4E1U06DBV", "TPD4E1U06", "keyboard:TI_SOT-23-6_DBV0006A", (30, 14),
               {1: f(quad[0]), 3: f(quad[1]), 6: f(quad[2]), 4: f(quad[3]), 5: None, 2: "GND"}, {"MPN": "TI TPD4E1U06DBVR"})
    b.part("D", "Power_Protection:TVS0500DRV", "TVS0500", "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm", (30, 20),
           {1: "GND", 2: "GND", 3: "GND", 7: "GND", 4: f("VBUS_{p}"), 5: f("VBUS_{p}"), 6: f("VBUS_{p}")},
           {"MPN": "TI TVS0500DRVR"})
    b.r("33", f("SCKB_{p}"), f("SCK_{p}"))
    b.r("33", f("MOSIB_{p}"), f("MOSI_{p}"))
    b.r("33", f("CSB_{p}"), f("CSO_{p}"))
    b.r("100k", f("SCK_{p}"), "GND")
    b.r("100k", f("MOSI_{p}"), "GND")
    b.r("100k", f("MISO_{p}"), "GND")
    b.r("10k", "+3V3", f("CS_{p}"))
    b.r("1k", f("INTO_{p}"), f("INT_{p}"))
    b.r("10k", "+3V3", f("DET_{p}"))
    b.r("10k", f("EN_{p}"), "GND")
    b.r("100k", f("REF_{p}"), f("REFR_{p}"))
    b.r("330", f("LEDB_{p}"), f("LEDO_{p}"))
    b.r("100k", f("LED_{p}"), "GND")
    b.c("10u", "+5V")
    b.c("100n", "+5V")
    b.c("10u", f("VBUS_{p}"))
    b.c("100n", "+3V3")
    b.row(2)


def build_pack_input(b, i):
    """Pack input i: TVS and a series Schottky onto VBAT (cost session A, 2026-11-15: plain diode-OR, the packs
    drain together; was LM74610-Q1 + SQ4184EY and a lowest-first priority stage)."""
    b.group = f"pack{i}"
    pk = f"PACK{i}"
    b.part("D", "Device:D_TVS", "SMF4L9.0CA", "keyboard:D_SOD-123FL_Littelfuse", (24, 12), {1: pk, 2: "GND"},
           {"MPN": "Littelfuse SMF4L9.0CA"})
    # Nexperia trench Schottky, CFP15: 0.29 V at 0.1 A, 0.365 V at 1 A, 0.465 V typ / 0.525 V max at 5 A (25 C);
    # 7 uA typ / 24 uA max at 10 V, about 0.25 mA at 75 C; 3 K/W to the cathode tab, 70 K/W on 1 cm2 of copper.
    # About 1.0 W at 2.5 A (one pack alone at its limit), 2.1 W at 4.5 A. Pins 1, 2 anode, 3 cathode (tab).
    b.part("D", "Diode:PMEG045T050EPD", "PMEG045T050EPD", "Package_TO_SOT_SMD:Nexperia_CFP15_SOT-1289", (26, 12),
           {1: pk, 2: pk, 3: "VBAT"}, {"MPN": "Nexperia PMEG045T050EPDZ"})


def build_host(b):
    """Host port: the receptacle's VBUS through the eFuse onto VBUS_IN, Rd and ESD parts (spec sections 3a, 3b)."""
    b.group = "host"
    # TPS25942A: lockout 2.3 V (a host sagging to 4.0 V at 3 A keeps the hub), 20 V abs. max, blocks reverse current.
    # DMODE low = normal operation, PGTH / PGOOD unused, dVdT open = internal ramp (30 V/ms).
    b.part("U", "keyboard:TPS25942ARVC", "TPS25942A", FP_WQFN20, (48, 40),
           {1: "GND", 2: None, 3: "GND", **{p: "VBUS_IN" for p in range(4, 9)}, **{p: "VBUS_CONN" for p in range(9, 14)},
            14: "VBUS_CONN", 15: "HOST_OVP", 16: "GND", 17: "HOST_ILIM", 18: None, 19: "HOST_IMON", 20: "GP22", 21: "GND"},
           {"MPN": "TI TPS25942ARVCR"})
    b.r("62k", "VBUS_CONN", "HOST_OVP")  # 0.99 V x (1 + 62k / 13k) = 5.71 V (5.50-5.92 V), back on below about 5.3 V
    b.r("13k", "HOST_OVP", "GND")
    b.r("12k", "HOST_ILIM", "HOST_ILIM_M")  # 89 / (12k + 13k) = 3.56 A (3.25-3.85 A): a 3 A host is not cut off
    b.r("13k", "HOST_ILIM_M", "GND")
    b.r("5.1k", "HOST_IMON", "GND")  # 0.27 V/A, probe point
    b.r("10k", "+3V3", "GP22")  # FLT: low on overvoltage, thermal shutdown or reverse current
    # 1u: the cable's inductance peaks at about 11 V when the eFuse opens on a short (24 V with 100n alone)
    b.c("1u", "VBUS_CONN", v="50V")
    b.c("100n", "VBUS_CONN", v="50V")
    b.c("1u", "VBUS_IN", v="25V")
    b.part("D", "Diode:PTVS22VZ1USK", "SMF6.0A", "keyboard:D_SOD-123FL_Littelfuse_SMF", (24, 14), {1: "VBUS_IN", 2: "GND"},
           {"MPN": "Littelfuse SMF6.0A"})
    b.part("U", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6", (34, 30),
           {1: "USB_DP", 6: "USB_DP", 3: "USB_DN", 4: "USB_DN", 5: "VBUS_IN", 2: "GND"}, {"MPN": "ST USBLC6-2SC6"})
    for cc in ("CC1", "CC2"):
        b.r("5.1k", cc, "GND")  # 0805: about 78 mW with CC shorted to a 20 V VBUS
        b.part("D", "Power_Protection:TVS2200DRV", "TVS2200", FP_TVS2200, (30, 20),
               {1: "GND", 2: "GND", 3: "GND", 7: "GND", 4: cc, 5: cc, 6: cc}, {"MPN": "TI TVS2200DRVR"})


def build_conn():
    b = Board(440)
    b.part("J", "Connector_Generic:Conn_02x25_Odd_Even", "STACK (ESQ, socket up)",
           FP_STACK, (44, 32), conn(STACK, STACK_RESERVED), {"MPN": MPN_STACK})
    b.part("J", "Connector:USB_C_Receptacle_USB2.0_16P", "HOST PORT", FP_USBHOST, (40, 44), HOST_USB, {"MPN": "GCT USB4085-GF-A"})
    b.part("J", "Connector_Generic:Conn_02x08_Odd_Even", "CHAIN (to AA module 1)",
           FP_TARGET, (40, 24), CHAIN, {"MPN": MPN_TARGET})
    # LED data level shifter, one for the three ports; outputs low by default
    b.part("U", "keyboard:74x125_SO14", "74AHCT125", "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", (34, 26),
           {1: "GND", 2: "LED_A", 3: "LEDB_A", 4: "GND", 5: "LED_B", 6: "LEDB_B", 10: "GND", 9: "LED_C", 8: "LEDB_C",
            13: "+5V", 12: "GND", 11: None, 14: "+5V", 7: "GND"}, {"MPN": "74AHCT125, SOIC-14"})
    b.c("100n", "+5V")
    b.r("10k", "+3V3", "PORT_FLT")
    b.r("100k", "+3V3", "MISO")
    b.r("100k", "+5V", "CHG_HI")
    b.r("0R", "CHG_HI", "GND", dnp=True)
    b.r("100k", "CC1", "CC1_SENSE")
    b.r("100k", "CC2", "CC2_SENSE")
    b.c("10n", "CC1_SENSE")
    b.c("10n", "CC2_SENSE")
    b.row(2)
    for p in PORTS:
        build_port(b, p)
    for i in PACKS:
        build_pack_input(b, i)
    b.row(2)
    b.group = "sense"
    # UVLO (rev 8.1): supervisor on the highest pack through Schottkys, 10k, 1u
    b.bat54c("PACK1", "PACK2", "SENSE_K")
    b.bat54c("PACK3", "PACK4", "SENSE_K")
    b.schottky("PACK5", "SENSE_K")
    b.r("10k", "SENSE_K", "UVLO_VDD")
    b.c("1u", "UVLO_VDD")
    # restart delay (2026-11-21, user): 1u on CT holds the output low for about 0.6 s (0.3-1.0 s; tD = 618937 x C + 50 us)
    # after UVLO_VDD is back above the rising threshold, so a cut-off under load is a full power-down (SYS, +5V and the
    # Pico are gone within milliseconds) and the firmware starts again with the LEDs off, in place of the battery switch
    # cycling at about 50 Hz on the pack's recovery. A fresh pack starts the hub 0.6 s later.
    b.supervisor("TPS3840PL40", "UVLO_VDD", "PWR_SW_A", ct="UVLO_CT")
    b.c("1u", "UVLO_CT")
    # hysteresis (review, 2026-11-21): while the output is low (off) RH and the 10k divide UVLO_VDD down, so the pack must
    # rise to about 4.7 V before the supervisor's 4.2 V rising threshold is met; while it is high (on) RH carries no
    # current and the hub runs down to about 4.3 V at the pack (4.0 V + the BAT54C at 1 mA). tools/sim_switchover.py uvlo
    b.r(UVLO_RH, "PWR_SW_A", "UVLO_VDD")
    # pack voltage to the ADC: a fixed 3.3k / 1.65k (2026-11-21, user; was 20k / 10k, before that 200k / 100k switched
    # by a CSD25483F4 from BAT_DIV_EN): on USB with no pack the empty inputs float up on the Schottkys' reverse leakage
    # (VBAT sits one body diode under SYS), and 4.95k holds SENSE_K down (0.12 V at 25 C, 0.34 V at 40 C, 1.3 V at 60 C
    # typ.; worst case 1.1 V at 40 C, near VBAT above 70 C: tools/sim_switchover.py leak). Costs 1 mA from the packs,
    # also while the hub is off.
    b.r("3.3k", "SENSE_K", "VBAT_SENSE")
    b.r("1.65k", "VBAT_SENSE", "GND")
    b.c("100n", "VBAT_SENSE")
    b.row(2)
    b.group = "switch"
    # battery switch VBAT -> SYS: on with the power switch AND UVLO OK AND no USB
    b.pfet("QB_G", "VBAT", "SYS")
    b.r("1M", "VBAT", "QB_G")
    b.dual_nfet("PWR_SW_B", "QB_G", "N12", "NVBUS", "N12", "GND")
    b.r("4.7M", "PWR_SW_B", "GND", fp=FP_R0603)  # 0603: a JLC preferred part in that size
    b.r("1M", "VBAT", "NVBUS")
    # USB into SYS, with priority: detect, delayed turn-on
    b.pfet("QU_G", "SYS", "VBUS_IN")
    b.r("1k", "SYS", "QU_G")  # off within microseconds, before the battery switch closes (tools/sim_switchover.py)
    b.dual_nfet("USB_OK", "NVBUS", "GND", "USB_DLY", "QU_G", "GND")
    # 3.6 V: a host inside the USB limits (4.0 V at the connector at 3 A) never reads as absent
    b.supervisor("TPS3840PL36", "VBUS_IN", "USB_OK")
    b.r("2.2M", "USB_OK", "USB_DLY")
    b.c("22n", "USB_DLY")
    b.schottky("USB_DLY", "USB_OK")
    b.r("100k", "VBUS_IN", "GND")
    b.c("100n", "VBUS_IN")
    b.r("10k", "USB_OK", "USB_PRESENT")  # 5.5k source: pulls an RP2350-E9 pad low
    b.r("15k", "USB_PRESENT", "GND")  # 2.3 V at the Pico with VBUS at 3.8 V, 3.3 V at 5.5 V
    # AUX_5V from the chain (reserved for a Qi module): fuse and Schottky, both unfitted (robustness review 7; user,
    # 2026-11-14). The diode keeps the host from charging a pack over a bridged seam pin; it does not keep a pack
    # off VBUS_IN, so the values are chosen in the Qi session. Was one unfitted 0R.
    b.dnp.add(b.part("F", "Device:Fuse", "DNP (Qi)", "Fuse:Fuse_1206_3216Metric", (8, 18), {1: "AUX_5V", 2: "AUX_F"},
                     {"MPN": "not fitted: chip fuse 1206, chosen with the Qi module"}))
    b.dnp.add(b.part("D", "Device:D_Schottky", "DNP (Qi)", "Diode_SMD:D_SOD-123F", (10, 18), {2: "AUX_F", 1: "VBUS_IN"},
                     {"MPN": "not fitted: Schottky SOD-123F, 20 V, chosen with the Qi module"}))
    b.row(2)
    b.group = "conv"
    # SYS bulk and the 5 V buck-boost (TPS552892, datasheet section 8.2: 400 kHz, 4.7 uH, PFM at light load)
    for _ in range(4):
        b.c("47u", "SYS", fp=FP_C1210)
    b.c("10u", "SYS")
    b.c("100n", "SYS")
    b.bulk("SYS")  # carries the hub over the USB-to-battery hand-over
    b.part("U", "keyboard:TPS552892RYQ", "TPS552892", "keyboard:TI_VQFN-HR-21_5x3mm_RYQ0021A", (40, 24),
           {7: "SYS", 1: "CONV_EN", 2: "GND", 5: "GND", 6: "FSW", 21: None, 18: "VCC5", 20: "BOOT1", 8: "L1",
            11: "+5V", 12: "+5V", 13: "+5V", 14: "FB", 15: "COMP", 16: None, 3: None, 4: None, 19: "BOOT2", 10: "L2",
            17: "GND", 9: "GND"}, {"MPN": "TI TPS552892QWRYQRQ1 (Q1 of TPS552892RYQR, same land pattern; JLC stock)"})
    b.part("L", "Device:L", "4.7u", "Inductor_SMD:L_Coilcraft_XAL7070-XXX", (10, 22), {1: "L1", 2: "L2"},
           {"MPN": "Coilcraft XAL7070-472ME (Isat 15 A, 14.3 mOhm)"})
    # EN/UVLO: on above about 3.5 V, off below about 2.95 V (5 uA hysteresis current in the 100k), so the converter
    # never runs under its 3.0 V minimum when a pack sags
    # (cost session A: 27k + 27k, JLC basic values, in place of 54.9k: on above 3.54 V, off below 3.04 V)
    b.r("100k", "SYS", "CONV_EN")
    b.r("27k", "CONV_EN", "CONV_EN_M")
    b.r("27k", "CONV_EN_M", "GND")
    # Overvoltage on +5V (robustness review 1; user, 2026-11-14): with the FB divider broken (100k open, 31.6k
    # bridged) the converter runs up to its own 23.5 V limit. TPS3700 on SYS: INB- over 0.4 V (133k / 10k: 5.72 V,
    # 5.55-5.89 V with tolerances) pulls CONV_EN low through OUTB within about 30 us; the rail then saw-tooths
    # under about 6.7 V (TPS25810: 7 V absolute) instead. INA+ to GND, OUTA unused.
    b.group = "ovp"
    b.part("U", "keyboard:TPS3700DDC", "TPS3700", "Package_TO_SOT_SMD:TSOT-23-6", (30, 16),
           {5: "SYS", 2: "GND", 3: "GND", 4: "OV_SNS", 1: None, 6: "CONV_EN"}, {"MPN": "TI TPS3700DDCR"})
    b.r("200k", "+5V", "OV_SNS")  # 0.4 V x (1 + 200k / 15k) = 5.73 V (basic values; was 133k / 10k, 5.72 V)
    b.r("15k", "OV_SNS", "GND")
    b.c("100n", "SYS")
    b.group = "conv"
    b.r("49.9k", "FSW", "GND")  # 400 kHz
    b.c("100n", "BOOT1", "L1")
    b.c("100n", "BOOT2", "L2")
    b.c("22u", "VCC5", fp=FP_C1210)  # more than 4.7 uF asked for, after DC bias
    b.c("1u", "VCC5", fp=FP_C0603)  # right at pins 17 / 18 (user, 2026-11-14: the 1210 cannot sit nearer than 2.4 mm)
    b.r("150k", "+5V", "FB")  # 1.2 V x (1 + 150k / 47k) = 5.03 V (basic values; was 100k / 31.6k, 5.00 V)
    b.r("47k", "FB", "GND")
    # 15k (user, options UI, 2026-11-24; was 12k): tools/sim_conv.py: crossover 3.5-7.1 kHz, phase margin 70-72 deg,
    # gain margin 11.1 dB at 3.04 V in / 3.5 A; a 3 A load dump overshoots about 70 mV less than with 12k
    b.r("15k", "COMP", "COMP_C")
    b.c("22n", "COMP_C")  # basic value (was 15n): zero at 480 Hz with the 15k
    b.c("470p", "COMP")
    for _ in range(3):
        b.c("22u", "+5V", fp=FP_C1210)
    b.c("100n", "+5V")
    b.bulk("+5V")  # the TPS25810 asks for 120 uF or more on its input
    b.row(2)
    b.group = "test"
    for net in TEST_NETS:
        b.part("TP", "Connector:TestPoint", net, FP_TP, (16, 16), {1: net}, {"MPN": "no part: bare 1.5 mm test pad"})
    build_host(b)
    for net in ("GND", "SYS", "+3V3", "VBAT", "VBUS_CONN"):
        b.flag(net)
    w, h = b.finish(
        "Hub connector layer (spec sections 1, 3, 3a). J1 = frozen stack connector to the core layer; +3V3 comes from the Pico.\n"
        "Module ports A-C: hub column of the wire plan (SCK on TX+, its return on TX-, MOSI on RX+, MISO on RX-, CS on D+, INT on D-, LED data on SBU).\n"
        "TPS25810 per port: CHG high, CHG_HI 100k to +5V = 3 A advertised, 3.4 A limit (fit the DNP 0R to GND for 1.5 A / 1.7 A); UFP low = sink attached (DET).\n"
        "74LVC125A per port: SCK, MOSI and the MISO return are enabled only while that port's CS is low; the CS output only while DET is low,\n"
        "so an empty or unpowered port, or a phone that never answers, sees no SPI. CS idles high through 10k. One 74AHCT125 shifts LED data to 5 V.\n"
        "Pack inputs 1 (next to the hub) to 5 (lowest module): SMF4L9.0CA, then a PMEG045T050EPD Schottky onto VBAT (cost session A, 2026-11-15): plain diode-OR,\n"
        "the fullest pack carries the load and the packs drain together. 0.29 V at 0.1 A, 0.41 V at 2.5 A (about 1 W: copper under the cathode tab), 0.47 V at 5 A.\n"
        "A pack put in reversed is blocked by its diode (13 V against 45 V). No priority stage, no supervisors, no bleeders (tools/sim_switchover.py input=pmeg045t050).\n"
        "UVLO, battery switch, USB switch, delay: rev 8.1 values (TPS3840PL40, 10k / 1u, 1M, 4.7M, 2.2M / 22n), except:\n"
        f"UVLO hysteresis {UVLO_RH} from PWR_SW_A to UVLO_VDD: off below about 4.3 V at the pack, on again only above about 4.7 V,\n"
        "and only 0.6 s later (1u on CT: a cut-off under load is a full power-down, the firmware starts again with the LEDs off).\n"
        "Pack divider fixed 3.3k / 1.65k (1/3) from SENSE_K, 1 mA: holds empty inputs down on USB (Schottky leakage) up to about 60 C.\n"
        "Host port J2: TPS25942A eFuse, off above 5.71 V (62k / 13k), limit 3.56 A (12k + 13k), lockout 2.3 V, retries about 128 ms after a thermal shutdown;\n"
        "FLT to GP22 (stack pin 39), low on overvoltage, thermal shutdown or reverse current. CC1 / CC2: 5.1k Rd and TVS2200 each, 100k in series to the Pico.\n"
        "USBLC6-2SC6 pin 5 is on VBUS_IN, never on the receptacle's VBUS.\n"
        "USB detect TPS3840PL36 (a host sagging to 4.0 V at 3 A stays 'present'), 1k on the USB switch gate (break before make), 220u on SYS (tools/sim_switchover.py).\n"
        "TPS552892 makes +5V from SYS on USB and on battery (3.5 A on USB or several packs; one pack gives about 8-10 W): MODE low = PFM at light load,\n"
        "400 kHz (49.9k), FB 100k / 31.6k, EN/UVLO 100k / 54.9k (on above 3.5 V, off below 2.95 V),\n"
        "ISP = ISN = VOUT (no output current limit; the ports have their own), EXTVCC and CDC open (internal VCC, no cable compensation), DITH/SYNC to GND.\n"
        "Layout (M2): AGND (pin 17) and PGND (pin 9) join only at the VCC capacitor; boot capacitors at the pins; FB and COMP away from L1 / L2.\n"
        "TPS3700 on +5V: over about 5.7 V (133k / 10k) it holds CONV_EN low, so a broken FB divider cannot take +5V to the converter's 23.5 V limit.\n"
        "Unfitted fuse + Schottky from AUX_5V to VBUS_IN: reserved for a later Qi module. TP1-TP8: bare test pads (SYS, VBAT, VBUS_IN, +5V, +3V3, CONV_EN, PWR_SW_A, GND).")
    return b, w, h


# ---- battery module ----------------------------------------------------------------------------------------

def build_battery():
    b = Board(120)
    b.part("BT", "Device:Battery", "4xAA NiMH", "keyboard:BatteryHolder_MPD_BC4AAPC_4xAA", (20, 22), {1: "CELL+", 2: "GND"}, {"MPN": "MPD BC4AAPC"})
    # 5 A hold (4.2 A at 40 C, 3.3 A at 60 C), 10 A trip, 25 mOhm max: one pack feeds a 3 A port (user, 2026-11-13)
    b.part("F", "Device:Polyfuse", "MF-LSMF500/16X", "Fuse:Fuse_2920_7451Metric_Pad2.10x5.45mm_HandSolder", (12, 22),
           {1: "CELL+", 2: "PACK1"}, {"MPN": "Bourns MF-LSMF500/16X-2"})
    # up: own pack on PACK1, packs from below shifted by one; down: what the modules below deliver
    up = dict(CHAIN)
    down = {p: {"PACK1": "PACK2", "PACK2": "PACK3", "PACK3": "PACK4", "PACK4": "PACK5", "PACK5": None}.get(n, n)
            for p, n in CHAIN.items()}
    b.part("J", "Connector_Generic:Conn_02x08_Odd_Even", "CHAIN UP (pogo pins)",
           "Connector_PinHeader_2.54mm:PinHeader_2x08_P2.54mm_Vertical", (40, 24), up,
           {"MPN": "Samtec DW-08-09-T-D-496 riser to the cap board (Preci-Dip 813-S1-016-10-017101 spring pins)"})
    b.part("J", "Connector_Generic:Conn_02x08_Odd_Even", "CHAIN DOWN (target pads)",
           FP_TARGET, (40, 24), down, {"MPN": MPN_TARGET})
    b.flag("GND")
    w, h = b.finish(
        "AA battery module (spec section 3): passive. 4 x AA NiMH in series (alkaline tolerated), one PTC in the pack lead.\n"
        "Line shift: this module's pack leaves upwards on PACK1; PACK1-PACK4 arriving from the modules below leave as PACK2-PACK5;\n"
        "a sixth module's pack ends here. So the hub input number is the module's position counted from the hub, 5 = lowest.\n"
        "Chain 2x8 is reversal-safe (pin k meets pin 17-k). GND and AUX_5V pass straight through. Holder footprint (BC4AAPC) at M2.")
    return b, w, h


# ---- cap board of the chain seam --------------------------------------------------------------------------

def build_cap():
    """Small board on top of each battery module's riser: riser pin n to spring pin n, nothing else."""
    b = Board(120)
    line = {p: f"LINE{p}" for p in CHAIN}
    b.part("J", "Connector_Generic:Conn_02x08_Odd_Even", "RISER (from the battery board)",
           "Connector_PinHeader_2.54mm:PinHeader_2x08_P2.54mm_Vertical", (40, 24), line,
           {"MPN": "upper end of the Samtec DW-08-09-T-D-496 on the battery board, soldered"})
    b.part("J", "Connector_Generic:Conn_02x08_Odd_Even", "SPRING PINS (to the board above)",
           "Connector_PinHeader_2.54mm:PinHeader_2x08_P2.54mm_Vertical", (40, 24), line,
           {"MPN": "Preci-Dip 813-S1-016-10-017101 spring-pin strip (7.5 mm, tails 0.8 mm)"})
    w, h = b.finish(
        "Cap board of the battery chain seam (spec section 3a): sits on the riser of a battery board and carries the spring-pin\n"
        "strip that presses on the target pads of the board above. Pin n to pin n, 16 lines, no parts. Nets are numbered by\n"
        "pin (LINE1-LINE16), not by pack: the two pins of a pack line are joined on the battery board and the connector layer.")
    return b, w, h


# ---- generate and verify ---------------------------------------------------------------------------------

BOARDS = {"hub-core": ("Hub core layer", build_core), "hub-conn": ("Hub connector layer", build_conn),
          "battery": ("AA battery module", build_battery), "chain-cap": ("Chain seam cap board", build_cap)}


def table_nets(b):
    nets = {}
    for ref, _lib, _val, _fp, _pos, pins, _props in b.parts:
        for pin, net in pins.items():
            if net not in (None, "-"):
                nets.setdefault(net, []).append(f"{ref}.{pin}")
    return nets


def generate(name, title, b, w, h):
    path = HW / name / f"{name}.kicad_sch"
    schlib.build(name, title, 0, b.parts, b.flags, b.notes, paper=paper_for(w, h)).save(str(path))
    schlib.post_process(path, b.dnp, {}, {})
    normalise_uuids(path, {str(uuid.uuid5(uuid.NAMESPACE_URL, f"keyboard/{name}/{p[0]}")) for p in b.parts})
    schlib.to_current_format(path)
    print("wrote", path)


def cross_checks(boards):
    """Design rules that span boards or tables; returns a list of error strings."""
    err = []
    core, cn, bat = (table_nets(boards[n]) for n in ("hub-core", "hub-conn", "battery"))
    # every stack net is used on the core; on the connector layer all but the reserved ones
    for pin, net in STACK.items():
        if f"J1.{pin}" not in core.get(net, []):
            err.append(f"core J1.{pin} is not {net}")
        if net not in STACK_RESERVED and f"J1.{pin}" not in cn.get(net, []):
            err.append(f"conn J1.{pin} is not {net}")
    # every Pico GPIO net reaches the stack
    for g, net in PICO_GPIO.items():
        if net not in STACK.values():
            err.append(f"GP{g} {net} is not on the stack connector")
    if len(set(PICO_GPIO.values())) != len(PICO_GPIO):
        err.append("a net is on two Pico pins")
    # chain: reversal-safe, and a module's down side is its up side shifted by one
    for p, n in CHAIN.items():
        if CHAIN[17 - p] != n:
            err.append(f"chain pin {p} is not mirrored")
    for k in range(1, 5):
        up = sorted(x for x in bat[f"PACK{k + 1}"] if x.startswith("J1."))
        down = sorted(x.replace("J2.", "J1.") for x in bat[f"PACK{k + 1}"] if x.startswith("J2."))
        want = sorted(f"J1.{p}" for p, n in CHAIN.items() if n == f"PACK{k}")
        if down != want:
            err.append(f"battery: PACK{k} from below does not leave as PACK{k + 1} ({down} / {up})")
    # hub receptacles follow the wire plan; module side (sch_keys.RECEPTACLE) is the cable-crossed counterpart
    import sch_keys
    cross = {"A2": "B11", "B2": "A11", "A3": "B10", "B3": "A10", "B11": "A2", "A11": "B2", "B10": "A3", "A10": "B3"}
    mod = {pin: net for net, pins in sch_keys.RECEPTACLE.items() for pin in pins}
    hub = {pin: net for net, pins in RECEPTACLE_HUB.items() for pin in pins}
    same = {"SCK_{p}": "SCK", "MOSI_{p}": "MOSI", "MISO_{p}": "MISO_CONN", "GND": "GND"}
    for hp, mp in cross.items():
        if same.get(hub[hp]) != mod[mp]:
            err.append(f"wire plan: hub {hp} {hub[hp]} meets module {mp} {mod[mp]}")
    return err


# ---- hub pin map as data for the firmware ----------------------------------------------------------------

PINMAP = schlib.ROOT / "firmware" / "hub-pinmap.json"
# what the firmware needs to know about each net: direction seen from the Pico, active level, state at reset
SIGNALS = {
    "EN": ("out", "high", "port power on; 10k pull-down, off at reset"),
    "DET": ("in", "low", "sink (Rd) attached and VBUS on; 10k pull-up"),
    "INT": ("in", "low", "module's open-drain interrupt; pull-up is on the module, enable the internal pull-up while DET is low"),
    "CS": ("out", "low", "expander chip select; 10k pull-up; reaches the cable only while DET is low"),
    "LED": ("out", "data", "SK6812 data, shifted to 5 V; 100k pull-down, keep low while the module's LED rail is off"),
    "MISO": ("in", "spi0", "SPI0 RX; 100k pull-up"), "SCK": ("out", "spi0", "SPI0 SCK"),
    "MOSI": ("out", "spi0", "SPI0 TX"),
    "PORT_FLT": ("in", "low", "a port is in current limit or too hot (wired-OR); 10k pull-up"),
    "USB_PRESENT": ("in", "high", "host VBUS present (above about 3.8 V); 10k / 15k divider, no pull needed"),
    "GP22": ("in", "low", "host port fault (TPS25942A FLT): overvoltage, thermal shutdown or reverse current; 10k pull-up, high with no host"),
    "CC1_SENSE": ("adc", "analog", "host CC1 through 100k / 10n; Rp level gives the current cap"),
    "CC2_SENSE": ("adc", "analog", "host CC2 through 100k / 10n"),
    "VBAT_SENSE": ("adc", "analog", "highest pack (less a Schottky drop) x 1/3, fixed 3.3k / 1.65k + 100n: pack terminal = 3 x reading + about 0.30 V (BAT54C at 1 mA); on USB with no pack it is not 0: empty inputs float up on Schottky leakage (pin volts about 0.04 V at 25 C, 0.12 V at 40 C, 0.44 V at 60 C typ.; worst case 0.39 V at 40 C, 1.1 V at 60 C, near a real pack's reading above 70 C: tools/sim_switchover.py leak)"),
    "SDA": ("i2c", "i2c0", "UART0 TX to the radio pod on the bay header: no I2C0 with a pod fitted; without one, expansion (holes); 4.7k pull-up"),
    "SCL": ("i2c", "i2c0", "UART0 RX from the radio pod on the bay header: no I2C0 with a pod fitted; without one, expansion (holes); 4.7k pull-up"),
}


def pinmap():
    import sch_keys
    gpio = {}
    for g, net in sorted(PICO_GPIO.items()):
        base, _, port = net.partition("_") if net.split("_")[-1] in PORTS and net.count("_") == 1 else (net, "", "")
        kind, active, note = SIGNALS[base]
        gpio[f"GP{g}"] = {"gpio": g, "net": net, "kind": kind, "active": active, "note": note,
                          **({"port": port} if port else {})}
    ports = {p: {base.lower(): g for g, net in PICO_GPIO.items() for base in ("EN", "DET", "INT", "CS", "LED")
                 if net == f"{base}_{p}"} for p in PORTS}
    spi = {k.lower(): g for g, net in PICO_GPIO.items() for k in ("SCK", "MOSI", "MISO") if net == k}
    return {"_": "Generated by tools/sch_hub.py from its tables; do not edit. Spec: plans/keyboard.md section 3a.",
            "board": "Raspberry Pi Pico 2 W", "spi": {"bus": 0, **spi}, "ports": ports, "gpio": gpio,
            "adc": {"vbat_ratio": 3, "vref": 3.3},
            "expander_address": {name: [addr for _ref, addr, _roles in spec["chips"]]
                                 for name, spec in sch_keys.SPEC.items()}}


def pinmap_text():
    return json.dumps(pinmap(), indent=2) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="only verify the schematics on disk")
    ap.add_argument("--only", help="generate this board only (the others are verified)")
    args = ap.parse_args()
    built = {}
    for name, (title, fn) in BOARDS.items():
        b, w, h = fn()
        built[name] = b
        if not args.verify and args.only in (None, name):
            generate(name, title, b, w, h)
        print(f"{name}: {len(b.parts)} parts")
        schlib.check_netlist(HW / name / f"{name}.kicad_sch", table_nets(b))
        comps, _, _ = read_netlist(HW / name / f"{name}.kicad_sch")
        if set(comps) != {p[0] for p in b.parts}:
            sys.exit(f"{name}: parts on the sheet differ from the table")
    if not args.verify and not args.only:
        PINMAP.write_text(pinmap_text())
        print("wrote", PINMAP)
    err = cross_checks(built)
    if not PINMAP.exists() or PINMAP.read_text() != pinmap_text():
        err.append(f"{PINMAP.name} differs from the tables (run tools/sch_hub.py)")
    for e in err:
        print("FAIL", e)
    print(f"cross checks: {len(err)} failed")
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
