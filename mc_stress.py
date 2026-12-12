#!/usr/bin/env python3
"""Tougher Monte Carlo of the final design.

1. Four temperature and supply extremes (not just 27 C, 3.3 V), with the PDK statistical models, which are the
   typical process plus random global variation and per-device mismatch. The fast/slow corner files are covered
   by the 45-point PVT run, not here.
2. Cc, Rz and the bias current get a random error on top of the PDK transistor variation, because the
   netlist uses ideal elements for them. The 5 % one-sigma spread is an ASSUMPTION, not PDK data.
"""
import json, random, statistics
from concurrent.futures import ThreadPoolExecutor
from sizer.amp import SPECS, simulate, passes, violations
from sizer.optimize import decode, JOBS

SIGMA = 0.05
N = 300
design = json.load(open("results/yield_design.json"))
P = decode(design["x"])


def run(corner_name, temp, vdd, spread):
    """Monte Carlo at a corner. The statistical library is the typical process; the corner files carry
    the global skew, so the mismatch run is made at that temperature and supply."""
    seeds = range(2001, 2001 + N)
    with ThreadPoolExecutor(JOBS) as ex:
        runs = list(ex.map(lambda s: sim(corner_name, temp, vdd, s, spread), seeds))
    good = sum(passes(r) for r in runs)
    fails = {k: sum(violations(r)[k] > 0 for r in runs) for k in SPECS}
    return {"corner": corner_name, "temp": temp, "vdd": vdd, "component_spread": spread, "runs": N,
            "pass": good, "yield_pct": round(100 * good / N, 1), "fails_by_spec": fails,
            "worst": {k: (min if SPECS[k][0] == ">=" else max)(r[k] for r in runs) for k in SPECS}}


def sim(corner, temp, vdd, seed, spread):
    p = dict(P)
    if spread:
        rng = random.Random(seed * 7919)
        for k in ("cc", "rz", "ib"):
            p[k] = P[k] * (1 + rng.gauss(0, SIGMA))
    return simulate(p, "statistical", temp, vdd, seed=seed)


if __name__ == "__main__":
    points = [("statistical", t, v) for t, v in ((27, 3.3), (125, 2.97), (-40, 3.63), (-40, 2.97), (125, 3.63))]
    out = []
    for spread in (False, True):
        for c, t, v in points:
            r = run(c, t, v, spread)
            out.append(r)
            print(f"{t:>5} C {v} V  spread={'yes' if spread else 'no ':3s}  yield {r['yield_pct']:5.1f}%  fails {r['fails_by_spec']}")
    json.dump({"sigma": SIGMA, "results": out}, open("results/mc_stress.json", "w"), indent=1)
