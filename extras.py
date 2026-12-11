#!/usr/bin/env python3
"""Noise, CMRR, PSRR+/PSRR- and output swing of the final design: typical, all 45 PVT points,
and CMRR/PSRR with device mismatch (the typical-only values ignore mismatch and are optimistic)."""
import json, math, os, statistics, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from sizer.amp import netlist, CL
from sizer.optimize import decode, PVT45, JOBS

P = decode(json.load(open("results/yield_design.json"))["x"])


def deck(corner, temp, vdd, seed, body):
    """Model setup and op-amp subcircuit from the main netlist, with the ground rail brought out as a pin."""
    head = netlist(P, corner, temp, vdd, seed).split("* open-loop AC bench")[0]
    before, sub = head.split(".subckt opamp inp inn out vdd")
    sub = sub.replace(" 0 0 nmos_3p3", " vss vss nmos_3p3").replace("tail nb 0 0", "tail nb vss vss") \
             .replace("nb nb 0 0", "nb nb vss vss").replace("out nb 0 0", "out nb vss vss").replace("tail 0 nmos", "tail vss nmos")
    return before + ".subckt opamp inp inn out vdd vss" + sub + body


def run(corner="typical", temp=27, vdd=3.3, seed=None, noise=True):
    vcm = vdd / 2

    def bench(tag, vp, vref, vs, gs):
        # open loop at AC, closed at DC through the inductor; one source at a time carries the AC signal
        return f"""
V{tag}D d{tag} 0 dc {vdd} ac {vs}
V{tag}S s{tag} 0 dc 0 ac {gs}
V{tag}P p{tag} 0 dc {vcm} ac {vp}
V{tag}R r{tag} 0 dc 0 ac {vref}
X{tag} p{tag} n{tag} o{tag} d{tag} s{tag} opamp
L{tag} o{tag} n{tag} 1e9
C{tag} n{tag} r{tag} 1
CL{tag} o{tag} 0 {CL}"""

    with tempfile.TemporaryDirectory() as t:
        body = (bench("a", 1, 0, 0, 0) +     # differential
                bench("c", 1, 1, 0, 0) +     # common mode
                bench("v", 0, 0, 1, 0) +     # ripple on VDD
                bench("g", 0, 0, 0, 1) +     # ripple on ground
                f"\n.control\nac dec 20 1 1g\nwrdata {t}/ac v(oa) v(oc) v(ov) v(og)\n"
                + (f"noise v(oa) VaP dec 20 1 10meg\nsetplot noise1\nwrdata {t}/nd inoise_spectrum\n"
                   f"setplot noise2\nwrdata {t}/nt inoise_total\n" if noise else "")
                + ".endc\n.end\n")
        open(t + "/ac.sp", "w").write(deck(corner, temp, vdd, seed, body))
        subprocess.run(["ngspice", "-b", t + "/ac.sp"], capture_output=True, timeout=120, cwd=t)
        rows = [[float(x) for x in l.split()] for l in open(t + "/ac") if l.strip()]

        def db(col, f):       # |v| in dB at the frequency nearest f; wrdata writes (freq, re, im) per vector
            r = min(rows, key=lambda r: abs(math.log10(r[0] / f)))
            return 20 * math.log10(math.hypot(r[3 * col + 1], r[3 * col + 2]) + 1e-30)

        out = {}
        for name, col in (("cmrr", 1), ("psrr_vdd", 2), ("psrr_gnd", 3)):
            for label, f in (("dc", 1), ("1khz", 1e3), ("1mhz", 1e6)):
                out[f"{name}_{label}_db"] = db(0, f) - db(col, f)
        if noise:
            nd = [[float(x) for x in l.split()] for l in open(t + "/nd") if l.strip()]
            for label, f in (("1khz", 1e3), ("100khz", 1e5), ("1mhz", 1e6)):
                out[f"noise_{label}_nv_rthz"] = min(nd, key=lambda r: abs(math.log10(r[0] / f)))[1] * 1e9
            out["noise_rms_1hz_10mhz_uv"] = float(open(t + "/nt").read().split()[1]) * 1e6
    return out


def swing(corner="typical", temp=27, vdd=3.3):
    """Gain-of-10 inverting amplifier with an ideal (non-loading) feedback network. Output swing is the
    range over which the closed-loop slope stays within 5 % of its mid-supply value."""
    vcm = vdd / 2
    with tempfile.TemporaryDirectory() as t:
        body = f"""
VDD vdd 0 {vdd}
VP inp 0 {vcm}
VIN in 0 {vcm}
BFB inn 0 V=(10*V(in)+V(out))/11
X1 inp inn out vdd 0 opamp
.control
dc VIN {vcm - 0.2} {vcm + 0.2} 0.0001
wrdata {t}/dc v(out)
.endc
.end
"""
        open(t + "/dc.sp", "w").write(deck(corner, temp, vdd, None, body))
        subprocess.run(["ngspice", "-b", t + "/dc.sp"], capture_output=True, timeout=120, cwd=t)
        rows = [[float(x) for x in l.split()] for l in open(t + "/dc") if l.strip()]
    v = [r[1] for r in rows]
    slope = [(v[i + 1] - v[i]) / (rows[i + 1][0] - rows[i][0]) for i in range(len(v) - 1)]
    mid = min(range(len(v) - 1), key=lambda i: abs(v[i] - vcm))
    lo = hi = mid
    ok = lambda i: abs(slope[i] / slope[mid] - 1) <= 0.05
    while lo > 0 and ok(lo - 1): lo -= 1
    while hi < len(slope) - 1 and ok(hi + 1): hi += 1
    a, b = sorted((v[lo], v[hi + 1]))
    return {"swing_low_v": a, "swing_high_v": b, "swing_vpp": b - a, "slope_mid": slope[mid]}


if __name__ == "__main__":
    typ = {**run(), **swing()}
    for k, val in typ.items():
        print(f"{k:26s} {val:9.3f}")
    with ThreadPoolExecutor(JOBS) as ex:
        pvt = list(ex.map(lambda pt: {**run(*pt), **swing(*pt)}, PVT45))
        mc = list(ex.map(lambda s: run("statistical", 27, 3.3, s, noise=False), range(1001, 1201)))
    worst = {}
    for k in typ:
        vals = [r[k] for r in pvt]
        pick = max if (k.startswith("noise") or k == "swing_low_v") else min
        i = vals.index(pick(vals))
        worst[k] = {"value": vals[i], "at": PVT45[i]}
    print("\nworst over 45 PVT points:")
    for k, w in worst.items():
        if k != "slope_mid":
            print(f"{k:26s} {w['value']:9.3f}  at {w['at']}")
    stats = {}
    print("\nwith mismatch, 200 Monte Carlo runs (median / 5th percentile / worst):")
    for k in mc[0]:
        s = sorted(r[k] for r in mc)
        stats[k] = {"median": statistics.median(s), "p5": s[len(s) // 20], "min": s[0]}
        print(f"{k:26s} {stats[k]['median']:7.1f} {stats[k]['p5']:7.1f} {stats[k]['min']:7.1f}")
    json.dump({"typical": typ, "pvt_worst": worst, "monte_carlo": stats}, open("results/extras.json", "w"), indent=1)
