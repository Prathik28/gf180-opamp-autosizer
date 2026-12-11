#!/usr/bin/env python3
"""Monte Carlo yield (global + mismatch), compensation sweep and power-vs-bandwidth trade-off."""
import json, math, statistics, time
from concurrent.futures import ThreadPoolExecutor
from sizer.amp import SPECS, simulate, passes, violations
from sizer.optimize import size_nominal, decode, JOBS

RES = "results"
N_MC = 500


def load(name):
    return json.load(open(f"{RES}/{name}.json"))


def monte_carlo(p, n=N_MC):
    with ThreadPoolExecutor(JOBS) as ex:
        runs = list(ex.map(lambda s: simulate(p, "statistical", 27, 3.3, seed=s), range(1, n + 1)))
    stats = {}
    for k in ("gain_db", "gbw_mhz", "pm_deg", "sr_vus", "power_mw", "offset_mv"):
        v = [r[k] for r in runs]
        stats[k] = {"mean": statistics.mean(v), "sigma": statistics.stdev(v), "min": min(v), "max": max(v)}
    fails = {k: sum(violations(r)[k] > 0 for r in runs) for k in SPECS}
    good = sum(passes(r) for r in runs)
    return {"runs": n, "pass": good, "yield_pct": 100 * good / n, "fails_by_spec": fails,
            "stats": stats, "samples": runs}


if __name__ == "__main__":
    t = time.time()
    designs = {k: load(f"{k}_design") for k in ("nominal", "corner")}
    mc = {}
    for k, d in designs.items():
        p = decode(d["x"])
        mc[k] = monte_carlo(p)
        s = mc[k]["stats"]["offset_mv"]
        print(f"{k}: yield {mc[k]['yield_pct']:.1f}% fails {mc[k]['fails_by_spec']} offset sigma {s['sigma']:.2f} mV")
    json.dump(mc, open(f"{RES}/monte_carlo.json", "w"), indent=1)

    # compensation sweep around the corner-aware design
    p0 = decode(designs["corner"]["x"])
    sweep = []
    for f in (0.4, 0.6, 0.8, 1.0, 1.3, 1.7, 2.2):
        p = dict(p0, cc=p0["cc"] * f)
        m = simulate(p)
        sweep.append({"cc_pf": p["cc"], **m})
        print(f"Cc {p['cc']:.2f} pF: GBW {m['gbw_mhz']:.1f} MHz, PM {m['pm_deg']:.1f} deg, SR {m['sr_vus']:.1f} V/us")
    json.dump(sweep, open(f"{RES}/cc_sweep.json", "w"), indent=1)

    # trade-off: minimum power found for each bandwidth target (typical corner)
    trade = []
    for target in (5, 10, 20, 40, 60):
        specs = dict(SPECS, gbw_mhz=(">=", float(target), "MHz"), sr_vus=(">=", 0.75 * target, "V/us"),
                     power_mw=("<=", 6.0, "mW"))
        x, p, f, _ = size_nominal(seed=11, gens=45, specs=specs)
        m = simulate(p)
        ok = all(v == 0 for v in violations(m, specs).values())
        trade.append({"gbw_target_mhz": target, "sr_target": 0.75 * target, "met": ok, **m})
        print(f"GBW >= {target} MHz: power {m['power_mw']:.3f} mW (met={ok}, got {m['gbw_mhz']:.1f} MHz)")
    json.dump(trade, open(f"{RES}/tradeoff.json", "w"), indent=1)
    print(f"analysis took {time.time() - t:.0f} s")
