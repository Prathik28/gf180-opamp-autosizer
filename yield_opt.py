#!/usr/bin/env python3
"""Yield-aware re-size: move each spec that failed in Monte Carlo away from its limit by k sigma,
re-run the corner-aware sizing against those tightened targets, then verify against the ORIGINAL specs
with 45 PVT points and a fresh set of Monte Carlo seeds (not the ones used to set the margins)."""
import json
from concurrent.futures import ThreadPoolExecutor
from sizer.amp import SPECS, simulate, passes, violations
from sizer.optimize import differential_evolution, decode, pvt, gate_area_um2, JOBS, NOMINAL
from analyze import load, RES
import statistics
from run import describe

K = 2.5


def mc(p, seeds):
    with ThreadPoolExecutor(JOBS) as ex:
        runs = list(ex.map(lambda s: simulate(p, "statistical", 27, 3.3, seed=s), seeds))
    good = sum(passes(r) for r in runs)
    off = [r["offset_mv"] for r in runs]
    return {"runs": len(runs), "pass": good, "yield_pct": 100 * good / len(runs),
            "fails_by_spec": {k: sum(violations(r)[k] > 0 for r in runs) for k in SPECS},
            "offset_sigma_mv": statistics.stdev(off), "samples": runs}


if __name__ == "__main__":
    base = load("corner_design")
    stats = load("monte_carlo")["corner"]
    targets = {}
    for k, (op, lim, u) in SPECS.items():
        margin = K * stats["stats"][k]["sigma"] if stats["fails_by_spec"][k] else 0.0
        targets[k] = (op, lim + margin if op == ">=" else lim - margin, u)
        if margin:
            print(f"tighten {k}: {lim} -> {targets[k][1]:.2f}")
    points = [tuple(p) for p in base["points"]]
    # PVT limits stay at the original specs; the extra margin is applied at the typical corner
    from sizer import optimize as O

    def cost(x):
        p = decode(x)
        res = [simulate(p, *pt) for pt in points]
        short = sum(max(violations(m)[k] for m in res) for k in SPECS)
        short += sum(violations(res[0], targets).values())
        if short > 0:
            return 10 + 100 * short + min(res[0]["power_mw"], 10)
        return res[0]["power_mw"] + 1e-4 * gate_area_um2(p)

    O.evaluate = lambda x, pts, specs: cost(x)
    x, f, _ = differential_evolution(points, SPECS, pop=40, gens=50, seed=7, init=base["x"], log=print)
    p = decode(x)
    m = simulate(p)
    table = pvt(p)
    fresh = range(1001, 1501)
    after = mc(p, fresh)
    before = mc(decode(base["x"]), fresh)
    print("final:", m)
    print(f"PVT {sum(r['pass'] for r in table)}/45")
    print(f"yield on fresh seeds: before {before['yield_pct']:.1f}% -> after {after['yield_pct']:.1f}%  fails {after['fails_by_spec']}")
    json.dump({"params": describe(p), "x": x, "metrics": m, "gate_area_um2": gate_area_um2(p),
               "targets": targets, "pvt": table, "mc_fresh_seeds": after, "corner_design_same_seeds": before},
              open(f"{RES}/yield_design.json", "w"), indent=1)
