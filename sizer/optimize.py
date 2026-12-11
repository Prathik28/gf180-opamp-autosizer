"""Differential-evolution sizing of the op-amp against SPECS, minimising power and then area.

Two modes:
  nominal : every candidate is simulated at the typical corner, 27 C, 3.3 V only.
  corner  : every candidate is simulated at a small set of PVT points; the worst case counts.
            After each round the winner is checked on all 45 PVT points and any failing point
            is added to the set before the next round.
"""
import math, random
from concurrent.futures import ThreadPoolExecutor
from .amp import BOUNDS, SPECS, simulate, violations, w6_of, passes

NOMINAL = ("typical", 27, 3.3)
PVT45 = [(c, t, v) for c in ("typical", "ff", "ss", "fs", "sf") for t in (-40, 27, 125) for v in (2.97, 3.3, 3.63)]
JOBS = 8
KEYS = list(BOUNDS)


def decode(x):
    """Unit-cube vector -> device parameters (log scale)."""
    return {k: BOUNDS[k][0] * (BOUNDS[k][1] / BOUNDS[k][0]) ** u for k, u in zip(KEYS, x)}


def gate_area_um2(p):
    return (2 * p["w1"] * p["l1"] + 2 * p["w3"] * p["l3"] + 2 * p["w5"] * p["l5"]
            + p["w7"] * p["l5"] + w6_of(p) * p["l3"])


def cost(p, results, specs):
    """Spec shortfall dominates; once every spec is met, lower nominal power and area win."""
    short = sum(max(violations(m, specs)[k] for m in results) for k in specs)
    power = results[0]["power_mw"]
    if short > 0:
        return 10 + 100 * short + min(power, 10)
    return power + 1e-4 * gate_area_um2(p)


def evaluate(x, points, specs):
    p = decode(x)
    res = [simulate(p, *pt) for pt in points]
    return cost(p, res, specs)


def differential_evolution(points, specs, pop=48, gens=60, seed=1, init=None, log=None):
    rng = random.Random(seed)
    n = len(KEYS)
    P = [[rng.random() for _ in range(n)] for _ in range(pop)]
    if init:
        P[0] = list(init)
    history = []
    with ThreadPoolExecutor(JOBS) as ex:
        F = list(ex.map(lambda x: evaluate(x, points, specs), P))
        for g in range(gens):
            best = min(range(pop), key=F.__getitem__)
            trials = []
            for i in range(pop):
                a, b = rng.sample([j for j in range(pop) if j != i], 2)
                w = rng.uniform(0.4, 0.9)
                forced = rng.randrange(n)
                t = []
                for d in range(n):
                    if d == forced or rng.random() < 0.8:      # current-to-best/1 mutation
                        v = P[i][d] + 0.5 * (P[best][d] - P[i][d]) + w * (P[a][d] - P[b][d])
                        if v < 0: v = rng.random() * P[i][d]
                        if v > 1: v = P[i][d] + rng.random() * (1 - P[i][d])
                        t.append(v)
                    else:
                        t.append(P[i][d])
                trials.append(t)
            Ft = list(ex.map(lambda x: evaluate(x, points, specs), trials))
            for i in range(pop):
                if Ft[i] <= F[i]:
                    P[i], F[i] = trials[i], Ft[i]
            history.append(min(F))
            if log and (g % 10 == 9 or g == 0):
                log(f"  gen {g + 1:3d}  best cost {min(F):.4f}")
    best = min(range(pop), key=F.__getitem__)
    return P[best], F[best], history


def pvt(p):
    with ThreadPoolExecutor(JOBS) as ex:
        res = list(ex.map(lambda pt: simulate(p, *pt), PVT45))
    return [{"corner": c, "temp": t, "vdd": v, **m, "pass": passes(m)} for (c, t, v), m in zip(PVT45, res)]


def size_nominal(seed=1, gens=60, specs=SPECS, log=None):
    x, f, h = differential_evolution([NOMINAL], specs, gens=gens, seed=seed, log=log)
    return x, decode(x), f, h


def size_corners(start_x, seed=2, rounds=4, gens=40, log=print):
    # small guard band so that the answer does not sit exactly on a limit
    guard = {k: (op, lim * (1.02 if op == ">=" else 0.98), u) for k, (op, lim, u) in SPECS.items()}
    points = [NOMINAL, ("ss", 125, 2.97), ("ss", -40, 2.97), ("ff", 125, 3.63)]
    x, trail = start_x, []
    for r in range(rounds):
        x, f, _ = differential_evolution(points, guard, pop=40, gens=gens, seed=seed + r, init=x, log=log)
        table = pvt(decode(x))
        bad = [row for row in table if not row["pass"]]
        trail.append({"round": r + 1, "points_optimised": len(points), "pvt_pass": 45 - len(bad)})
        log(f"round {r + 1}: optimised on {len(points)} points -> {45 - len(bad)}/45 PVT points pass")
        if not bad:
            break
        for key in SPECS:                       # add the worst failing point for each spec
            worst = max(bad, key=lambda row: violations(row)[key])
            pt = (worst["corner"], worst["temp"], worst["vdd"])
            if violations(worst)[key] > 0 and pt not in points:
                points.append(pt)
    return x, decode(x), table, trail, points
