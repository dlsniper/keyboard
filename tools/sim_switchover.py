#!/usr/bin/env python3
"""USB / battery switchover simulation (hub-conn power path, spec section 3a), ngspice.

Run: python3 tools/sim_switchover.py [uvlo|leak|all] [name=value ...]   (decks go to build/sim/; names as in P below,
     e.g. vit=4.3 rqu=10e3 csys=160e-6 for the values before M1 task 5; rh=1e12 = no UVLO hysteresis, uvlo=0 = no UVLO)
     no mode: the switchover cases; uvlo: the UVLO start / cut-off / restart cases; leak: empty pack inputs on USB

Netlist mirrors tools/sch_hub.py build_conn():
  pack -> Schottky -> VBAT -> QB (P-FET, source VBAT, body diode SYS -> VBAT) -> SYS; gate: RQB_G to VBAT, pulled low while NVBUS is high
  VBUS_IN -> QU (P-FET, source SYS, body diode VBUS_IN -> SYS) -> SYS; gate: RQU_G to SYS, pulled low by USB_DLY
  USB_OK = supervisor on VBUS_IN (falls at VIT-, rises 0.2 V higher; 15 us detect delay)
  NVBUS = RNV to VBAT, low while USB_OK; USB_DLY = RDLY / CDLY from USB_OK, Schottky back for a fast discharge
  SYS bulk CSYS (4 x 47 uF ceramic with the DC bias taken off + 220 uF polymer); load = the buck-boost: constant power, 9 A input limit,
  off below 2.95 V and back on above 3.5 V (TPS552892 EN/UVLO divider 100k / 54.9k).
Models from datasheet numbers: CSD25402Q3A 12 mOhm, Vth 0.9 V, Ciss 1.8 nF, body diode; DMN63D8LDW Vth 1 V;
TPS3840 tP_HL 15 us typ. Pack: source + 0.5 Ohm; USB: source + cable/port resistance.
Pack input (name=value input=...; models in tools/sim_priority.py INPUTS): pmeg045t050 = the Schottky on the board
since cost session A (2026-11-15), always in the pack path. input=lm74610 gives the stage before it: left out when
awake (8 mOhm); after a time on USB it had lost its charge-pump voltage, so for the first 25-140 ms after a
hand-over the pack current ran through the ideal-diode FET's body diode: its "body diode" cases add that drop.
UVLO (review, 2026-11-21): the pack terminal (behind the PTC, before its Schottky) -> BAT54C -> SENSE_K, which carries the
fixed 3.3k / 1.65k pack divider and 10k / 1u to UVLO_VDD; TPS3840PL40 on UVLO_VDD (falls at 4.0 V, rises 0.2 V higher,
50 us delay going low, tct = 0.62 s going high (1u on CT; tct=0 = no capacitor), push-pull output PWR_SW_A = UVLO_VDD or 0) and RH from PWR_SW_A back to UVLO_VDD (hysteresis);
PWR_SW_A gates the battery switch together with NVBUS. BAT54C: 0.24 V at 0.1 mA, 0.30 V at 1 mA (Diodes BAT54 graph, 25 C).
Left out: the host eFuse TPS25942A (blocks reverse current, 42 mOhm typ / 58 max: not in RU, so USB is 0.04-0.06 Ohm
optimistic; the "into the host" figure is the case without it), its current limit, the converter's soft start, cable inductance.
"""
import os
import subprocess
import sys

from sim_priority import INPUTS

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build", "sim")
# values on the schematic (tools/sch_hub.py); keep in step
P = dict(csys=380e-6, vit=3.6, rqu=1e3, rnv=1e6, rqb=1e6, rdly=2.2e6, cdly=22e-9, cvbus=1.2e-6, input="pmeg045t050",
         uvlo=1, rh=270e3, vituv=4.0, hysuv=0.2, rdt=3.3e3, rdb=1.65e3, rpack=0.5, tct=0.62)


def deck(name, vbat, vusb, rusb, plug, power, tend, p):
    """plug: PWL points (t, 0/1) for the host cable; vbat 0 = no pack, a number = a pack of that voltage from 1 ms on
    (with the UVLO modelled: 5 V until 40 ms, falling to it by 70 ms, so the UVLO is on as it is for a pack that ran down while
    in use), or a list of PWL points (t, V) for the pack's own voltage."""
    pwl = " ".join(f"{t} {v}" for t, v in plug)
    rp = p["rpack"]
    if isinstance(vbat, list):
        vsrc = "PWL(" + " ".join(f"{t} {v}" for t, v in vbat) + ")"
    elif p["uvlo"] and vbat:
        vsrc = f"PWL(0 0 0.001 {max(vbat, 5.0)} 0.04 {max(vbat, 5.0)} 0.07 {vbat} 100 {vbat})"
    else:
        vsrc = f"PWL(0 0 0.001 {vbat} 100 {vbat})"
    term = "vbx" if p.get("bodydiode") or p["input"] != "lm74610" else "vbat"
    swa = "/(1+exp(-(V(swa)-1.0)/0.04))" if p["uvlo"] else ""
    L = [f"* {name}", ".options reltol=1e-4 abstol=1e-10 vntol=1e-6 method=gear",
         ".model DBODY D(Is=1e-11 N=1 Rs=0.02)", ".model DSCH D(Is=2e-7 N=1.05 Rs=5)",
         ".model PRES SW(vt=0.5 vh=0.1 ron=0.001 roff=1e9)",
         f".model SUP SW(vt={p['vit'] + 0.1} vh=0.1 ron=1 roff=1e9)", ".model HALF SW(vt=0.5 vh=0.05 ron=1 roff=1e9)",
         ".model UV SW(vt=3.22 vh=0.27 ron=1 roff=1e9)", "VONE one 0 1",
         f"VB vb0 0 {vsrc}", f".model DIN {INPUTS[p['input']][0]}",
         # pack input stage: the LM74610 awake is left out (8 mOhm), asleep it is the FET's body diode; a Schottky is always there
         *([f"RB vb0 vbx {rp if vbat else 1e9}", "DLM vbx vbat " + ("DBODY" if p.get("bodydiode") else "DIN")]
           if p.get("bodydiode") or p["input"] != "lm74610" else [f"RB vb0 vbat {rp if vbat else 1e9}"]),
         # UVLO: BAT54C from the pack terminal, the fixed pack divider, 10k / 1u, TPS3840PL40 with its 50 us delay, RH
         ".model DB54 D(Is=8.8e-9 N=1 Rs=2)", f"DSK {term} sk DB54", f"RDT sk vs {p['rdt']}", f"RDB vs 0 {p['rdb']}",
         "CVS vs 0 100n", "R10 sk uvd 10k", "CUV uvd 0 1u", "RIDD uvd 0 10Meg",
         f".model SUPUV SW(vt={p['vituv'] + p['hysuv'] / 2} vh={p['hysuv'] / 2} ron=1 roff=1e9)",
         "SUVL one ust uvd 0 SUPUV", "RUST ust 0 1k", f"RUD ust ustd {max(p['tct'] / 0.693 / 50e-9, 1e3):g}", "CUD ustd 0 50n",
         ".model LOW SW(vt=-0.5 vh=0.05 ron=1k roff=1e12)", "SUDF ustd 0 0 ust LOW", "SUV3 one ust2 ustd 0 HALF",
         "RUST2 ust2 0 1k", "BSWA swai 0 V = V(ust2)*V(uvd)", "RSWA swai swa 100", f"RH swa uvd {p['rh']}", "RSWB swa 0 4.7Meg",
         "CVBAT vbat 0 100n", "RVBAT vbat 0 10Meg",
         f"VU vu0 0 {vusb}", f"VPL pl 0 PWL({pwl})", "SU vu0 vu1 pl 0 PRES", f"RU vu1 vbus {rusb}",
         f"CVBUS vbus 0 {p['cvbus']}", "RVBUS vbus 0 100k",
         # USB switch QU
         "BQU vbus sys I = V(vbus,sys)/0.012/(1+exp(-(V(sys,qug)-0.9)/0.04))", "DQU vbus sys DBODY",
         "CGU sys qug 1.8n", f"RGU sys qug {p['rqu']}",
         "BNU qug 0 I = V(qug)/5/(1+exp(-(V(dly)-1.0)/0.04))",
         # battery switch QB (power switch closed, UVLO good)
         "BQB vbat sys I = V(vbat,sys)/0.012/(1+exp(-(V(vbat,qbg)-0.9)/0.04))", "DQB sys vbat DBODY",
         "CGB vbat qbg 1.8n", f"RGB vbat qbg {p['rqb']}",
         f"BNB qbg 0 I = V(qbg)/10/(1+exp(-(V(nvbus)-1.0)/0.04)){swa}",
         f"RNV vbat nvbus {p['rnv']}", "CNV nvbus 0 60p",
         "BNV nvbus 0 I = V(nvbus)/5/(1+exp(-(V(ok)-1.0)/0.04))",
         # supervisor with its detect delay
         "SS one st vbus 0 SUP", "RST st 0 1k", "RD st std 1k", "CD std 0 20n", "SS2 one st2 std 0 HALF", "RST2 st2 0 1k",
         "BOK oki 0 V = V(st2)*V(vbus)", "ROK oki ok 50",
         f"RDL ok dly {p['rdly']}", f"CDL dly 0 {p['cdly']}", "DDL dly ok DSCH",
         f"CSYS sys 0 {p['csys']}", "RSYS sys 0 1Meg",
         "SUV one uv sys 0 UV", "RUV uv 0 1k",
         f"VPW pw 0 PWL({' '.join(f'{t} {v}' for t, v in power)})",
         "BLOAD sys 0 I = V(uv) > 0.5 ? min(V(pw)/max(V(sys),1), 9) : 0",
         ".control", f"tran 2u {tend} uic", "set wr_singlescale", "set wr_vecnames",
         f"wrdata {OUT}/{name}.dat sys vbus vbat ok qug qbg uv i(VB) i(VU) {term} sk uvd swa vs", ".endc", ".end"]
    return "\n".join(L) + "\n"


def run(name, **kw):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{name}.cir")
    open(path, "w").write(deck(name, **kw))
    r = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True, timeout=300)
    dat = os.path.join(OUT, f"{name}.dat")
    if r.returncode or not os.path.exists(dat):
        sys.exit(f"{name}: ngspice failed\n{r.stdout[-800:]}{r.stderr[-800:]}")
    lines = open(dat).read().splitlines()
    hdr = lines[0].split()
    rows = [[float(x) for x in ln.split()] for ln in lines[1:] if ln.strip()]
    os.remove(dat)
    return hdr, rows


def report(label, hdr, rows, t0):
    k = {n: hdr.index(n) for n in hdr}
    after = [r for r in rows if r[0] >= t0]
    sys_min = min(after, key=lambda r: r[k["sys"]])
    ok = [r[k["ok"]] > 2 for r in after]
    toggles = sum(1 for a, b in zip(ok, ok[1:]) if a != b)
    uvlo = any(r[k["uv"]] < 0.5 for r in after)
    # both switches on at once: QU gate more than 0.9 V below SYS and QB gate more than 0.9 V below VBAT
    both = sum(b[0] - a[0] for a, b in zip(after, after[1:])
               if a[k["sys"]] - a[k["qug"]] > 0.9 and a[k["vbat"]] - a[k["qbg"]] > 0.9)
    back = max(r[k["i(VU)"]] for r in after)  # positive = current pushed back into the host
    end = after[-1]
    hub_off = [b[0] for a, b in zip(after, after[1:]) if a[k["swa"]] > 1 >= b[k["swa"]]]
    print(f"  {label}: {'PACK UVLO OFF at +%.1f ms; ' % ((hub_off[0] - t0) * 1e3) if hub_off else ''}min SYS {sys_min[k['sys']]:.2f} V at +{(sys_min[0] - t0) * 1e3:.2f} ms; "
          f"converter UVLO {'HIT' if uvlo else 'no'}; USB_OK edges {toggles}; both switches on {both * 1e6:.0f} us; "
          f"end SYS {end[k['sys']]:.2f} V, pack {-end[k['i(VB)']]:.2f} A, USB {-end[k['i(VU)']]:.2f} A"
          + (f"; peak current into the host {back:.2f} A" if back > 0.05 else ""))


def cases(p):
    D = 1.3 * p["tct"] if p["uvlo"] else 0     # the pack UVLO lets the battery switch go only tct after the pack is there
    T = D + 0.1
    step = lambda pw: [(0, 0.6), (D + 0.05, 0.6), (D + 0.0501, pw), (9, pw)]  # the hub starts with the LEDs off
    # one pack (0.5 Ohm with its path) cannot give more than about 13 W; 16 W is "LEDs at full power when the cable is pulled"
    for vbat in (4.4, 5.2, 6.3):
        for pw in (0.6, 6.0, 10.0, 16.0):
            h, r = run("unplug", vbat=vbat, vusb=5.0, rusb=0.15, plug=[(0, 1), (T, 1), (T + 1e-5, 0), (9, 0)],
                       power=step(pw), tend=T + 0.05, p=p)
            report(f"unplug USB, pack {vbat} V, {pw} W in", h, r, T)
            if pw in (6.0, 10.0) and p["input"] == "lm74610":
                h, r = run("unplug_bd", vbat=vbat, vusb=5.0, rusb=0.15, plug=[(0, 1), (T, 1), (T + 1e-5, 0), (9, 0)],
                           power=step(pw), tend=T + 0.05, p={**p, "bodydiode": 1})
                report(f"  same, pack on the body diode", h, r, T)
    for vbat in (4.4, 5.2, 6.3):
        for pw in (0.6, 10.0):
            h, r = run("plug", vbat=vbat, vusb=5.0, rusb=0.15, plug=[(0, 0), (T, 0), (T + 1e-5, 1), (9, 1)],
                       power=step(pw), tend=T + 0.1, p=p)
            report(f"plug USB in, pack {vbat} V, {pw} W in", h, r, T)
    # weak host and cable: 4.75 V source, 0.35 Ohm to the hub; does the detect chatter under load?
    for vbat, pw in ((5.2, 6.0), (5.2, 12.0), (0, 6.0), (0, 12.0)):
        h, r = run("sag", vbat=vbat, vusb=4.75, rusb=0.35, plug=[(0, 1), (9, 1)], power=step(pw), tend=D + 0.3, p=p)
        report(f"weak host 4.75 V / 0.35 Ohm, {'pack ' + str(vbat) + ' V' if vbat else 'no pack'}, {pw} W in", h, r, D + 0.05)


def edges(hdr, rows, name, level=1.0):
    k = hdr.index(name)
    return [(b[0], b[k] > level) for a, b in zip(rows, rows[1:]) if (a[k] > level) != (b[k] > level)]


def uvlo_cases(p):
    """Pack UVLO with its hysteresis: start on a fresh pack, cut-off under load, no restart on the recovered pack."""
    k = None
    print("  -- pack put in, no USB, hub idle (0.6 W): does the hub start? (restart threshold)")
    for v in (4.5, 4.6, 4.65, 4.7, 4.75, 4.8, 5.2, 6.3):
        h, r = run("uvlo_start", vbat=[(0, 0), (0.001, v), (2, v)], vusb=5.0, rusb=0.15, plug=[(0, 0), (2, 0)],
                   power=[(0, 0.6), (2, 0.6)], tend=0.15 + 1.3 * p["tct"], p=p)
        k = {n: h.index(n) for n in h}
        e = edges(h, r, "swa")
        end = r[-1]
        print(f"     pack {v:.2f} V: {'starts at +%.1f ms' % ((e[0][0] - 0.001) * 1e3) if e and e[0][1] else 'stays off'}; "
              f"SENSE_K {end[k['sk']]:.3f} V, UVLO_VDD {end[k['uvd']]:.3f} V, SYS {end[k['sys']]:.2f} V, "
              f"VBAT_SENSE {end[k['vs']]:.3f} V (x3 = {3 * end[k['vs']]:.3f}), edges {len(e)}")
    # a pack running down under load: its own voltage falls 4.9 -> 4.0 V in 3 s (much faster than real, the RC is 10 ms),
    # then stays at 4.0 V for 0.5 s; then a fresh pack's voltage (the user swaps it) comes back to 5.0 V
    for pw in (0.6, 3.0, 6.0):
        prof = [(0, 0), (0.001, 4.9), (0.1, 4.9), (3.1, 4.0), (3.6, 4.0), (4.6, 5.0), (5, 5.0)]
        h, r = run("uvlo_run", vbat=prof, vusb=5.0, rusb=0.15, plug=[(0, 0), (5, 0)],
                   power=[(0, 0.6), (0.05, 0.6), (0.0501, pw), (5, pw)], tend=5.0, p={**p})
        k = {n: h.index(n) for n in h}
        e = edges(h, r, "swa")
        def at(t):
            return min(r, key=lambda x: abs(x[0] - t))
        desc = []
        for t, on in e:
            row = at(t)
            pack = row[k["vbx"]] if "vbx" in k else row[k["vbat"]]
            src = next(v0 + (v1 - v0) * (t - t0) / (t1 - t0) for (t0, v0), (t1, v1) in zip(prof, prof[1:]) if t0 <= t <= t1)
            desc.append(f"{'ON' if on else 'OFF'} at {t:.3f} s (pack own {src:.2f} V, at its terminal {pack:.2f} V)")
        print(f"  -- pack runs down at {pw} W, rests, then a fresh pack: " + "; ".join(desc) + f" [{len(e)} edges]")


def leak(rdiv=None, vbat=4.4, n=5):
    """Empty pack inputs on USB: VBAT sits one body diode under SYS, each empty input's PMEG045T050EPD leaks from VBAT into
    its PACKn; the BAT54C pass it on to SENSE_K, held down by the pack divider (and 10k + RH + the UVLO output, while off).
    Leakage: typ 7 uA / max 24 uA at 10 V, 25 C (table); Fig. 4 (typ.): about 3 uA at 1 V and 5.5 uA at 5 V at 25 C,
    0.5 mA at 85 C, 1 mA at 100 C: about x2 per 10 C. Model I = I10(T) (Vr / 10 V)^0.3 (1 - exp(-Vr / 26 mV))."""
    import math
    rdiv = rdiv or P["rdt"] + P["rdb"]
    rload = 1 / (1 / rdiv + 1 / (10e3 + P["rh"]))
    print(f"  -- empty pack inputs on USB: {n} x PMEG045T050EPD leaking from VBAT {vbat} V into SENSE_K, "
          f"{rdiv / 1e3:.2f}k divider || {(10e3 + P['rh']) / 1e3:.0f}k (UVLO off): SENSE_K (VBAT_SENSE x3)")
    for tj in (25, 40, 50, 60, 70, 85):
        cells = []
        for grade, i25 in (("typ", 7e-6), ("max", 24e-6)):
            i10 = i25 * 2 ** ((tj - 25) / 10)
            lo, hi = 0.0, vbat
            for _ in range(60):                       # SENSE_K: leakage in = current out through the load
                sk = (lo + hi) / 2
                ib = sk / rload / n                   # per input, through its BAT54C
                vf = 0.0257 * math.log(ib / 8.8e-9 + 1) - 0.002 * (tj - 25) if ib > 0 else 0
                vr = max(vbat - sk - vf, 0)
                il = i10 * (vr / 10) ** 0.3 * (1 - math.exp(-vr / 0.026))
                lo, hi = (sk, hi) if il * n > sk / rload else (lo, sk)
            cells.append(f"{grade} {sk:.2f} V")
        print(f"     Tj {tj:3d} C: " + ", ".join(cells))
    print("     (UVLO restart needs SENSE_K above about 4.36 V; the reading is pack - BAT54C, so a reading under about 1.2 V"
          " on USB is 'no pack' at 25-40 C typ., not in the worst case)")


if __name__ == "__main__":
    p = dict(P)
    mode = "switchover"
    for a in sys.argv[1:]:
        if "=" not in a:
            mode = a
            continue
        k, v = a.split("=")
        p[k] = v if k == "input" else float(v)
    print("== " + ", ".join(f"{k}={v}" if k == "input" else f"{k}={v:g}" for k, v in p.items()))
    if mode in ("switchover", "all"):
        cases(p)
    if mode in ("uvlo", "all"):
        uvlo_cases(p)
    if mode in ("leak", "all"):
        leak()
