#!/usr/bin/env python3
"""Full flow: size at nominal -> check PVT -> corner-aware re-size -> check PVT -> Monte Carlo -> sweeps."""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from sizer.amp import SPECS, simulate, passes, w6_of
from sizer.optimize import size_nominal, size_corners, pvt, gate_area_um2, JOBS, KEYS

RES = "results"


def save(name, obj):
    json.dump(obj, open(f"{RES}/{name}.json", "w"), indent=1)


def describe(p):
    d = {k: round(v, 3) for k, v in p.items()}
    d["w6_derived"] = round(w6_of(p), 3)
    return d


def size():
    t = time.time()
    xn, pn, f, hist = size_nominal(log=print)
    mn = simulate(pn); tn = pvt(pn)
    print("nominal:", mn, "PVT pass", sum(r["pass"] for r in tn), "/45")
    save("nominal_design", {"params": describe(pn), "x": xn, "metrics": mn, "gate_area_um2": gate_area_um2(pn),
                            "history": hist, "pvt": tn})
    xc, pc, tc, trail, points = size_corners(xn)
    mc = simulate(pc)
    print("corner-aware:", mc, "PVT pass", sum(r["pass"] for r in tc), "/45")
    save("corner_design", {"params": describe(pc), "x": xc, "metrics": mc, "gate_area_um2": gate_area_um2(pc),
                           "rounds": trail, "points": points, "pvt": tc})
    print(f"sizing took {time.time() - t:.0f} s")


if __name__ == "__main__":
    size()
