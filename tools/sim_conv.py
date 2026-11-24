#!/usr/bin/env python3
"""+5V converter loop simulation (hub-conn, TPS552892, spec section 3a), ngspice, averaged model.

Run: python3 tools/sim_conv.py [ac|step|fb|all] [name=value ...]   (decks go to build/sim/; names as in P below)
  ac:   loop gain (crossover, phase margin, gain margin) over input voltage, load and part tolerances, beside the
        figures of the datasheet's own equations 19-23 (SLVSH28A section 8.2.2.7) for the same case
  step: load steps 0.5 A <-> 3.5 A (1 A/us), large signal: COMP source 60 uA / sink 20 uA, 8 A average current limit
  fb:   pickup on the FB and COMP tracks: the switch node's edges through a stray capacitance, an induced voltage in
        series with the divider; what arrives at COMP, as inductor current

TI publishes only an encrypted PSpice transient model (SLVME05, build/ds/conv3a/model/): PSpice only, not usable here.
The model below is built from the datasheet's numbers (build/ds/conv3a/tps552892.pdf):
  error amplifier: GEA 190 uA/V into COMP (15k + 22n, 470p; 12k until 2026-11-24), VREF 1.2 V, divider 150k / 47k with the FB node's
    stray capacitance; output resistance REA is not in the datasheet (assumed, swept)
  current loop: average inductor current = (V(COMP) - 0.7 V) / RSENSE, RSENSE 0.055 Ohm (equation 19), behind one
    pole at `fi` (the inner loop is internal and undocumented: assumed fSW / 8, swept)
  power stage, boost (VIN < VOUT): output current = IL x (VIN - L dIL/dt - IL x Rloss) / VOUT: the duty cycle the
    inner loop needs for that IL, so the right-half-plane zero and the load pole come out of the circuit
  power stage, buck (VIN > VOUT): output current = IL
  near VIN = VOUT the part alternates one buck and one boost cycle: not modelled; both models are run there
  output: 3 x 22 uF 1210 after DC bias (`cer`), 220 uF polymer with its ESR (`pol`, `esr`), resistive load
Left out: PFM at light load, slope / ripple effects above fSW / 2, soft start, the ports' own switches.
"""
import cmath
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "build", "sim")

P = dict(vin=3.6, iout=3.5, vref=1.2, rup=150e3, rdn=47e3, cfb=3e-12, gm=190e-6, rea=10e6, rc=15e3, cc=22e-9,
         cp=470e-12, rs=0.055, fi=50e3, l=4.7e-6, rloss=0.05, cer=40e-6, rcer=3e-3, pol=220e-6, esr=20e-3,
         cext=0.0, fsw=400e3)


def vout(p):
    return p["vref"] * (1 + p["rup"] / p["rdn"])


def deck(p, kind):
    """kind: 'ac' or 'step'. Mode by vin against vout unless p['mode'] is given."""
    vo = vout(p)
    mode = p.get("mode") or ("boost" if p["vin"] < vo else "buck")
    stage = ("Bout 0 out I = V(ilp) * max({vin} - V(nl), 0) / max(V(out), 1)" if mode == "boost"
             else "Bout 0 out I = V(ilp)").format(**p)
    load = ("Rload out 0 {r}".format(r=vo / p["iout"]) if kind == "ac" else
            "Iload out 0 pwl(0 0.5 20m 0.5 20.003m 3.5 40m 3.5 40.003m 0.5)")
    ext = "Cext out 0 {cext}".format(**p) if p["cext"] else ""
    cf = 1 / (2 * math.pi * 1e3 * p["fi"])
    return """* TPS552892 averaged loop, {mode}, {kind}
Vref ref 0 {vref}
Vinj out outx dc 0 ac 1
Rup outx fb {rup}
Rdn fb 0 {rdn}
Cfb fb 0 {cfb}
Bea 0 comp I = min(max({gm} * (V(ref) - V(fb)), -20u), 60u)
Rea comp 0 {rea}
Bcl comp 0 I = max(V(comp) - 1.3, 0) * 10m - max(0.7 - V(comp), 0) * 10m
Rc comp compc {rc}
Cc compc 0 {cc}
Cp comp 0 {cp}
Bilc ilc 0 V = min(max((V(comp) - 0.7) / {rs}, 0), 8)
Rf ilc ilp 1k
Cf ilp 0 {cf}
Bil 0 nl I = V(ilp)
L1 nl nr {l}
Rl nr 0 {rloss}
{stage}
Ccer out cer1 {cer}
Rcer cer1 0 {rcer}
Cpol out pol1 {pol}
Resr pol1 0 {esr}
{ext}
{load}
.nodeset v(out)={vo} v(comp)=0.9 v(fb)={vref}
""".format(mode=mode, kind=kind, stage=stage, load=load, ext=ext, cf=cf, vo=vo, **{k: v for k, v in p.items() if k != "mode"})


def run(name, text):
    os.makedirs(SIM, exist_ok=True)
    path = os.path.join(SIM, name + ".cir")
    with open(path, "w") as f:
        f.write(text)
    r = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True, cwd=SIM, timeout=300)
    if r.returncode:
        sys.exit("ngspice failed on %s:\n%s" % (path, (r.stdout + r.stderr)[-1500:]))
    return r.stdout


def table(name):
    with open(os.path.join(SIM, name)) as f:
        return [[float(x) for x in ln.split()] for ln in f if ln.strip()]


def margins(fr, t):
    """fr, complex loop gain -> (crossover Hz, phase margin deg, gain margin dB or None)."""
    ph, prev = [], None
    for z in t:
        a = math.degrees(cmath.phase(z))
        if prev is not None:
            while a - prev > 180:
                a -= 360
            while a - prev < -180:
                a += 360
        ph.append(a)
        prev = a
    fc = pm = gmar = None
    for i in range(1, len(fr)):
        m0, m1 = abs(t[i - 1]), abs(t[i])
        if fc is None and m0 >= 1 > m1:
            k = math.log(m0) / math.log(m0 / m1)
            fc = fr[i - 1] * (fr[i] / fr[i - 1]) ** k
            pm = 180 + ph[i - 1] + k * (ph[i] - ph[i - 1])
        if gmar is None and ph[i - 1] > -180 >= ph[i]:
            k = (ph[i - 1] + 180) / (ph[i - 1] - ph[i])
            gmar = -20 * math.log10(m0 * (m1 / m0) ** k)
    return fc, pm, gmar


def loop(p, tag):
    out = "conv_ac_%s.dat" % tag
    run("conv_ac_" + tag, deck(p, "ac") + ".control\nac dec 200 10 2e6\nwrdata %s v(out) v(outx)\n.endc\n.end\n" % out)
    rows = table(out)
    fr = [r[0] for r in rows]
    t = [-complex(r[1], r[2]) / complex(r[4], r[5]) for r in rows]
    return margins(fr, t)


def datasheet(p):
    """Equations 19-23 as printed (boost) or the same without the 1 - D terms and the RHPZ (buck)."""
    vo = vout(p)
    rl = vo / p["iout"]
    boost = p["vin"] < vo
    d1 = p["vin"] / vo if boost else 1.0
    co = p["cer"] + p["pol"] + p["cext"]
    fp = (2 if boost else 1) / (2 * math.pi * rl * co)
    fesr = 1 / (2 * math.pi * p["esr"] * p["pol"])
    frhp = rl * d1 * d1 / (2 * math.pi * p["l"])
    fz = 1 / (2 * math.pi * p["rc"] * p["cc"])
    f1 = 1 / (2 * math.pi * p["rea"] * p["cc"])
    f2 = 1 / (2 * math.pi * p["rc"] * p["cp"])
    fr = [10 * 10 ** (i / 200) for i in range(1061)]
    t = []
    for f in fr:
        s = 1j * f
        gps = rl * d1 / ((2 if boost else 1) * p["rs"]) * (1 + s / fesr) / (1 + s / fp)
        if boost:
            gps *= 1 - s / frhp
        gc = p["gm"] * p["rea"] * p["vref"] / vo * (1 + s / fz) / ((1 + s / f1) * (1 + s / f2))
        t.append(gps * gc)
    return margins(fr, t) + (frhp if boost else None,)


def fmt(x, n=1):
    return "   -" if x is None else ("%.*f" % (n, x))


def ac(p):
    print("Loop gain, COMP %.0fk + %.0fn, %.0fp; VOUT %.2f V; output %.0f uF ceramic + %.0f uF / %.0f mOhm"
          % (p["rc"] / 1e3, p["cc"] * 1e9, p["cp"] * 1e12, vout(p), p["cer"] * 1e6, p["pol"] * 1e6, p["esr"] * 1e3))
    print("%-34s %8s %6s %6s | datasheet eq.: %7s %6s %6s %8s" % ("case", "fc Hz", "PM", "GM dB", "fc Hz", "PM", "GM dB", "RHPZ Hz"))
    worst = None
    n = 0

    def one(label, q):
        nonlocal worst, n
        n += 1
        fc, pm, gmar = loop(q, str(n))
        dfc, dpm, dgm, rh = datasheet(q)
        print("%-34s %8s %6s %6s |                %7s %6s %6s %8s" % (label, fmt(fc, 0), fmt(pm), fmt(gmar), fmt(dfc, 0), fmt(dpm), fmt(dgm), fmt(rh, 0)))
        if pm is not None and (worst is None or pm < worst[0]):
            worst = (pm, label, dict(q))
        return pm, gmar

    for vin in (3.04, 3.6, 4.2, 4.8, 5.3, 6.4):
        for io in (0.5, 1.5, 3.5):
            one("%.2f V in, %.1f A" % (vin, io), dict(p, vin=vin, iout=io))
    for mode in ("boost", "buck"):
        one("5.03 V in as %s, 3.5 A" % mode, dict(p, vin=vout(p) - 1e-3, iout=3.5, mode=mode))
    base = dict(p, vin=3.04, iout=3.5)
    print("Tolerances at 3.04 V in, 3.5 A (the lowest margin above):")
    var = [("polymer ESR 5 mOhm", dict(esr=5e-3)), ("polymer ESR 30 mOhm", dict(esr=30e-3)),
           ("polymer 176 uF", dict(pol=176e-6)), ("ceramic 25 uF", dict(cer=25e-6)), ("ceramic 66 uF", dict(cer=66e-6)),
           ("+150 uF behind the ports", dict(cext=150e-6)), ("GEA +25 %", dict(gm=237e-6)), ("GEA -25 %", dict(gm=143e-6)),
           ("RSENSE -20 %", dict(rs=0.044)), ("RSENSE +20 %", dict(rs=0.066)), ("L 3.76 uH", dict(l=3.76e-6)),
           ("L 5.64 uH", dict(l=5.64e-6)), ("inner pole 25 kHz", dict(fi=25e3)), ("inner pole 100 kHz", dict(fi=100e3)),
           ("REA 2 MOhm", dict(rea=2e6)), ("Rloss 100 mOhm", dict(rloss=0.1)), ("COMP 15n (before)", dict(cc=15e-9)),
           ("COMP 12k (before)", dict(rc=12e3)), ("COMP 18k", dict(rc=18e3)),
           ("all at once: ESR, C, GEA, RSENSE, pole", dict(esr=5e-3, cer=25e-6, gm=237e-6, rs=0.044, fi=25e3, pol=176e-6)),
           ("  same with COMP 12k", dict(esr=5e-3, cer=25e-6, gm=237e-6, rs=0.044, fi=25e3, pol=176e-6, rc=12e3))]
    for label, ch in var:
        one(label, dict(base, **ch))
    print("lowest phase margin: %.1f deg (%s)" % (worst[0], worst[1].strip()))


def step(p):
    """Large signal. Cases: (input V, low current, high current, changed values)."""
    vo = vout(p)
    trip = 0.4 * (1 + 200 / 15) * (1 - 0.031)  # TPS3700 0.4 V, 200k / 15k, earliest: 5.55 V
    print("Load steps in 3 us (current-source load), VOUT %.3f V; overvoltage detector trips at %.2f V at the earliest" % (vo, trip))
    print("%-34s %8s %8s %7s %8s %10s %12s" % ("case", "min V", "max V", "dip mV", "peak mV", "settle ms", "us over trip"))
    low = dict(esr=5e-3, cer=25e-6, pol=176e-6)
    cases = [(3.04, 0.5, 3.5, {}), (3.6, 0.5, 3.5, {}), (4.8, 0.5, 3.5, {}), (6.4, 0.5, 3.5, {}), (3.04, 0.5, 3.5, low),
             (3.04, 0.5, 2.4, {}), (3.04, 0.5, 2.4, low), (3.04, 0.1, 3.5, {}), (3.04, 0.1, 3.5, low), (3.6, 0.1, 3.5, low),
             (4.8, 0.1, 3.5, low)]
    for i, (vin, i0, i1, ch) in enumerate(cases):
        q = dict(p, vin=vin, **ch)
        out = "conv_step_%d.dat" % i
        d = deck(q, "step").replace("pwl(0 0.5 20m 0.5 20.003m 3.5 40m 3.5 40.003m 0.5)",
                                    "pwl(0 %g 20m %g 20.003m %g 40m %g 40.003m %g)" % (i0, i0, i1, i1, i0))
        run("conv_step_%d" % i, d + ".control\ntran 2u 60m 0 2u\nwrdata %s v(out) v(comp) v(ilp)\n.endc\n.end\n" % out)
        rows = [r for r in table(out) if r[0] > 10e-3]
        v = [r[1] for r in rows]
        late = [r[0] for r in rows if 20e-3 < r[0] < 40e-3 and abs(r[1] - vo) > 0.01 * vo]
        settle = (max(late) - 20e-3) * 1e3 if late else 0.0
        over = sum(rows[k][0] - rows[k - 1][0] for k in range(1, len(rows)) if rows[k][1] > trip) * 1e6
        print("%-34s %8.3f %8.3f %7.0f %8.0f %10.2f %12.0f" % ("%.2f V in, %.1f <-> %.1f A%s" % (vin, i0, i1, ", low C" if ch else ""),
              min(v), max(v), (vo - min(v)) * 1e3, (max(v) - vo) * 1e3, settle, over))
    print("low C: polymer 176 uF / 5 mOhm, ceramic 25 uF; settle = back within 1 % after the rising step")


def fb(p):
    """Open loop: the error amplifier with its network, FB from a fixed 5.03 V; the switch node couples in."""
    print("Pickup on FB (%.1f k source, %.0f pF to GND) and COMP, switch node 0 <-> 5 V at 400 kHz, 5 ns edges" %
          (p["rup"] * p["rdn"] / (p["rup"] + p["rdn"]) / 1e3, p["cfb"] * 1e12))
    print("%-30s %10s %12s %14s %16s" % ("stray C to FB / to COMP", "FB peak mV", "COMP p-p uV", "as IL p-p mA", "COMP drift uV/ms"))
    for i, (cmf, cmc, emf) in enumerate([(10e-15, 10e-15, 0), (50e-15, 50e-15, 0), (200e-15, 200e-15, 0), (1e-12, 0, 0),
                                         (0, 0, 1e-3), (50e-15, 50e-15, 1e-3)]):
        out = "conv_fb_%d.dat" % i
        text = """* FB / COMP pickup
Vo o 0 {vo}
Vemf o ox sin(0 {emf} 400k)
Rup ox fb {rup}
Rdn fb 0 {rdn}
Cfb fb 0 {cfb}
Vsw sw 0 pulse(0 5 0 5n 5n 1.2u 2.5u)
Cmf sw fb {cmf}
Cmc sw comp {cmc}
Vref ref 0 {vref}
Bea 0 comp I = min(max({gm} * (V(ref) - V(fb)), -20u), 60u)
Rea comp 0 {rea}
Rc comp compc {rc}
Cc compc 0 {cc}
Cp comp 0 {cp}
.ic v(comp)=0 v(compc)=0
.control
tran 1n 1m 0 1n uic
wrdata {out} v(fb) v(comp)
.endc
.end
""".format(vo=vout(p), emf=emf, cmf=cmf or 1e-18, cmc=cmc or 1e-18, out=out, **p)
        run("conv_fb_%d" % i, text)
        rows = table(out)
        a = [r for r in rows if 0.5e-3 <= r[0] < 0.5e-3 + 2.5e-6]
        z = [r for r in rows if r[0] >= 1e-3 - 2.5e-6]
        fbpk = max(abs(r[1] - p["vref"]) for r in z) * 1e3
        pp = (max(r[3] for r in z) - min(r[3] for r in z)) * 1e6
        drift = (sum(r[3] for r in z) / len(z) - sum(r[3] for r in a) / len(a)) / 0.5 * 1e6
        print("%-30s %10.1f %12.1f %14.3f %16.2f" % ("%.0f fF / %.0f fF%s" % (cmf * 1e15, cmc * 1e15, ", 1 mV induced" if emf else ""),
                                                 fbpk, pp, pp * 1e-6 / p["rs"] * 1e3, drift))
    print("drift: with FB held at exactly 1.2 V the COMP voltage should not move; what moves is the rectified pickup"
          " (20 / 60 uA limits) and the 3 mV the 150k / 47k divider sits above 1.2 V at 5.03 V")


def main():
    p = dict(P)
    modes = []
    for a in sys.argv[1:]:
        if "=" in a:
            k, v = a.split("=", 1)
            if k not in p:
                sys.exit("unknown name %s (have: %s)" % (k, " ".join(sorted(p))))
            p[k] = float(v)
        else:
            modes.append(a)
    modes = modes or ["all"]
    for m in modes:
        if m in ("ac", "all"):
            ac(p)
        if m in ("step", "all"):
            step(p)
        if m in ("fb", "all"):
            fb(p)


if __name__ == "__main__":
    main()
