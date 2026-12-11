#!/usr/bin/env python3
"""Independent checks on the final design: passive tolerance (Cc, Rz are ideal elements in the netlist),
device operating points, and a hand estimate of GBW = gm1 / (2 pi Cc)."""
import json, math, os, re, subprocess, tempfile
from sizer.amp import netlist, simulate, violations, SPECS, passes
from sizer.optimize import decode

d = json.load(open("results/yield_design.json"))
p = decode(d["x"])
out = {"passive_tolerance": []}
for fc in (0.8, 1.0, 1.2):
    for fr in (0.8, 1.0, 1.2):
        m = simulate(dict(p, cc=p["cc"] * fc, rz=p["rz"] * fr))
        out["passive_tolerance"].append({"cc_scale": fc, "rz_scale": fr, **m, "pass": passes(m),
                                         "failed": [k for k, v in violations(m).items() if v > 0]})
        print(f"Cc x{fc} Rz x{fr}: gain {m['gain_db']:.1f} GBW {m['gbw_mhz']:.1f} PM {m['pm_deg']:.1f} SR {m['sr_vus']:.1f} "
              f"{'PASS' if passes(m) else 'FAIL ' + str(out['passive_tolerance'][-1]['failed'])}")

devs = {"M1": "x1", "M2": "x2", "M3": "x3", "M4": "x4", "M5": "x5", "M6": "x6_0", "M7": "x7"}
with tempfile.TemporaryDirectory() as t:
    text = netlist(p, out=t + "/r")
    head = text.split(".control")[0]
    cmds = "\n".join(f"print @m.xa.{x}.m0[{q}]" for x in devs.values() for q in ("id", "gm", "gds", "vds", "vdsat"))
    open(t + "/op.sp", "w").write(head + ".control\nop\n" + cmds + "\n.endc\n.end\n")
    log = subprocess.run(["ngspice", "-b", t + "/op.sp"], capture_output=True, text=True).stdout
vals = {(m.group(1), m.group(2)): float(m.group(3)) for m in re.finditer(r"@m\.xa\.(\w+)\.m0\[(\w+)\] = (\S+)", log)}
ops = {}
for name, x in devs.items():
    if (x, "id") not in vals:
        continue
    i, gm, gds, vds, vdsat = (abs(vals[(x, q)]) for q in ("id", "gm", "gds", "vds", "vdsat"))
    ops[name] = {"id_ua": i * 1e6, "gm_us": gm * 1e6, "gm_over_id": gm / i, "ro_kohm": 1e-3 / gds,
                 "vds_v": vds, "vdsat_v": vdsat, "saturated": vds > vdsat}
    print(f"{name}: Id {i*1e6:7.1f} uA  gm {gm*1e6:7.1f} uS  gm/Id {gm/i:5.1f}  Vds {vds:.2f} V  Vdsat {vdsat:.2f} V  {'sat' if vds > vdsat else 'NOT SAT'}")
out["operating_points"] = ops
if "M1" in ops:
    est = ops["M1"]["gm_us"] * 1e-6 / (2 * math.pi * p["cc"] * 1e-12) / 1e6
    out["gbw_hand_estimate_mhz"] = est
    print(f"hand estimate gm1/(2 pi Cc) = {est:.1f} MHz, simulated {d['metrics']['gbw_mhz']:.1f} MHz; "
          f"Cc = {p['cc']:.2f} pF, Rz = {p['rz']:.2f} k, 1/gm6 = {1e3/ops['M6']['gm_us']:.2f} k")
json.dump(out, open("results/checks.json", "w"), indent=1)
print(d["params"])
