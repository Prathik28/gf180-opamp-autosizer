#!/usr/bin/env python3
"""Re-simulate the committed final design and fail if any claim in the README no longer holds.

usage: python3 tests/verify.py design | pvt | montecarlo
"""
import json, pathlib, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sizer.amp import SPECS, simulate, passes
from sizer.optimize import decode, pvt, JOBS

P = decode(json.load(open(ROOT / "results/yield_design.json"))["x"])


def show(label, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}  {detail}")
    return ok


def design():
    m = simulate(P)
    ok = [show(f"{k} {op} {lim} {unit}", (m[k] >= lim) if op == ">=" else (m[k] <= lim), f"measured {m[k]:.2f}")
          for k, (op, lim, unit) in SPECS.items()]
    for fc in (0.8, 1.2):
        for fr in (0.8, 1.2):
            ok.append(show(f"Cc x{fc}, Rz x{fr}", passes(simulate(dict(P, cc=P['cc'] * fc, rz=P['rz'] * fr)))))
    return all(ok)


def corners():
    table = pvt(P)
    for r in table:
        show(f"{r['corner']:7s} {r['temp']:4d} C  {r['vdd']} V", r["pass"],
             f"gain {r['gain_db']:.1f} dB  GBW {r['gbw_mhz']:.1f} MHz  PM {r['pm_deg']:.1f}  SR {r['sr_vus']:.1f}")
    return show("all PVT points", all(r["pass"] for r in table), f"{sum(r['pass'] for r in table)}/{len(table)}")


def montecarlo(n=200):
    with ThreadPoolExecutor(JOBS) as ex:
        runs = list(ex.map(lambda s: simulate(P, "statistical", 27, 3.3, seed=s), range(1001, 1001 + n)))
    good = sum(passes(r) for r in runs)
    return show("Monte Carlo yield >= 98 %", good >= 0.98 * n, f"{good}/{n} runs pass")


if __name__ == "__main__":
    check = {"design": design, "pvt": corners, "montecarlo": montecarlo}[sys.argv[1]]
    sys.exit(0 if check() else 1)
