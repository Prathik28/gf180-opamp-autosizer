#!/usr/bin/env python3
"""The stress Monte Carlo showed slew-rate failures at 125 C when Cc, Rz and Ib carry an assumed 5 % spread.
Slew rate scales with the bias current, so try scaling Ib up and check what it costs in power and what it
buys in yield (fresh seeds, 125 C, 2.97 V and 3.63 V, spread on)."""
import json, random
from concurrent.futures import ThreadPoolExecutor
from sizer.amp import simulate, passes
from sizer.optimize import decode, pvt, JOBS

SIGMA, N = 0.05, 300
base = decode(json.load(open("results/yield_design.json"))["x"])


def mc(p, temp, vdd):
    def one(s):
        q = dict(p)
        rng = random.Random(s * 7919)
        for k in ("cc", "rz", "ib"):
            q[k] = p[k] * (1 + rng.gauss(0, SIGMA))
        return simulate(q, "statistical", temp, vdd, seed=s)
    with ThreadPoolExecutor(JOBS) as ex:
        runs = list(ex.map(one, range(3001, 3001 + N)))
    return 100 * sum(passes(r) for r in runs) / N


rows = []
for scale in (1.00, 1.04, 1.08, 1.12):
    p = dict(base, ib=base["ib"] * scale)
    typ = simulate(p)
    table = pvt(p)
    y = [mc(p, 125, 2.97), mc(p, 125, 3.63)]
    rows.append({"ib_scale": scale, "power_mw": round(typ["power_mw"], 3), "sr_vus": round(typ["sr_vus"], 2),
                 "pm_deg": round(typ["pm_deg"], 1), "pvt_pass": sum(r["pass"] for r in table),
                 "yield_125C_2v97_pct": y[0], "yield_125C_3v63_pct": y[1]})
    print(rows[-1])
json.dump({"sigma": SIGMA, "runs": N, "rows": rows}, open("results/robust_fix.json", "w"), indent=1)
